#!/usr/bin/env python3
"""A stick with a list of tracks worth looking at, for pictures: invented titles, artists and covers.

  demostick.py OUT.img

The test stick again (see coverstick.py), with eighteen more tracks in its database. All of them play the
same file: that of "Midnight Drive", whose waveform beforeafter.py replaces.
"""
import math
import shutil
import struct
import sys

from PIL import Image, ImageDraw

from coverstick import ARTISTS, ARTWORK, KEYS, PAGE, TRACKS, fill, jpeg, rows, strings, tables
from exfatstick import STICK

MADE_UP = (("Paper Lanterns", "Oda Verne", "8A", 124), ("Copper Rain", "Mira Holt", "9A", 126), ("Salt & Static", "Oda Verne", "8B", 126.5),
           ("Long Way Down The Stairs", "Kestrel Row", "11A", 128), ("Nightswimmer", "Tomo Arden", "4A", 122), ("Velvet Engine", "Mira Holt", "5A", 128),
           ("Blue Kiosk", "Solenne", "8A", 125), ("Harbour Lights (Dub)", "Kestrel Row", "7A", 123), ("Tangerine Hour", "Solenne", "10B", 127),
           ("Low Orbit", "Tomo Arden", "8A", 130), ("Fern", "Ines Quill", "2A", 120), ("Eleven Floors", "Ines Quill", "9A", 132),
           ("Neon Orchard", "Oda Verne", "6A", 128), ("Quiet Machines", "Tomo Arden", "12A", 134), ("Sundial", "Solenne", "3B", 121),
           ("After The Ferry", "Kestrel Row", "8A", 126), ("Glasshouse", "Ines Quill", "1A", 129), ("Second Sunrise", "Mira Holt", "8B", 128))
THE_FOUR = {"Midnight Drive": "11A", "Glass Harbour": "8A", "Slow Burner With A Rather Long Title": "5B", "Night Bus": "12B"}
COVERS = 9
STARS, COLOURS = (4, 5, 3, 0, 4, 5, 3, 2, 5, 0, 4, 1, 3, 5, 0, 4, 2, 3), (7, 0, 2, 0, 5, 7, 0, 3, 2, 0, 5, 0, 8, 0, 7, 0, 4, 2)      # rekordbox's numbers: 1 pink .. 8 purple


def cover(n, size):
    """circles, bars and waves in two or three colours"""
    back, one, two = (((24, 30, 66), (244, 114, 74), (250, 214, 140)), ((226, 222, 210), (30, 30, 34), (208, 60, 50)), ((14, 74, 74), (236, 226, 190), (232, 150, 50)),
                      ((92, 36, 96), (246, 176, 200), (255, 236, 220)), ((18, 18, 22), (90, 200, 220), (240, 240, 245)), ((236, 186, 60), (40, 40, 60), (200, 70, 60)),
                      ((60, 96, 60), (220, 230, 200), (30, 50, 40)), ((200, 80, 60), (250, 230, 210), (60, 30, 40)), ((40, 60, 140), (150, 190, 250), (255, 255, 255)))[n]
    im = Image.new("RGB", (240, 240), back)
    d = ImageDraw.Draw(im)
    if n % 3 == 0:
        d.ellipse((50, 40, 190, 180), fill=one)
        d.rectangle((0, 150, 240, 162), fill=two)
        d.rectangle((0, 176, 240, 184), fill=two)
    elif n % 3 == 1:
        for i in range(7):
            h = (60, 120, 90, 160, 110, 70, 130)[(i + n) % 7]
            d.rectangle((24 + 28 * i, 120 - h // 2, 42 + 28 * i, 120 + h // 2), fill=two if i == 3 else one)
    else:
        for k, c in enumerate((one, two, one)):
            d.line([(x, 80 + 40 * k + 22 * math.sin(x / 26 + k + n)) for x in range(0, 241, 4)], fill=c, width=13)
    return im.resize((size, size), Image.LANCZOS)


def text(s):
    return bytes([len(s) + 1 << 1 | 1]) + s.encode()


def titled(row, name):
    """a track's row with another title. rekordbox writes a row's texts in their order, without gaps, and the player counts on it: it
    copies a row as far as its last text reaches. A title that comes after that is read from memory that is somebody else's"""
    at = struct.unpack_from("<21H", row, 0x5E)
    assert list(at) == sorted(at)
    new = text(name)
    longer = len(new) - (at[18] - at[17])
    out = bytearray(row[:at[17]] + new + row[at[18]:])
    struct.pack_into("<3H", out, 0x5E + 2 * 18, *(o + longer for o in at[18:]))
    return bytes(out)


def append(d, table, new):
    """a page more at the end of a table that has rows"""
    at, spare = tables(d)[table], len(d) // PAGE
    _, page, first, last = struct.unpack_from("<4I", d, at)
    d += bytes(PAGE)
    struct.pack_into("<I", d, 12, spare + 1)
    struct.pack_into("<4I", d, at, table, spare, first, page)
    struct.pack_into("<I", d, last * PAGE + 12, page)
    body, places = b"", []
    for r in new:
        places.append(len(body))
        body += r + bytes(-len(r) % 4)
    n, groups = len(new), (len(new) + 15) // 16
    foot = 2 * n + 4 * groups
    assert 40 + len(body) + foot <= PAGE
    struct.pack_into("<6I", d, page * PAGE, 0, page, table, spare, 2, 0)
    struct.pack_into("<I2H2HI", d, page * PAGE + 24, n | n << 13 | 0x24 << 24, PAGE - 40 - len(body) - foot, len(body), 1, n - 1, 0)
    d[page * PAGE + 40:page * PAGE + 40 + len(body)] = body
    for i, p in enumerate(places):
        end = page * PAGE + PAGE - 36 * (i // 16)
        struct.pack_into("<H", d, end - 6 - 2 * (i % 16), p)
        struct.pack_into("<H", d, end - 4, struct.unpack_from("<H", d, end - 4)[0] | 1 << i % 16)


def database(d):
    d, title = bytearray(d), strings(d)
    names, artists = sorted({k for *_, k, _ in MADE_UP} | set(THE_FOUR.values())), sorted({a for _, a, _, _ in MADE_UP})
    own = {title(r, 17): r for r in rows(d, TRACKS)}
    like, count = own["Midnight Drive"], len(own)
    for i, r in enumerate(own.values()):
        struct.pack_into("<2I", d, r + 0x1C, i % COVERS + 1, names.index(THE_FOUR[title(r, 17)]) + 1)
    row = bytes(d[like:like + 0x158])
    new = []
    for i, (name, artist, key, bpm) in enumerate(MADE_UP):
        r = bytearray(row)
        struct.pack_into("<H", r, 2, 0x20 * (i % 9))
        struct.pack_into("<2I", r, 0x1C, (i * 4 + 1) % COVERS + 1, names.index(key) + 1)
        struct.pack_into("<I", r, 0x38, round(bpm * 100))
        struct.pack_into("<2I", r, 0x44, artists.index(artist) + 4, count + 1 + i)
        r[0x58:0x5A] = COLOURS[i], STARS[i]
        new.append(titled(r, name))
    for i in range(0, len(new), 9):
        append(d, TRACKS, new[i:i + 9])
    append(d, ARTISTS, [struct.pack("<2HI2B", 0x60, 0x20 * i, i + 4, 3, 10) + text(a) for i, a in enumerate(artists)])
    fill(d, KEYS, [struct.pack("<2I", i + 1, i + 1) + text(s) for i, s in enumerate(names)])
    fill(d, ARTWORK, [struct.pack("<I", i + 1) + text(f"/PIONEER/Artwork/00001/a{i + 1}.jpg") for i in range(COVERS)])
    return bytes(d)


def make(out):
    from pyfatfs.PyFatFS import PyFatFS
    shutil.copyfile(STICK, out)
    fs = PyFatFS(out, offset=63 * 512)
    try:
        path = "/PIONEER/rekordbox/export.pdb"
        d = database(fs.readbytes(path))
        fs.remove(path)
        fs.writebytes(path, d)
        fs.makedirs("/PIONEER/Artwork/00001")
        for i in range(COVERS):
            fs.writebytes(f"/PIONEER/Artwork/00001/a{i + 1}.jpg", jpeg(cover(i, 80)))
            fs.writebytes(f"/PIONEER/Artwork/00001/a{i + 1}_m.jpg", jpeg(cover(i, 240)))
    finally:
        fs.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    make(sys.argv[1])
