"""Everything of ours inside the main processor's program (tools/image.py), as a player would have it from power-on."""
import os
import subprocess
import tempfile
import time

import bootscreen
import deck
import fw
import image
import numpy as np
import patch
import pytest
import tryui
from PIL import Image
from conftest import LENMS, MODEW, POSMS

TENTHS = 0x13BCC010                         # the start-up picture: how many tenths of a second of its step, which step
SHORTCUT = "0x13:0x10"


@pytest.fixture(scope="module")
def whole(built):
    return image.image(built)


def unpacked(b):
    """as the boot loader does it"""
    size, = np.frombuffer(b, "<u4", 1)
    assert len(b) == size + 6 and sum(b[:-2]) & 0xFFFF == int.from_bytes(b[-2:], "little")
    ring, at, out, i, end = bytearray(b" " * 4078 + b"?" * 18), 4078, bytearray(), 4, size + 4
    while i < end:
        flags = b[i]
        i += 1
        for bit in range(8):
            if i >= end:
                break
            if flags >> bit & 1:
                run, i = b[i:i + 1], i + 1
            else:
                start, more, i, run = b[i] | (b[i + 1] & 0xF0) << 4, (b[i + 1] & 15) + 3, i + 2, bytearray()
                for k in range(more):               # one after the other: a copy may reach into itself
                    c = ring[(start + k) & 4095]
                    run.append(c)
                    ring[(at + k) & 4095] = c
            for c in run:
                ring[at] = c
                at = (at + 1) & 4095
            out += run
    return bytes(out)


def test_nothing_else_changes(built, whole):
    old, parts = np.frombuffer(fw.D, np.uint8), tryui.parts(built)
    changed = np.flatnonzero(old != np.frombuffer(whole, np.uint8, len(old)))
    known = [(at - fw.BASE, len(now)) for at, _, now in tryui.changes(parts)] + [(at, len(now)) for at, _, now in bootscreen.layout(fw.D)] + \
        [(bootscreen.place(fw.D, n), 120000) for n, _ in bootscreen.LOGO] + [(patch.IN_IMAGE, patch.LENGTH)]
    left = np.ones(len(changed), bool)
    for at, size in known:
        left &= (changed < at) | (changed >= at + size)
    assert not left.any()
    assert len({at for at, _, _ in tryui.changes(parts)}) == len(tryui.changes(parts)), "one place changed twice"
    behind = bytearray(whole[len(old):])                        # after its end: ours, and zeros
    for at, _, b in parts:
        i = at - fw.BASE - len(old)
        assert behind[i:i + len(b)] == b
        behind[i:i + len(b)] = bytes(len(b))
    assert behind.strip(b"\0") == bootscreen.texts().strip(b"\0") and fw.BASE + len(whole) <= image.VARIABLES


def test_nobody_else_is_there():
    """no instruction of the firmware's loads an address between the end of its program and its variables"""
    h = np.frombuffer(fw.D[:len(fw.D) & ~3], "<u2").astype(np.int64)
    w = np.frombuffer(fw.D[:len(fw.D) & ~3], "<u4").astype(np.int64)
    pages = h[:len(h) // 2048 * 2048].reshape(-1, 2048)
    code = np.repeat((pages == 0x000B).sum(1) >= 2, 2048) & np.repeat((pages == 0x4F22).sum(1) >= 1, 2048)     # rts, sts.l pr,@-r15
    at = np.flatnonzero((h[:len(code)] >> 12 == 0xD) & code)
    pool = (at * 2 + 4 & ~3) // 4 + (h[at] & 255)
    v = w[pool[pool < len(w)]]
    v = v[np.isin(v >> 29, (0, 4, 5)) & (v & 3 == 0)]
    there = (v & 0x1FFFFFFF >= fw.BASE + len(fw.D)) & (v & 0x1FFFFFFF < image.VARIABLES)
    assert (v & 0x1FFFFFFF >= image.VARIABLES).sum() > 10000, "the search itself"
    assert not there.any(), [hex(x) for x in v[there]]


def test_it_fits_and_comes_back(whole):
    b = image.packed(whole)
    assert len(b) < 0.8 * (image.PACKED_END - image.PACKED)
    assert unpacked(b) == whole


def shot():
    return np.asarray(deck.shot(os.path.join(deck.RUN, "boot.png")).convert("RGB"), np.uint16)


def settled():
    """the picture once nothing has moved for three seconds: the box with the player's number blinks for the first twelve, the original's too"""
    t, last, since = time.time(), shot(), time.time()
    while time.time() - since < 3:
        assert time.time() - t < 40, "it never stands still"
        time.sleep(.1)
        now = shot()
        if not np.array_equal(now, last):
            last, since = now, time.time()
    return last


def power_on(env, on, keys=lambda begun: None):
    """[(is ours on, is the start-up picture still there, is something of the playing screen seen)] until the playing screen is there for a second"""
    deck.start("", env)
    out, t, there = [], time.time(), 0
    while time.time() - t < 60 and (not there or time.time() - there < 1.5):
        begun = deck.peek(TENTHS, 2)
        keys(begun)
        a = shot()
        out.append((deck.peek(on)[0], begun[1] < 5 or begun[0] < 13, a[:80].any(), a[:26, 60:200].max() > 200))
        if out[-1][2] and not there:
            there = time.time()
        time.sleep(.03)
    assert there, "the playing screen never came"
    return out


def test_through_the_boot_loader(built, whole, start, tmp_path):
    """Pioneer's own boot loader unpacks it from the flash memory and starts it; then it plays a track"""
    flash = str(tmp_path / "flash")
    with open(flash, "wb") as f:
        f.write(image.ours_in(image.flash(), whole))
    on, = np.frombuffer(whole, "<u4", 1, tryui.CODE + 12 - fw.BASE)
    try:
        seen = power_on({"DECK_FLASH": flash}, int(on))
        assert any(logo and not screen for _, logo, screen, _ in seen), "the start-up picture"
        assert not any(logo and screen for _, logo, screen, _ in seen), "ours has to wait until it is over"
        assert seen[-1][0] == 1
        for at, size in ((0x09244000, 0x380000), (tryui.BLOB, 0x60000), *((at, len(new)) for at, _, new in tryui.changes(tryui.parts(built)))):
            assert deck.dump(at, size) == whole[at - fw.BASE:][:size], f"not as it was built at {at:08X}"         # the program, the layout
        t = time.time()
        while deck.peek(MODEW)[0] != 2 and time.time() - t < 20:        # with nothing loaded the stick's lists come by themselves
            time.sleep(.2)
        for _ in range(8):                                      # artist, album, track; and it plays
            if deck.peek(MODEW)[0] == 1 and deck.peek(LENMS)[0]:
                break
            time.sleep(2)
            deck.key("0x11:0x01:150")
        t = time.time()
        while deck.peek(POSMS)[0] < 3000 and time.time() - t < 20:
            time.sleep(.2)
        assert deck.peek(MODEW)[0] == 1 and 3000 <= deck.peek(POSMS)[0] < 6000, "it does not play"
        assert shot()[60:320].max() > 200
    finally:
        deck.stop()


def test_shortcut_held_leaves_the_original(built, whole, start, tmp_path):
    """for the day something is wrong with ours: until the player is switched off it is the original's screens, to the pixel"""
    main, pictures = str(tmp_path / "main"), []
    with open(main, "wb") as f:
        f.write(whole)
    on, = np.frombuffer(whole, "<u4", 1, tryui.CODE + 12 - fw.BASE)
    for env in ({"DECK_MAIN": main}, {}):
        held = []

        def hold(begun):
            if env and begun[1] and not held:
                held.append(1)
                deck.key(SHORTCUT + ":4500")
        try:
            seen = power_on(env, int(on), hold)
            if env:
                assert seen[-1][0] == 3
            pictures.append(settled())
            assert deck.peek(MODEW)[0] == 1, "neither a list nor a menu opens by itself"
            if env:
                deck.key("0x13:0x04:150")                       # BACK: the original's list
                time.sleep(2)
                assert deck.peek(MODEW)[0] == 2 and deck.peek(int(on))[0] == 3
                deck.key(SHORTCUT + ":150")
                time.sleep(1)
                assert deck.peek(int(on))[0] == 3 and "running" in deck.Qmp().hmp("info status")
        finally:
            deck.stop()
        time.sleep(1)
    if not np.array_equal(*pictures):
        for name, a in zip(("ours", "original"), pictures):
            Image.fromarray(a.astype(np.uint8)).save(os.path.join(tempfile.gettempdir(), f"shortcut-held-{name}.png"))
        y, x = np.nonzero((pictures[0] != pictures[1]).any(2))
        pytest.fail(f"{len(x)} dots are others, x {x.min()} to {x.max()}, y {y.min()} to {y.max()}; see {tempfile.gettempdir()}/shortcut-held-*.png")


def test_the_tool(built, whole, tmp_path):
    out = str(tmp_path / "main")
    subprocess.run([os.sys.executable, os.path.join(fw.ROOT, "tools", "image.py"), built, out], check=True)
    with open(out, "rb") as f:
        assert f.read() == whole
