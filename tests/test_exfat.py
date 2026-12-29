"""exFAT sticks: played like FAT32 ones, and what the player saves is on them afterwards."""
import os
import shutil
import sys
import time

import numpy as np
import pytest

from conftest import STICK
from layout import OVER, OVER_WIDTH
from test_wave import CUE, HOT_A, MARKS, MEMORY, TRACK, assert_drawn, flags, pause, perform, play

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="hdiutil makes and checks the exFAT images")
WAVEPOS = 0x0E3413D4


@pytest.fixture(scope="session")
def exfat(tmp_path_factory):
    """exfat(table, scattered): an image of a stick with the test stick's files"""
    import exfatstick
    folder, made = tmp_path_factory.mktemp("exfat"), {}

    def get(table="mbr", scattered=False):
        if (table, scattered) not in made:
            made[table, scattered] = str(folder / f"{table}{scattered}.img")
            exfatstick.make(made[table, scattered], table, scattered)
        return made[table, scattered]
    return get


def contents(folder):
    return {os.path.relpath(os.path.join(d, n), folder): open(os.path.join(d, n), "rb").read()
            for d, _, names in os.walk(folder) for n in names if not n.startswith(("fill", "."))}


def fat_contents(image):
    from pyfatfs.PyFatFS import PyFatFS
    fs = PyFatFS(image, offset=63 * 512, read_only=True)
    return {p.lstrip("/"): fs.readbytes(p) for p in fs.walk.files("/")}


@pytest.mark.parametrize("table,scattered", [("gpt", False), ("none", False), ("mbr", True)],
                         ids=["GPT", "no partition table", "MBR, files in pieces"])
def test_a_track_plays(start, layout, stick, exfat, table, scattered):
    import cost
    from tryui import EXFAT, EXFAT_END
    player = start(args=cost.args())
    player.change_stick(exfat(table, scattered))
    s = cost.span(3)
    layer = sum(c for (a, _), (c, _) in s.items() if EXFAT <= a & 0x1FFFFFFF < EXFAT_END) / cost.runs(s, cost.PAINTER)
    assert 0 < layer < 3000, f"{layer:,.0f} instructions per picture"           # 600 while playing, of 2,900,000
    pause(player)
    assert_drawn(player, layout, stick)                     # its three bands, from the .2EX file on this stick
    for part in (.8, .4):                                   # and the sound from anywhere in the file
        player.touch(round(OVER + OVER_WIDTH * part), 440, 400)
        player.wait(lambda: abs(player.u32(WAVEPOS) / player.u32(TRACK) - part) < .015, f"{part:.0%} of the track", 4)
        play(player)
        time.sleep(1.5)
        assert player.u32(WAVEPOS) > part * player.u32(TRACK) and player.alive()
        pause(player)
    assert player.next_track() == "Midnight Drive"
    pause(player)
    assert_drawn(player, layout, stick)


def save(player):
    """a memory point and a hot cue on the second beat of the track just loaded, then on to the next one"""
    def cue_point():
        return [int(i) for i in np.nonzero(np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3] & 4)[0]]
    player.wait(lambda: player.u32(WAVEPOS) > 48, "the second beat")
    pause(player)
    player.key(CUE)                                         # stopped: the cue point is here now, or on the nearest beat
    beat = 60 / 134 * 150
    assert player.wait(cue_point, "the cue point") == [round(beat)], "not on the second beat"
    for _ in range(3):                                      # the slow original screen misses a touch now and then
        if not flags(player) & 3:
            player.original(*MEMORY)
            time.sleep(1.5)
    assert flags(player) & 3, "no memory point"
    perform(player, HOT_A)
    assert flags(player) & 0x20
    time.sleep(2)
    player.next_track()
    time.sleep(1.5)


@pytest.fixture(scope="module")
def saved_on_fat(built, tmp_path_factory):
    """what the original's own file system makes of save()"""
    from conftest import Deck
    image = str(tmp_path_factory.mktemp("fat") / "fat.img")
    shutil.copyfile(STICK, image)
    d = Deck(built)
    try:
        d.change_stick(image, keep=True)
        save(d)
    finally:
        d.d.stop()
    time.sleep(1)
    return fat_contents(image)


@pytest.mark.parametrize("scattered", [False, True], ids=["whole files", "files in pieces"])
def test_cues_are_saved(start, exfat, saved_on_fat, tmp_path, scattered):
    import exfatstick
    image = str(tmp_path / "stick.img")
    shutil.copyfile(exfat("mbr", scattered), image)
    before = fat_contents(STICK)
    player = start()
    player.change_stick(image, keep=True)
    save(player)
    player.change_stick(image, keep=True)                   # out and in again: they are read back
    assert player.title() == "Glass Harbour"
    marks = np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3]
    assert marks[67] & 0x20 and marks[67] & 3               # hot cue A, memory point: both on the second beat
    player.d.stop()
    time.sleep(1)
    code, said = exfatstick.read(image, str(tmp_path / "files"))
    assert code == 0 and "appears to be OK" in said, said
    after = contents(tmp_path / "files")
    changed = {n for n in after if after[n] != before.get(n)} | before.keys() - after.keys()
    assert any(n.endswith("ANLZ0000.DAT") for n in changed) and any(n.endswith("ANLZ0000.EXT") for n in changed)
    assert changed == {n for n in saved_on_fat if saved_on_fat[n] != before.get(n)}, "other files than on a FAT stick"
    different = [n for n in changed if after[n] != saved_on_fat[n]]
    assert not [n for n in different if "ANLZ" in n], different


@pytest.mark.parametrize("cluster,scattered", [(4096, False), (4096, True), (32768, True)], ids=["whole files", "files in pieces", "large clusters"])
def test_a_stick_that_fails(tmp_path, cluster, scattered):
    """the layer alone, on this computer: reads, writes and allocations fail, sticks are pulled in the middle of a save. Nothing that was
    saved is lost, no other file changes, no memory stays behind. See exfat/test/faults.c"""
    import random
    import subprocess

    import exfatstick
    from conftest import ROOT
    r, folder, image = random.Random(5), tmp_path / "files", str(tmp_path / "stick.img")

    def put(name, size):
        os.makedirs(os.path.dirname(folder / name), exist_ok=True)
        (folder / name).write_bytes(r.randbytes(size))
    for i in range(36):
        for e in ("DAT", "EXT", "2EX"):
            put(f"PIONEER/USBANLZ/P{i:03X}/{i * 7919:08X}/ANLZ0000.{e}", r.choice([90, 512, 4096, 5000, 17000, 40000]))
    put("PIONEER/rekordbox/export.pdb", 300000)
    put("empty.txt", 0)
    for i in range(60):
        put(f"Contents/Artist {i % 9}/Album \u00e9 {i % 3}/{i:02d} A rather long name for a track, number {i}.mp3", r.randrange(60000))
    for i in range(160):
        put(f"many/file {i}.txt", r.randrange(700))
    exfatstick.make(image, "none", scattered, "48m" if cluster == 4096 else "96m", folder=str(folder), cluster=cluster, piece=cluster)
    layer = os.environ.get("EXFAT_SRC", os.path.join(ROOT, "exfat"))
    subprocess.run(["clang", "-O1", "-g", "-fsanitize=address,undefined", "-Wall", "-Wextra", "-Werror", "-o", str(tmp_path / "faults"),
                    f"{layer}/test/faults.c", *(f"{layer}/src/{n}.c" for n in ("x2f", "x2w", "exfat_ro"))], check=True)
    said = subprocess.run([str(tmp_path / "faults"), image, "1", "60"], capture_output=True, text=True)
    print(said.stdout)
    assert said.returncode == 0, said.stdout + said.stderr[:3000]
