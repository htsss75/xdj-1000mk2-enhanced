#!/usr/bin/env python3
"""The test stick with WAV files in place of its MP3 files, in an image file.

  wavstick.py OUT.img

A copy of the emulator's FAT stick. Its four tracks are the same sound in four kinds of WAV file. Three are plain samples and
play; two of these say so in the newer way ("extensible"), which many programs write and the original firmware refuses. The
fourth is in the newer way too but holds floating point numbers, which the player cannot play.
"""
import array
import math
import shutil
import struct
import sys

from coverstick import TRACKS, rows, strings
from exfatstick import STICK

SECONDS = 20
# (extensible, format, bits, rate)
KIND = {"Midnight Drive": (False, 1, 16, 44100), "Glass Harbour": (True, 1, 16, 44100),
        "Slow Burner With A Rather Long Title": (True, 1, 24, 48000), "Night Bus": (True, 3, 32, 44100)}
WAV = 11                        # the kind of file in rekordbox's database
REST = bytes.fromhex("000000001000800000aa00389b71")       # the end of the long name of every format in the newer way


def wav(extensible, form, bits, rate):
    one = [math.sin(2 * math.pi * 220 * i / rate) * math.exp(-6 * (i % (rate // 2)) / rate) * .6 for i in range(rate)]
    if form == 3:
        data = b"".join(struct.pack("<2f", v, v) for v in one)
    elif bits == 24:
        data = b"".join(int(v * 0x7FFFFF).to_bytes(3, "little", signed=True) * 2 for v in one)
    else:
        data = array.array("h", [int(v * 0x7FFF) for v in one for _ in "lr"]).tobytes()
    data *= SECONDS
    size = bits // 8 * 2
    head = struct.pack("<HHIIHH", 0xFFFE if extensible else form, 2, rate, rate * size, size, bits)
    if extensible:
        head += struct.pack("<HHIH", 22, bits, 3, form) + REST
    body = b"WAVEfmt " + struct.pack("<I", len(head)) + head + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def make(out, kind=KIND):
    from pyfatfs.PyFatFS import PyFatFS
    shutil.copyfile(STICK, out)
    fs = PyFatFS(out, offset=63 * 512)
    base = "/PIONEER/rekordbox/export.pdb"
    d = bytearray(fs.readbytes(base))
    for row in rows(d, TRACKS):
        text = strings(d)
        title = next(t for t in kind if any(text(row, k) == t for k in range(21)))
        path = next(p for p in (text(row, k) for k in range(21)) if p.startswith("/Contents/"))
        assert struct.unpack_from("<H", d, row + 0x5A) == (1,)
        struct.pack_into("<H", d, row + 0x5A, WAV)
        fs.remove(path)
        fs.writebytes(path[:-3] + "wav", wav(*kind[title]))
    while b".mp3" in d:
        i = d.index(b".mp3")
        d[i:i + 4] = b".wav"
    fs.remove(base)                             # written over, pyfatfs loses it
    fs.writebytes(base, bytes(d))
    fs.close()


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    make(sys.argv[1])
