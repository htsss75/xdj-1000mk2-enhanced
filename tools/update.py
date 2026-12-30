#!/usr/bin/env python3
"""The update file: Pioneer's XDJ1KMK2.UPD taken apart, and one with another main program in it.

  update.py OFFICIAL PACKED OUT        PACKED: the main program as the boot loader wants it (image.packed)

Two lengths as text, a line each, then that many bytes: MAIN (the main processor's flash memory) and PANL (the panel's). Each is
32 bytes of name and version, S-records in capitals with 32 bytes a line, and a sum of everything before it: CRC-16/XMODEM, low
byte first. The updater wants a number above its own, digit by digit out of the name: ours is 1.46 there, and only there.

Of MAIN only the program at PACKED is replaced. The boot loader and the program for emergencies stay as they are, line by line;
an update does not write them anyway. PANL is not touched. Nothing here needs more than Python itself.
"""
import binascii
import re
import sys

NAME, OFFICIAL, OURS = b"XDJ-1000MK2 MAINVer", b"1.45", b"1.46"
PACKED, PACKED_END = 0x40000, 0xF00000      # where the packed program is, where what an update erases ends
MOST = 0x1E00000 - 4                        # what the updaters have room for, the one in 1.45 and the one for emergencies: a part in one piece


def parts(whole):
    """[MAIN, PANL], without their sums"""
    m = re.match(rb"(\d+)\r\n(\d+)\r\n", whole)
    assert m, "not an update file"
    a, b = m.end(), m.end() + int(m[1])
    out = [whole[a:b], whole[b:]]
    assert [len(p) for p in out] == [int(m[1]), int(m[2])], "the file is not complete"
    for p in out:
        assert binascii.crc_hqx(p[:-2], 0) == int.from_bytes(p[-2:], "little"), "the file is damaged"
    return [p[:-2] for p in out]


def file(parts):
    whole = [p + binascii.crc_hqx(p, 0).to_bytes(2, "little") for p in parts]
    return b"".join(b"%d\r\n" % len(p) for p in whole) + b"".join(whole)


def record(at, data):
    b = bytes([len(data) + 4]) + at.to_bytes(3, "big") + data
    return b"S2" + (b + bytes([~sum(b) & 255])).hex().upper().encode() + b"\r\n"


def pieces(main):
    """[(where in the flash memory, bytes)] of the part MAIN, line by line"""
    out = []
    for line in main[32:].split(b"\r\n"):
        if line[:2] == b"S2":
            b = bytes.fromhex(line[2:].decode())
            assert sum(b) & 255 == 255 and b[0] == len(b) - 1
            out.append((int.from_bytes(b[1:4], "big"), b[4:-1]))
    return out


def ours(official, packed, name=OURS):
    """the official update with this program in place of the main one"""
    main, panel = parts(official)
    assert main[:len(NAME) + 4] == NAME + OFFICIAL, "not the update to 1.45"
    lines = main[32:].split(b"\r\n")
    first = lines.index(next(v for v in lines if v[:10] == b"S224040000"))
    assert lines[-1] == b"" and lines[-2][:2] == b"S7" and all(v[:2] == b"S2" for v in lines[first:-2])
    assert len(packed) <= PACKED_END - PACKED, "too long for the player's flash memory"
    packed += b"\xff" * (-len(packed) % 32)
    new = b"".join(record(PACKED + i, packed[i:i + 32]) for i in range(0, len(packed), 32))
    main = NAME + name + main[len(NAME) + 4:32] + b"\r\n".join(lines[:first]) + b"\r\n" + new + lines[-2] + b"\r\n"
    assert len(main) + 2 <= MOST, "too long for the updater"
    return file([main, panel])


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    b = [open(v, "rb").read() for v in sys.argv[1:3]]
    with open(sys.argv[3], "wb") as f:
        f.write(ours(*b))
