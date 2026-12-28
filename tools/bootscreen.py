#!/usr/bin/env python3
"""The start-up screen: the Pioneer DJ logo in white and in the middle, no other logo, and our name for the version.

  bootscreen.py MAIN_IMAGE OUT      MAIN_IMAGE: the main processor's image of 1.45, unpacked

The firmware's own logo is dark red, above a second one, with "Ver 1.45" at the right. UTILITY also gets our name. What
the player tells the others over LINK stays 1.45.

No picture comes with this: the firmware has the logo three times, dark to bright, for it to fade in, and those are
given another colour. Where the pictures are was found by XDJ-1000MK2 Plus, which can put in others.
"""
import struct
import sys

import numpy as np

BASE, UNCACHED = 0x08000000, 0xA8000000     # where the image is in memory, and how the firmware itself points at its texts
TABLE, EACH = 0x120000, 44                  # the firmware's pictures: +4 width, height; +0x18 2 = 16-bit colours; +0x20 where, from the table on
LOGO = (0x225, .25), (0x226, .5), (0x227, 1)            # and how bright each one is to be
SIZE = 600, 100
OTHER = 0x228, (400, 88)                    # the second logo at its darkest. It is not shown any more: our texts are in its place
AT = 100, 190                               # the logo; what is drawn of it is in the middle of the screen
TEXT = 160, 320, 640, 342                   # and the box of the version under it
CENTRED = 3

SHOWN, UTILITY = b"Ver 1.45 Enhanced\0", b"Ver %s E1\0"           # %s is the number, 1.45
# the start-up goes through six steps: which element, its picture, x, y, how many ms
STEPS = 0x15F5E38
OLD = (2, 549, 100, 116, 100, 0), (2, 550, 100, 116, 100, 0), (2, 551, 100, 116, 500, 0), \
      (3, 552, 202, 230, 100, 0), (3, 553, 202, 230, 100, 0), (3, 554, 202, 230, 1400, 0)
NEW = tuple((2, min(p, 551), *AT, ms, 0) for _, p, _, _, ms, _ in OLD)          # the other logo's steps show ours again


def place(image, number, size=SIZE):
    at = TABLE + number * EACH
    assert struct.unpack_from("<2H", image, at + 4) == size and image[at + 0x18] == 2, "the logo is not where it is in 1.45"
    return TABLE + struct.unpack_from("<I", image, at + 0x20)[0]


def pictures(image):
    """[(where, bytes)]: the brightest one's shades of red say how much of each pixel the logo covers"""
    red = np.frombuffer(image, "<u2", SIZE[0] * SIZE[1], place(image, LOGO[-1][0])) >> 11
    assert 8 < red.max() < 31 and not red[:SIZE[0]].any(), "not the original logo"
    out = []
    for number, light in LOGO:
        v = red / red.max() * light
        colours = [np.floor(v * most + .5).astype(np.uint16) for most in (31, 63, 31)]
        out.append((place(image, number), (colours[0] << 11 | colours[1] << 5 | colours[2]).astype("<u2").tobytes()))
    return out


def layout(image):
    """[(where, what is there in 1.45, what comes there)]"""
    texts = place(image, *OTHER)
    shown, utility = UNCACHED + texts, UNCACHED + texts + len(SHOWN)
    return [(STEPS, struct.pack("<36H", *sum(OLD, ())), struct.pack("<36H", *sum(NEW, ()))),
            (0x160DBD8, struct.pack("<3H", 100, 116, 549), struct.pack("<3H", *AT, 549)),              # the logo before the first step
            (0x160DBAC, struct.pack("<4HhH", 139, 363, 619, 385, -1, 6), struct.pack("<4HhH", *TEXT, -1, CENTRED)),
            (0x15F5E80, struct.pack("<I", 0xA80FB1C4), struct.pack("<I", shown)),                      # "Ver " ...
            (0x1553CC8, struct.pack("<H", 0x4D0B), struct.pack("<H", 0x0009)),                         # ... and no number is added to it
            (0x1552414, struct.pack("<I", 0xA80FB1B4), struct.pack("<I", utility)),                    # "Ver %s"
            (texts, image[texts:texts + len(SHOWN + UTILITY)], SHOWN + UTILITY)]


def ours(image):
    out = bytearray(image)
    for at, was, now in layout(image):
        assert image[at:at + len(was)] == was and len(was) == len(now), f"not 1.45 at {BASE + at:08X}"
        out[at:at + len(now)] = now
    for at, now in pictures(image):
        out[at:at + len(now)] = now
    return bytes(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        new = ours(f.read())
    with open(sys.argv[2], "wb") as f:
        f.write(new)
