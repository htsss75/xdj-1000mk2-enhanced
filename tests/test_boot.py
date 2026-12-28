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

MAIN = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
X, Y = bootscreen.AT
LOGO = slice(Y, Y + 100), slice(X, X + 600)


def image():
    with open(MAIN, "rb") as f:
        return f.read()


def test_only_the_start_up_changes():
    old = image()
    new = bootscreen.ours(old)
    changed = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8))
    places = [bootscreen.place(old, n) for n, _ in bootscreen.LOGO]
    known = [(p, p + 120000) for p in places] + [(at, at + len(now)) for at, _, now in bootscreen.layout(old)]
    left = np.ones(len(changed), bool)
    for a, b in known:
        left &= (changed < a) | (changed >= b)
    assert len(new) == len(old) and len(changed) > 30000 and not left.any()
    assert new[0x700:0x7A0] == old[0x700:0x7A0], "the number itself, which the other players are told, stays"
    for p, (_, light) in zip(places, bootscreen.LOGO):
        was, now = (np.frombuffer(b, "<u2", 60000, p) for b in (old, new))
        assert ((was >> 11 == 0) <= (now >> 11 <= 4 * light)).all()             # black stays black, but for what was too dark to be seen
        assert abs((now >> 11).max() - 31 * light) <= 1 and set(now >> 11) == set(now & 31)      # no colour
    with pytest.raises(AssertionError):
        bootscreen.ours(new)


def test_power_on(start, built, tmp_path):
    """the logo fades in, white, in the middle, with our name for the version and nothing else; the player comes up, and UTILITY has the name too"""
    main, screen = str(tmp_path / "main"), str(tmp_path / "screen")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "bootscreen.py"), MAIN, screen], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "keyshift", "patch.py"), screen, os.path.join(built, "keyshift.bin"), main], check=True)
    want = [np.frombuffer(open(main, "rb").read(), "<u2", 60000, bootscreen.place(fw.D, n)).reshape(100, 600) for n, _ in bootscreen.LOGO]
    seen = set()

    def shot():
        return np.asarray(deck.shot(os.path.join(deck.RUN, "boot.png")).convert("RGB"), np.uint16)

    deck.start("", {"DECK_MAIN": main})
    try:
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
        assert 105 < x.max() - x.min() < 130, "Ver 1.45 E1"         # without the E1 it is 86 wide
    finally:
        deck.stop()
