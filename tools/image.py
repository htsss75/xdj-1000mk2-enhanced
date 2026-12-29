#!/usr/bin/env python3
"""The main processor's program with everything of ours in it, so that it is there from power-on.

  image.py BUILD OUT [PICTURE]         BUILD: the folder with ui.bin, ui.blob, exfat.bin and keyshift.bin. OUT: the program, unpacked.
                                       PICTURE: one of your own for the start-up, see bootscreen.py
  image.py --flash BUILD OUT [PICTURE] OUT: what the player's flash memory would hold, 16 MB, for the emulator (rig.py, DECK_FLASH)

The original ends at 09BEB67A and its variables start at 0B000000. Nothing in it names an address in between; ours is there.
What is between its end and ours is zeros, and so is what our code expects to be zero: a player's memory is not at power-on.

The boot loader adds up the packed program, compares 16 bits, unpacks it to 08000000 and starts it. It has no other check, and
an update has room for PACKED_END - PACKED bytes. This makes no update file and does not touch a player.
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

import bootscreen
import fw
import tryui

sys.path.append(os.path.join(fw.ROOT, "keyshift"))
import patch  # noqa: E402

VARIABLES = 0x0B000000                      # the firmware's: it clears them itself
FLASH, PACKED, PACKED_END = 16 << 20, 0x40000, 0xF00000         # its size, where the packed program is, where what an update erases ends
UPDATE = os.path.join(fw.ROOT, "official-firmwares", "XDJ1KMK2.UPD")


def image(build, picture=None):
    """the program of 1.45 with what was built in the folder `build`"""
    parts = tryui.parts(build)
    out = bytearray(bootscreen.ours(fw.D, picture))
    program = patch.patched(patch.program_of(fw.D), tryui.read(build, "keyshift.bin"))
    out[patch.IN_IMAGE:patch.IN_IMAGE + len(program)] = program
    for at, was, now in tryui.changes(parts):
        i = at - fw.BASE
        assert out[i:i + len(was)] == was and len(was) == len(now), f"not 1.45 at {at:08X}"
        out[i:i + len(now)] = now
    end = max(at + len(b) for at, _, b in parts)
    assert fw.BASE + len(out) <= min(at for at, _, _ in parts) and max(e for _, e, _ in parts) <= VARIABLES
    out += bytes(end - fw.BASE - len(out))
    for at, _, b in parts:
        out[at - fw.BASE:at - fw.BASE + len(b)] = b
    return bytes(out)


def packed(program):
    """as the boot loader wants it: how long, the packed program, the sum of all that"""
    with tempfile.TemporaryDirectory() as d:
        tool, plain, small = (os.path.join(d, n) for n in ("lzss", "plain", "small"))
        subprocess.run(["cc", "-O2", "-o", tool, os.path.join(fw.ROOT, "tools", "lzss.c")], check=True)
        with open(plain, "wb") as f:
            f.write(program)
        subprocess.run([tool, plain, small], check=True)
        with open(small, "rb") as f:
            b = f.read()
    b = struct.pack("<I", len(b)) + b
    b += struct.pack("<H", sum(b) & 0xFFFF)
    assert len(b) <= PACKED_END - PACKED, "too long for the player's flash memory"
    return b


def flash(update=UPDATE):
    """what an update puts into the flash memory: the boot loader, the program for emergencies, the packed main program"""
    with open(update, "rb") as f:
        whole = f.read()
    sizes = re.match(rb"(\d+)\r\n(\d+)\r\n", whole)
    first = whole[sizes.end():sizes.end() + int(sizes[1])]
    assert first.startswith(b"XDJ-1000MK2 MAINVer1.45"), "not the update to 1.45"
    out = bytearray(b"\xff" * FLASH)
    for line in first[32:].split(b"\r\n"):
        if line[:2] in (b"S1", b"S2", b"S3"):
            b, n = bytes.fromhex(line[2:].decode()), line[1] - ord("0") + 1
            assert sum(b) & 255 == 255 and b[0] == len(b) - 1
            at = int.from_bytes(b[1:1 + n], "big")
            out[at:at + len(b) - n - 2] = b[1 + n:-1]
    return bytes(out)


def ours_in(flash, program):
    b = packed(program)
    return flash[:PACKED] + b + b"\xff" * (PACKED_END - PACKED - len(b)) + flash[PACKED_END:]


if __name__ == "__main__":
    a = [v for v in sys.argv[1:] if v != "--flash"]
    if len(a) not in (2, 3):
        sys.exit(__doc__)
    mine = None
    if len(a) == 3:
        from PIL import Image
        mine = Image.open(a[2])
    new = image(a[0], mine)
    if "--flash" in sys.argv:
        new = ours_in(flash(), new)
    with open(a[1], "wb") as f:
        f.write(new)
