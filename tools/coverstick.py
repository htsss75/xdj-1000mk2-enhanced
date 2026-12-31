#!/usr/bin/env python3
"""The test stick with keys and covers, which it has none of, in an image file.

  coverstick.py OUT.img

A copy of the emulator's FAT stick. In its rekordbox database the tracks get a key, in the
two notations rekordbox exports, and all but one a cover, drawn here: 80 x 80 and 240 x 240
JPEG files, like rekordbox's. Two artists get other names: one with letters beyond ASCII, one
that is longer than the screen is wide.
"""
import io
import os
import shutil
import struct
import sys

from PIL import Image, ImageDraw

from exfatstick import STICK

PAGE, KEYS, ARTWORK, TRACKS, ARTISTS = 4096, 5, 13, 0, 2
KEY = {"Midnight Drive": "F#m", "Glass Harbour": "8A", "Slow Burner With A Rather Long Title": "Eb", "Night Bus": "12B"}
ARTIST = {"Test Artist Two": "\u2605\u2606 \u25d0\u25cf \u2665 \u00c9te\u0301 \u00e0 No\u00ebl \u2019na \u2013 \u65e5\u672c",
          "Test Artist Three": "Test Artist With A Name That Goes On And On And On And Does Not Fit In Its Wide Column"}
COVER = {"Midnight Drive": 1, "Glass Harbour": 2, "Slow Burner With A Rather Long Title": 3}


def cover(n, size):
    """something that shows when it is turned, mirrored or in the wrong colours"""
    im = Image.new("RGB", (240, 240), ((190, 20, 60), (15, 60, 170), (20, 120, 60))[n - 1])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 239, 60), fill=(245, 170, 30))
    d.ellipse((90, 90, 220, 220), fill=(250, 250, 250))
    d.polygon(((0, 239), (0, 120), (100, 239)), fill=(0, 0, 0))
    return im.resize((size, size), Image.LANCZOS)


def jpeg(im):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88, subsampling="4:2:0")
    return out.getvalue()


def strings(d):
    """a track's strings, by their number"""
    def one(o):
        if d[o] & 1:
            return d[o + 1:o + (d[o] >> 1)].decode("latin1")
        n, = struct.unpack_from("<H", d, o + 1)
        return d[o + 4:o + n].decode("utf-16-le" if d[o] & 16 else "latin1")
    return lambda row, k: one(row + struct.unpack_from("<H", d, row + 0x5E + 2 * k)[0])


def tables(d):
    return {struct.unpack_from("<I", d, 28 + 16 * i)[0]: 28 + 16 * i for i in range(struct.unpack_from("<I", d, 8)[0])}


def rows(d, table):
    """where the rows of a table are"""
    _, _, page, last = struct.unpack_from("<4I", d, tables(d)[table])
    while True:
        at = page * PAGE
        if not d[at + 27] & 0x40:
            count = struct.unpack_from("<I", d, at + 24)[0] & 0x1FFF
            for i in range(count):
                foot = at + PAGE - 36 * (i // 16)
                if struct.unpack_from("<H", d, foot - 4)[0] >> i % 16 & 1:
                    yield at + 40 + struct.unpack_from("<H", d, foot - 6 - 2 * (i % 16))[0]
        if page == last:
            return
        page, = struct.unpack_from("<I", d, at + 12)


def fill(d, table, rows):
    """the first rows of a table that is empty: its data page is reserved already"""
    at = tables(d)[table]
    _, page, first, last = struct.unpack_from("<4I", d, at)
    assert first == last and not any(d[page * PAGE:page * PAGE + PAGE]) and len(rows) <= 16
    spare = len(d) // PAGE
    d += bytes(PAGE)
    struct.pack_into("<I", d, 12, spare + 1)
    struct.pack_into("<4I", d, at, table, spare, first, page)
    struct.pack_into("<I", d, first * PAGE + 12, page)
    struct.pack_into("<I", d, first * PAGE + 44, page)
    body, places = b"", []
    for r in rows:
        places.append(len(body))
        body += r + bytes(-len(r) % 4)
    n, foot = len(rows), 4 + 2 * len(rows)
    struct.pack_into("<6I", d, page * PAGE, 0, page, table, spare, 2, 0)
    struct.pack_into("<I2H2HI", d, page * PAGE + 24, n | n << 13 | 0x24 << 24, PAGE - 40 - len(body) - foot, len(body), 1, n - 1, 0)
    d[page * PAGE + 40:page * PAGE + 40 + len(body)] = body
    end = page * PAGE + PAGE
    struct.pack_into("<2H", d, end - 4, (1 << n) - 1, 1 << n - 1)
    for i, p in enumerate(places):
        struct.pack_into("<H", d, end - 6 - 2 * i, p)


def database(d, key=KEY, artwork=COVER):
    d, title = bytearray(d), strings(d)
    names = sorted(set(key.values()))

    def text(s):
        return bytes([len(s) + 1 << 1 | 1]) + s.encode() if s.isascii() else struct.pack("<BHB", 0x90, 4 + 2 * len(s), 0) + s.encode("utf-16-le")
    for row in list(rows(d, TRACKS)):
        t = title(row, 17)
        struct.pack_into("<2I", d, row + 0x1C, artwork.get(t, 0), names.index(key[t]) + 1 if t in key else 0)
    for row in list(rows(d, ARTISTS)):          # how far from the row its name is, in one byte: behind all rows there is room
        old = d[row + 11:row + 10 + (d[row + 10] >> 1)].decode()
        if old in ARTIST:
            page, new = row // PAGE * PAGE, text(ARTIST[old])
            free, used = struct.unpack_from("<2H", d, page + 28)
            at = page + 40 + used
            assert at - row < 256 and len(new) <= free
            d[row + 9], d[at:at + len(new)] = at - row, new
            struct.pack_into("<2H", d, page + 28, free - len(new), used + len(new))
    fill(d, KEYS, [struct.pack("<2I", i + 1, i + 1) + text(s) for i, s in enumerate(names)])
    fill(d, ARTWORK, [struct.pack("<I", i) + text(f"/PIONEER/Artwork/00001/a{i}.jpg") for i in sorted(set(artwork.values()))])
    return bytes(d)


def make(out):
    from pyfatfs.PyFatFS import PyFatFS
    shutil.copyfile(STICK, out)
    fs = PyFatFS(out, offset=63 * 512)
    try:
        path = "/PIONEER/rekordbox/export.pdb"
        d = database(fs.readbytes(path))
        fs.remove(path)                         # written over, pyfatfs loses it
        fs.writebytes(path, d)
        fs.makedirs("/PIONEER/Artwork/00001")
        for i in set(COVER.values()):
            fs.writebytes(f"/PIONEER/Artwork/00001/a{i}.jpg", jpeg(cover(i, 80)))
            fs.writebytes(f"/PIONEER/Artwork/00001/a{i}_m.jpg", jpeg(cover(i, 240)))
    finally:
        fs.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    make(sys.argv[1])
