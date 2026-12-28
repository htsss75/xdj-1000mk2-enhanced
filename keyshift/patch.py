#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The words of the sound processor's program that lead to the key shift.

  patch.py MAIN_IMAGE KEYSHIFT_BIN OUT     the program is in the main processor's image: put it all in

The places were found by the authors of cdj-nxs2-qemu on the XDJ-700 (mods/key_shift/xdj700/patch.py); these are theirs in
the XDJ-1000MK2's program, firmware 1.45.
"""
import struct
import sys

LOAD, LENGTH = 0xC0000000, 0x7A900                      # where it runs
IN_IMAGE = 0xE1F0                                       # where it is in the image
CODE, END = 0xC0059080, 0xC005A000                      # ours, in a hole that was left erased
MT, MT_LOAD, GIVE, SPEED, TAKE = (CODE + 8 * i for i in range(5))      # as at the top of hooks.S

B, CALLP = 0x00000010, 0x10000012                       # .S1; .S2 with the way back in b3
PLACES = (                                              # address, word there, what it becomes, where that leads
    (0xC0003470, 0x000E0591, B | 1, MT),                # b setter, together with the next
    (0xC0004230, 0x000BE810, B, MT_LOAD),               # b setter
    (0xC001CD58, 0x1FFFED12, CALLP, GIVE),              # callp append
    (0xC001CD5C, 0x0300BB6E, CALLP, SPEED),             # ldw *+b14(748),b6
    (0xC001CE54, 0x0400FB6E, CALLP, TAKE),              # ldw *+b14(1004),b8
)


def branch(at, base, to):
    """it counts in words from the start of the 32 bytes it is in"""
    d = (to - (at & ~31)) >> 2
    assert -(1 << 20) <= d < 1 << 20
    return base | (d & 0x1FFFFF) << 7


def writes(program, code):
    """[(address, bytes)] in the order they are to be made. program: the original one; code: keyshift.bin"""
    assert len(program) == LENGTH and len(code) <= END - CODE
    assert not program[CODE - LOAD:END - LOAD].strip(b"\xff"), "the hole is not empty"
    out = [(CODE, code)]
    for at, was, base, to in PLACES:
        assert struct.unpack_from("<I", program, at - LOAD)[0] == was, f"{at:#x}"
        out.append((at, struct.pack("<I", branch(at, base, to))))
    return out


def program_of(image):
    return image[IN_IMAGE:IN_IMAGE + LENGTH]


def patched(program, code):
    out = bytearray(program)
    for at, b in writes(program, code):
        out[at - LOAD:at - LOAD + len(b)] = b
    return bytes(out)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    image, code = (open(p, "rb").read() for p in sys.argv[1:3])
    new = patched(program_of(image), code)
    open(sys.argv[3], "wb").write(image[:IN_IMAGE] + new + image[IN_IMAGE + LENGTH:])
