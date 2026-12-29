"""A stick whose rekordbox database is damaged: a text in it that says a wrong length (ui_words() in deck/ui.c). The original gets no memory
for so long a text and writes all the same, from address 0 on, or stops at an odd address."""
import shutil
import struct
import time

import pytest
from conftest import MODEW, POSMS, STICK, TRACK
from coverstick import TRACKS, rows, strings

BROKEN = "Midnight Drive"                       # the second track of the first album; the first one stays as it is


def damage(out, head, off):
    """the title begins, off a word's start, with these bytes"""
    from pyfatfs.PyFatFS import PyFatFS
    shutil.copyfile(STICK, out)
    fs, path = PyFatFS(out, offset=63 * 512), "/PIONEER/rekordbox/export.pdb"
    try:
        d = bytearray(fs.readbytes(path))
        row = next(r for r in rows(d, TRACKS) if strings(d)(r, 17) == BROKEN)
        at = row + struct.unpack_from("<H", d, row + 0x5E + 2 * 17)[0]
        new = (at + 3 & ~3) + off
        d[new:new + 4] = head
        struct.pack_into("<H", d, row + 0x5E + 2 * 17, new - row)
        fs.remove(path)
        fs.writebytes(path, bytes(d))
    finally:
        fs.close()


@pytest.mark.parametrize("head, off", [(b"\x90\0\0\0", 0), (b"\x90\x10\0\0", 1), (b"\0\0\0\0", 0), (b"\x40\xff\xff\xff", 0), (b"\1abc", 0)],
                         ids=["less than nothing", "at an odd address", "no kind", "16 million letters", "a short one of less than nothing"])
def test_a_title_with_a_wrong_length(start, tmp_path, head, off):
    """it is empty. The track plays, and so do the others"""
    image = str(tmp_path / "damaged.img")
    damage(image, head, off)
    player = start()
    player.change_stick(image)
    first = player.u32(TRACK)
    player.key("0x12:0x02")
    player.wait(lambda: player.u32(TRACK) not in (0, first) and 100 < player.u32(POSMS) < 20000, "the damaged track to play", 12)
    time.sleep(1)
    assert player.title() == ""
    player.key("0x13:0x04")
    player.wait(lambda: player.u32(MODEW) == 2, "the list")
    assert player.alive()
