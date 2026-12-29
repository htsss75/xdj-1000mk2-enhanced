"""A mistake of ours does not stop the music (deck/rescue.c). An instruction that is none is put where ours, or the firmware, is about
to go on. On the original every such error stops the whole player, sound included, until it is switched off."""
import hashlib
import os
import shutil
import subprocess
import sys
import time

import numpy as np
import pytest
from conftest import MODEW, POSMS, ROOT, TRACK
from test_analysis import HEAP_FREE, SEMAPHORES, cache, forget
from test_exfat import exfat  # noqa: F401
from test_wave import HOT_A, MEMORY, pause, perform, play

NONE = b"\xfd\xff"                          # an instruction that is none, for this processor
ILLEGAL, ERROR = 0x180, 0x0D737D44          # its number for that; what the firmware notes before it stops everything
READ_PANEL, HOW_MANY = 0x09248BE4, 0x09452D40           # firmware: takes a report apart; reads how many entries a part of an analysis file has


@pytest.fixture(scope="module")
def place(built):
    out = {}
    for name in ("ui", "exfat"):
        r = subprocess.run([os.path.join(ROOT, "work", "sh-tools", "bin", "sh-elf-nm"), os.path.join(built, name + ".elf")],
                           check=True, capture_output=True, text=True)
        out.update({v[2]: int(v[0], 16) for v in map(str.split, r.stdout.splitlines()) if len(v) == 3})
    return out


def spoil(player, at):
    """the way back"""
    player.mistaken = True
    g = player.d.Gdb()
    was = g.read(at, 2)
    g.write(at, NONE)
    g.close()
    return lambda: player.d.write(at, was)


def plays(player, seconds=2):
    """without a gap: never at one place for longer than a third of a second (a busy computer plays slowly)"""
    begin = moved = time.time()
    at = player.u32(POSMS)
    while time.time() - begin < seconds:
        time.sleep(.02)
        now = player.u32(POSMS)
        if now != at:
            at, moved = now, time.time()
        if time.time() - moved > .33:
            return False
    return True


@pytest.mark.parametrize("where", ["_flush", "_report", "_filter_now", "_touched"], ids=["drawing", "the panel", "a key", "a finger"])
def test_the_original_goes_on(start, place, where):
    """the track plays through it, and from then on screens and keys are the original's"""
    stock = start(ours=False)
    top = stock.screen()[8:66, 100:780]
    player = start()
    assert not np.array_equal(player.screen()[8:66, 100:780], top) and plays(player)
    before = player.u32(POSMS)
    spoil(player, place[where])
    if where == "_touched":
        player.touch(400, 200)
    assert plays(player) and player.u32(POSMS) > before
    assert player.mistakes()[:3] == (1, ILLEGAL, place[where]) and player.u32(place["_ui_on"]) == 3
    player.wait(lambda: np.array_equal(player.screen()[8:66, 100:780], top), "the original's screen", 5)
    player.next_track()
    assert plays(player)
    player.key("0x13:0x04")
    player.wait(lambda: player.u32(MODEW) == 2, "the original's list")
    player.touch(400, 200)
    player.shortcut()
    assert plays(player) and player.mistakes()[0] == 1 and not any(player.d.peek(ERROR, 3))


def test_files_that_stop_the_firmware(start, place):
    """in the reading of analysis files: these are not there then, everything else goes on. And nothing is used up by it: the
    firmware can have six folders and some ten files open, and with none left it finds no analysis file any more"""
    player = start()

    def around(first):
        """all four tracks, read from the stick"""
        for i in range(4):
            forget(player, first + i)
            player.next_track()
            player.wait(lambda: player.u32(TRACK) and player.u32(POSMS) > 300, "it to play", 10)
    around(0)
    around(4)
    free = player.u32(HEAP_FREE)
    back = spoil(player, HOW_MANY)
    around(8)
    back()
    n = player.mistakes()[0]
    assert n > 20, n
    around(12)
    assert set(cache(player)[-1]) >= {"EXT", "2EX"}, "the files are read again"
    assert abs(player.u32(HEAP_FREE) - free) < 1000, "bytes lost"
    assert plays(player) and player.alive() and player.u32(place["_ui_on"]) == 1
    assert player.mistakes()[0] == n and not any(player.d.peek(ERROR, 3))
    assert int.from_bytes(player.bytes(player.u32(SEMAPHORES + 4 * 83) + 4, 2), "little") == 1, "the loader's lock is free"


@pytest.mark.skipif(sys.platform != "darwin", reason="hdiutil makes the exFAT stick")
def test_the_exfat_layer(start, place, exfat, tmp_path):   # noqa: F811
    """what was read then has failed, a track perhaps; the next ones load. And nothing is written on a stick any more"""
    image = str(tmp_path / "stick.img")
    shutil.copyfile(exfat(), image)
    player = start()
    player.change_stick(image, keep=True)
    back = spoil(player, place["_x2f_read"])
    player.key("0x12:0x02")
    player.wait(lambda: player.mistakes()[0], "the mistake", 10)
    back()
    time.sleep(6)
    n = player.mistakes()[0]
    if not player.u32(TRACK):                   # E-8302. TRACK >| does nothing then, on the original either: from the list
        player.key("0x13:0x04")
        player.wait(lambda: player.u32(MODEW) == 2, "the list")
        time.sleep(1)
        player.key("0x11:0x01")
        player.wait(lambda: player.u32(TRACK) and player.u32(MODEW) == 1, "the track", 8)
    with open(image, "rb") as f:
        before = hashlib.file_digest(f, "sha256").digest()
    pause(player)
    player.original(*MEMORY)                    # it is not set: the firmware shows no point that it could not save
    time.sleep(1.5)
    perform(player, HOT_A)
    time.sleep(1.5)
    play(player)
    for _ in range(3):
        player.next_track()
        player.wait(lambda: player.u32(POSMS) > 300, "it to play", 6)
    assert plays(player) and player.alive() and player.u32(place["_ui_on"]) == 1
    assert player.mistakes()[0] == n and not any(player.d.peek(ERROR, 3))
    player.d.stop()
    with open(image, "rb") as f:
        assert hashlib.file_digest(f, "sha256").digest() == before, "written"


def test_a_mistake_of_the_firmware(start, place):
    """is left to the firmware, as before: we do not know what it was doing"""
    player = start()
    spoil(player, READ_PANEL)
    player.wait(lambda: any(player.d.peek(ERROR, 3)), "the firmware's own way", 5)
    assert player.d.peek(ERROR, 2) == (ILLEGAL, READ_PANEL) and not player.mistakes()[0]
