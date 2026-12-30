"""The update file (tools/update.py), and the ways a player can go with one: from 1.45 to ours, from ours to a later one of ours, from ours
back to 1.45. By the update mode (LOOP IN and RELOOP/EXIT held at power-on), which is a part of the program that is replaced, and by the
program for emergencies, which starts by itself when the main one is damaged: an update that was cut short. What the player's flash
memory holds is a file here, and in the end it has to be right to the byte."""
import os
import subprocess
import sys
import time

import deck
import exfatstick
import fw
import image
import numpy as np
import pytest
import tryui
import update
from test_image import power_on

mac = pytest.mark.skipif(sys.platform != "darwin", reason="hdiutil makes the stick")
LOOKED_AT, KEYS = 0x095404F8, 0x0E325064                # where the keys held at power-on are looked at, once; a word for each key
LOOP_IN, RELOOP = 109, 114
MAIN = slice(image.PACKED, image.PACKED_END)            # what an update erases and writes


@pytest.fixture(scope="module")
def whole(built):
    return image.image(built)


@pytest.fixture(scope="module")
def flashes(whole):
    """what the memory holds with each program in it"""
    official = image.flash()
    older = whole[:-1] + bytes([whole[-1] ^ 1])
    return {"1.45": official, "ours": image.ours_in(official, whole), "an older one of ours": image.ours_in(official, older)}


@pytest.fixture(scope="module")
def files(whole):
    return {"1.45": image.official(), "ours": update.ours(image.official(), image.packed(whole))}


@pytest.fixture(scope="module")
def stick(files, tmp_path_factory):
    """a FAT32 stick with one of the update files on it"""
    def make(which):
        t = str(tmp_path_factory.mktemp("update"))
        dmg, at = os.path.join(t, "a.dmg"), os.path.join(t, "at")
        os.makedirs(at)
        exfatstick.hdiutil("create", "-size", "80m", "-fs", "FAT32", "-layout", "MBRSPUD", "-volname", "UPDATE", dmg)
        exfatstick.hdiutil("attach", dmg, "-nobrowse", "-noautoopen", "-mountpoint", at)
        try:
            with open(os.path.join(at, "XDJ1KMK2.UPD"), "wb") as f:
                f.write(files[which])
            subprocess.run(["dot_clean", "-m", at], check=True)
        finally:
            exfatstick.hdiutil("detach", "-force", at)
        exfatstick.hdiutil("convert", dmg, "-format", "UDTO", "-o", os.path.join(t, "b"))
        return os.path.join(t, "b.cdr")
    return make


def written(path, wanted, seconds=420):
    """wait until the flash memory holds that program"""
    t = time.time()
    while time.time() - t < seconds:
        with open(path, "rb") as f:
            now = f.read()
        if now[MAIN] == wanted[MAIN]:
            return now
        time.sleep(3)
    pytest.fail(f"not written: {(np.frombuffer(now[MAIN], np.uint8) != np.frombuffer(wanted[MAIN], np.uint8)).sum()} bytes are others")


def comes_up(path, whole, ours):
    """switched off and on again: the screens of the program that was put in"""
    on = int.from_bytes(whole[tryui.CODE + 12 - fw.BASE:][:4], "little")
    try:
        seen = power_on({"DECK_FLASH": path}, on)
    finally:
        deck.stop()
    assert (seen[-1][0] == 1) == ours


def test_the_file(whole, flashes, files):
    official = files["1.45"]
    main, panel = update.parts(official)
    assert update.file([main, panel]) == official
    size = int.from_bytes(flashes["1.45"][image.PACKED:][:4], "little") + 6
    assert update.ours(official, flashes["1.45"][image.PACKED:][:size], update.OFFICIAL) == official, "Pioneer's program put in: Pioneer's file"
    assert image.flash(files["ours"]) == flashes["ours"]
    ours = update.parts(files["ours"])
    assert ours[1] == panel and ours[0][:32] == main[:32].replace(b"1.45", b"1.46")
    for broken in (files["ours"][:-1], files["ours"][:5000000] + b"0" + files["ours"][5000001:], b"PK" + official):
        with pytest.raises(AssertionError):
            update.parts(broken)


@mac
@pytest.mark.parametrize("before, after", [("1.45", "ours"), ("an older one of ours", "ours"), ("ours", "1.45")])
def test_the_update_mode(before, after, whole, flashes, start, stick, tmp_path):
    """1.45 passes over an update that does not have a higher number than its own, and ours says 1.45 too: ours takes any"""
    path, usb = str(tmp_path / "flash"), stick(after)
    with open(path, "wb") as f:
        f.write(flashes[before])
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
        time.sleep(3)                       # after one second it has not always noticed, and waits for a stick for ever
        deck.plug(usb)
        now = written(path, flashes[after])
    finally:
        deck.stop()
    assert now[:image.PACKED_END] == flashes[after][:image.PACKED_END], "and nothing else than settings has changed"
    comes_up(path, whole, after == "ours")


@mac
@pytest.mark.parametrize("after", ["ours", "1.45"])
def test_an_update_cut_short(after, whole, flashes, start, stick, tmp_path):
    """the power went off while ours was written: half of it is there. Pioneer's program for emergencies asks for the stick"""
    path, usb, half = str(tmp_path / "flash"), stick(after), image.PACKED + 0x500000
    with open(path, "wb") as f:
        f.write(flashes["ours"][:half] + b"\xff" * (image.PACKED_END - half) + flashes["ours"][image.PACKED_END:])
    try:
        deck.start("", {"DECK_FLASH": path, "DECK_FLASH_KEEP": "1"})
        time.sleep(4)
        assert deck.shot(os.path.join(deck.RUN, "red.png")).convert("RGB").getpixel((5, 5)) == (255, 0, 0), "MAIN CPU ERROR, on red"
        deck.unplug()
        time.sleep(3)
        deck.plug(usb)
        now = written(path, flashes[after])
    finally:
        deck.stop()
    assert now[:image.PACKED_END] == flashes[after][:image.PACKED_END]
    comes_up(path, whole, after == "ours")
