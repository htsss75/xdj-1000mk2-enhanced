"""Power-on with everything that is changed in the main processor's image itself: the start-up screen, and the sound processor's program."""
import os
import socket
import subprocess
import sys
import time

import bootscreen
import deck
import fw
import numpy as np
import pytest
from conftest import MODEW, ROOT
from PIL import Image, ImageDraw

MAIN = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
X, Y = bootscreen.AT
LOGO = slice(Y, Y + 100), slice(X, X + 600)


def image():
    with open(MAIN, "rb") as f:
        return f.read()


def test_only_the_start_up_changes():
    old = image()
    new = bootscreen.ours(old)
    changed = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8, len(old)))
    places = [bootscreen.place(old, n) for n, _ in bootscreen.LOGO]
    known = [(p, p + 120000) for p in places] + [(at, at + len(now)) for at, _, now in bootscreen.layout(old)]
    left = np.ones(len(changed), bool)
    for a, b in known:
        left &= (changed < a) | (changed >= b)
    assert len(changed) > 30000 and not left.any()
    assert new[bootscreen.AFTER:] == b"Ver 1.45 Enhanced\0Ver %s E5" + bytes(12) + bytes(25), "all that comes after the end"
    assert new[0x700:0x7A0] == old[0x700:0x7A0], "the number itself, which the other players are told, stays"
    for p, (_, light) in zip(places, bootscreen.LOGO):
        was, now = (np.frombuffer(b, "<u2", 60000, p) for b in (old, new))
        assert ((was >> 11 == 0) <= (now >> 11 <= 4 * light)).all()             # black stays black, but for what was too dark to be seen
        assert abs((now >> 11).max() - 31 * light) <= 1 and set(now >> 11) == set(now & 31)      # no colour
    with pytest.raises(AssertionError):
        bootscreen.ours(new)


def picture():
    """larger than there is room for, half of it see-through, with the colour the display leaves out"""
    im = Image.new("RGBA", (1000, 890), (255, 0, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 445, 999, 889), (0, 0, 0, 0))
    d.ellipse((300, 245, 700, 645), (240, 200, 40, 255))
    return im


def test_a_picture_of_ones_own():
    """comes after the end of the image: of the original's nothing goes"""
    old = image()
    new = bootscreen.ours(old, picture())
    changed = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8, len(old)))
    left = np.ones(len(changed), bool)
    for at, _, now in bootscreen.layout(old, True):
        left &= (changed < at) | (changed >= at + len(now))
    assert not left.any()
    first, = {bootscreen.place(new, n, bootscreen.OWN) for n in (0x225, 0x226, 0x227)}
    assert first >= bootscreen.AFTER + 28 and len(new) == first + 2 * 800 * 356
    seen = np.frombuffer(new, "<u2", 800 * 356, first).reshape(356, 800)
    assert not (seen == 0xF81F).any() and (seen[:170, 200:240] == 0xF81E).all()
    assert not seen[:, :199].any() and not seen[:, 601:].any() and not seen[300:].any(), "in the middle, and black where it is see-through"
    with pytest.raises(AssertionError):
        bootscreen.ours(new, picture())


def test_power_on_with_it(start, tmp_path):
    main, mine = str(tmp_path / "main"), str(tmp_path / "mine.png")
    picture().save(mine)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "bootscreen.py"), MAIN, main, mine], check=True)
    want = np.zeros((480, 800), np.uint16)
    want[40:396] = np.frombuffer(open(main, "rb").read()[-2 * 800 * 356:], "<u2").reshape(356, 800)
    deck.start("", {"DECK_MAIN": main}, " -S")            # the start-up screen is over in three seconds: it waits for us
    try:
        deck.Qmp().hmp("cont")
        t, seen = time.time(), False
        while time.time() - t < 40:
            a = np.asarray(deck.shot(os.path.join(deck.RUN, "boot.png")).convert("RGB"), np.uint16)
            if a[:30].any():                                        # the playing screen
                break
            now = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3
            if np.array_equal(now[:420], want[:420]) and now.any():
                y, x = np.nonzero(now[420:])
                seen |= len(y) > 0 and abs(x.min() + x.max() - 799) <= 2 and 170 < x.max() - x.min() < 200
        assert seen, "never as it has to be, with the text under it"
        assert a[:30].any(), "the playing screen never came"
        time.sleep(3)
        assert deck.peek(MODEW)[0] == 1 and "running" in deck.Qmp().hmp("info status")
    finally:
        deck.stop()


def test_power_on(start, built, tmp_path):
    """the logo fades in, white, in the middle, with our name for the version and nothing else; the player comes up, and UTILITY has the name too"""
    main, screen = str(tmp_path / "main"), str(tmp_path / "screen")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "bootscreen.py"), MAIN, screen], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "keyshift", "patch.py"), screen, os.path.join(built, "keyshift.bin"), main], check=True)
    want = [np.frombuffer(open(main, "rb").read(), "<u2", 60000, bootscreen.place(fw.D, n)).reshape(100, 600) for n, _ in bootscreen.LOGO]
    seen = set()

    def shot():
        return np.asarray(deck.shot(os.path.join(deck.RUN, "boot.png")).convert("RGB"), np.uint16)

    deck.start("", {"DECK_MAIN": main}, " -S")            # the start-up screen is over in three seconds: it waits for us
    try:
        deck.Qmp().hmp("cont")
        t, a = time.time(), np.zeros((480, 800, 3), np.uint16)
        while time.time() - t < 40 and not a[:80].any():            # nothing is there before the playing screen
            a = shot()
            if a[:80].any():
                break
            now = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3
            seen |= {i for i, w in enumerate(want) if np.array_equal(now[LOGO], w)}
            now[LOGO] = 0
            if now.any():
                y, x = np.nonzero(now)
                assert y.min() > Y + 100 and y.max() - y.min() == 19, "one line of text, whole"
                assert abs(x.min() + x.max() - 799) <= 2 and 170 < x.max() - x.min() < 200, "in the middle, and as long as our name"
                seen.add("text")
        assert {2, "text"} <= seen, "the logo or the text was not there"
        assert a[:80].any(), "the playing screen never came"
        time.sleep(3)
        assert deck.peek(MODEW)[0] == 1 and "running" in deck.Qmp().hmp("info status")
        assert deck.dump(0x13BCC018, 36).decode("utf-16-le") == "Ver 1.45 Enhanced\0"
        deck.touch(567, 37, 1500)
        time.sleep(1.5)
        assert deck.peek(MODEW)[0] == 6, "UTILITY"
        for _ in range(45):                                         # to its last line
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:1:0:rot", ("127.0.0.1", deck.KEYPORT))
            time.sleep(.2)
        time.sleep(.5)
        y, x = np.nonzero(shot()[290:308, 520:770].max(2) < 60)     # dark on the chosen line
        assert 105 < x.max() - x.min() < 130, "Ver 1.45 E5"         # without the E5 it is 86 wide
    finally:
        deck.stop()
