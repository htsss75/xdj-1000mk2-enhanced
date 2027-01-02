#!/usr/bin/env python3
"""The start-up screen: the Pioneer DJ logo in white and in the middle, no other logo, and our name for the version.

  bootscreen.py MAIN_IMAGE OUT [PICTURE]    MAIN_IMAGE: the main processor's image of 1.45, unpacked. PICTURE: any picture of
                                            your own instead of the logo, up to 800 x 356. A larger one is made smaller

The firmware's own logo is dark red, above a second one, with "Ver 1.45" at the right. UTILITY also gets our name. What
the player tells the others over LINK stays 1.45.

No picture comes with this: the firmware has the logo three times, dark to bright, for it to fade in, and those are
given another colour. Where the pictures are was found by XDJ-1000MK2 Plus, which can put in others. A picture of one's own
does not fade in. It and our texts come after the end of the image: the second logo is also on the original's playing screen.
"""
import struct
import sys

import numpy as np

BASE, UNCACHED = 0x08000000, 0xA8000000     # where the image is in memory, and how the firmware itself points at its texts
TABLE, EACH = 0x120000, 44                  # the firmware's pictures: +4 width, height; +0x18 2 = 16-bit colours; +0x20 where, from the table on
LOGO = (0x225, .25), (0x226, .5), (0x227, 1)            # and how bright each one is to be
SIZE = 600, 100
END, AFTER = 0x1BEB67A, 0x1BEB680           # the image's, and where ours begins: the texts, then the picture of one's own
AT = 100, 190                               # the logo; what is drawn of it is in the middle of the screen
TEXT = 160, 320, 640, 342                   # and the box of the version under it
OWN, OWN_AT, OWN_TEXT = (800, 356), (0, 40), (160, 424, 640, 446)       # the same with a picture of one's own
CENTRED = 3

SHOWN, UTILITY = b"Ver 1.45 Enhanced\0", b"Ver %s E5" + bytes(12)           # %s is the number, 1.45. Room for what rescue.c adds
# the start-up goes through six steps: which element, its picture, x, y, how many ms
STEPS = 0x15F5E38
OLD = (2, 549, 100, 116, 100, 0), (2, 550, 100, 116, 100, 0), (2, 551, 100, 116, 500, 0), \
      (3, 552, 202, 230, 100, 0), (3, 553, 202, 230, 100, 0), (3, 554, 202, 230, 1400, 0)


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


def own(picture):
    """this one, in the middle of a black one of the size OWN"""
    from PIL import Image
    picture = picture.convert("RGBA")
    picture = Image.alpha_composite(Image.new("RGBA", picture.size, (0, 0, 0, 255)), picture).convert("RGB")
    picture.thumbnail(OWN, Image.LANCZOS)
    whole = Image.new("RGB", OWN)
    whole.paste(picture, ((OWN[0] - picture.width) // 2, (OWN[1] - picture.height) // 2))
    c = np.asarray(whole, np.uint16)
    c = (c[..., 0] >> 3) << 11 | (c[..., 1] >> 2) << 5 | c[..., 2] >> 3
    c[c == 0xF81F] = 0xF81E                                 # the display leaves that colour out
    return c.astype("<u2").tobytes()


def layout(image, mine=False):
    """[(where, what is there in 1.45, what comes there)]. mine: with a picture of one's own"""
    at, text = (OWN_AT, OWN_TEXT) if mine else (AT, TEXT)
    shown, utility = UNCACHED + AFTER, UNCACHED + AFTER + len(SHOWN)
    new = [(2, min(p, 551), *at, ms, 0) for _, p, _, _, ms, _ in OLD]                               # the other logo's steps show ours again
    out = [(STEPS, struct.pack("<36H", *sum(OLD, ())), struct.pack("<36H", *sum(new, ()))),
           (0x160DBD8, struct.pack("<3H", 100, 116, 549), struct.pack("<3H", *at, 549)),              # the logo before the first step
           (0x160DBAC, struct.pack("<4HhH", 139, 363, 619, 385, -1, 6), struct.pack("<4HhH", *text, -1, CENTRED)),
           (0x15F5E80, struct.pack("<I", 0xA80FB1C4), struct.pack("<I", shown)),                      # "Ver " ...
           (0x1553CC8, struct.pack("<H", 0x4D0B), struct.pack("<H", 0x0009)),                         # ... and no number is added to it
           (0x1552414, struct.pack("<I", 0xA80FB1B4), struct.pack("<I", utility))]                    # "Ver %s"
    for number, _ in LOGO if mine else ():
        a = TABLE + number * EACH
        out += [(a + 4, struct.pack("<2H", *SIZE), struct.pack("<2H", *OWN)),
                (a + 0x20, struct.pack("<I", place(image, number) - TABLE), struct.pack("<I", AFTER + len(texts()) - TABLE))]
    return out


def texts():
    b = SHOWN + UTILITY
    return b + bytes(-len(b) % 32)


def ours(image, picture=None):
    """picture: a PIL image, or None for the logo. The new image is longer than the original"""
    assert len(image) == END, "not the image of 1.45"
    out = bytearray(image)
    for at, was, now in layout(image, bool(picture)):
        assert image[at:at + len(was)] == was and len(was) == len(now), f"not 1.45 at {BASE + at:08X}"
        out[at:at + len(now)] = now
    for at, now in () if picture else pictures(image):
        out[at:at + len(now)] = now
    return bytes(out) + bytes(AFTER - END) + texts() + (own(picture) if picture else b"")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    mine = None
    if len(sys.argv) == 4:
        from PIL import Image
        mine = Image.open(sys.argv[3])
    with open(sys.argv[1], "rb") as f:
        new = ours(f.read(), mine)
    with open(sys.argv[2], "wb") as f:
        f.write(new)
