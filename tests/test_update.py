"""The way back: Pioneer's own update to 1.45, put over a player that runs ours. Both of its ways, with what the player's flash memory
holds in a file: the update mode (LOOP IN and RELOOP/EXIT held at power-on), which is a part of the program that is replaced, and
the program for emergencies, which starts by itself when the main one is damaged: an update that was cut short."""
import os
import shutil
import subprocess
import sys
import time

import deck
import exfatstick
import image
import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="hdiutil makes the stick")
LOOKED_AT, KEYS = 0x095404F8, 0x0E325064                # where the keys held at power-on are looked at, once; a word for each key
LOOP_IN, RELOOP = 109, 114
MAIN = slice(image.PACKED, image.PACKED_END)            # what an update erases and writes


@pytest.fixture(scope="module")
def official():
    return image.flash()


@pytest.fixture(scope="module")
def stick(tmp_path_factory):
    """a FAT32 stick with the official update on it"""
    t = str(tmp_path_factory.mktemp("update"))
    dmg, at = os.path.join(t, "a.dmg"), os.path.join(t, "at")
    os.makedirs(at)
    exfatstick.hdiutil("create", "-size", "80m", "-fs", "FAT32", "-layout", "MBRSPUD", "-volname", "UPDATE", dmg)
    exfatstick.hdiutil("attach", dmg, "-nobrowse", "-noautoopen", "-mountpoint", at)
    try:
        shutil.copyfile(image.UPDATE, os.path.join(at, "XDJ1KMK2.UPD"))
        subprocess.run(["dot_clean", "-m", at], check=True)
    finally:
        exfatstick.hdiutil("detach", "-force", at)
    exfatstick.hdiutil("convert", dmg, "-format", "UDTO", "-o", os.path.join(t, "b"))
    return os.path.join(t, "b.cdr")


def written(path, official, seconds=420):
    """wait until the flash memory holds the official program"""
    t = time.time()
    while time.time() - t < seconds:
        with open(path, "rb") as f:
            now = f.read()
        if now[MAIN] == official[MAIN]:
            return now
        time.sleep(3)
    pytest.fail(f"not written: {sum(a != b for a, b in zip(now[MAIN], official[MAIN]))} bytes are others")


def test_the_update_mode_puts_the_original_back(built, start, official, stick, tmp_path):
    """1.45 passes over an update that has its own number, and ours has that number too"""
    path = str(tmp_path / "flash")
    with open(path, "wb") as f:
        f.write(image.ours_in(official, image.image(built)))
    try:
        deck.start("", {"DECK_FLASH": path, "DECK_FLASH_KEEP": "1"})
        g = deck.Gdb()                      # the emulated panel's first report never has a key in it, and that is the one that counts
        assert g.cmd(b"Z0,%x,2" % LOOKED_AT) == b"OK" and g.cont(60), "the keys are never looked at"
        for k in (LOOP_IN, RELOOP):
            g.write(KEYS + 4 * k, b"\1\0\0\0")
        g.cmd(b"z0,%x,2" % LOOKED_AT)
        g.close()
        time.sleep(3)
        deck.unplug()
        time.sleep(1)
        deck.plug(stick)
        now = written(path, official)
    finally:
        deck.stop()
    assert now[:image.PACKED_END] == official[:image.PACKED_END], "and nothing else than settings has changed"


def test_an_update_cut_short(built, start, official, stick, tmp_path):
    """the power went off while ours was written: half of it is there. Pioneer's program for emergencies asks for the stick"""
    path = str(tmp_path / "flash")
    ours = image.ours_in(official, image.image(built))
    half = image.PACKED + 0x500000
    with open(path, "wb") as f:
        f.write(ours[:half] + b"\xff" * (image.PACKED_END - half) + ours[image.PACKED_END:])
    try:
        deck.start("", {"DECK_FLASH": path, "DECK_FLASH_KEEP": "1"})
        time.sleep(4)
        assert deck.shot(os.path.join(deck.RUN, "red.png")).convert("RGB").getpixel((5, 5)) == (255, 0, 0), "MAIN CPU ERROR, on red"
        deck.unplug()
        time.sleep(1)
        deck.plug(stick)
        now = written(path, official)
    finally:
        deck.stop()
    assert now[:image.PACKED_END] == official[:image.PACKED_END]
