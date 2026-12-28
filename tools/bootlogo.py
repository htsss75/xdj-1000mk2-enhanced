#!/usr/bin/env python3
"""The logo at power-on in white. The firmware's own is dark red.

  bootlogo.py MAIN_IMAGE OUT      MAIN_IMAGE: the main processor's image, unpacked

No picture comes with this: the firmware has the logo three times, dark to bright, for it to fade in, and those are
given another colour. Where the pictures are was found by XDJ-1000MK2 Plus, which can put in others.
"""
import struct
import sys

import numpy as np

TABLE, EACH = 0x120000, 44                  # the firmware's pictures: +4 width, height; +0x18 2 = 16-bit colours; +0x20 where, from the table on
LOGO = (0x225, .25), (0x226, .5), (0x227, 1)            # and how bright each one is to be
SIZE = 600, 100


def place(image, number):
    at = TABLE + number * EACH
    assert struct.unpack_from("<2H", image, at + 4) == SIZE and image[at + 0x18] == 2, "the logo is not where it is in 1.45"
    return TABLE + struct.unpack_from("<I", image, at + 0x20)[0]


def pictures(image):
    """[(where, colours)]: the brightest one's shades of red say how much of each pixel the logo covers"""
    red = np.frombuffer(image, "<u2", SIZE[0] * SIZE[1], place(image, LOGO[-1][0])) >> 11
    assert 8 < red.max() < 31 and not red[:SIZE[0]].any(), "not the original logo"
    out = []
    for number, light in LOGO:
        v = red / red.max() * light
        colours = [np.floor(v * most + .5).astype(np.uint16) for most in (31, 63, 31)]
        out.append((place(image, number), (colours[0] << 11 | colours[1] << 5 | colours[2]).astype("<u2")))
    return out


def white(image):
    out = bytearray(image)
    for at, colours in pictures(image):
        out[at:at + 2 * len(colours)] = colours.tobytes()
    return bytes(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        new = white(f.read())
    with open(sys.argv[2], "wb") as f:
        f.write(new)
