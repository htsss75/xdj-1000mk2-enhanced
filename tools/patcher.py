#!/usr/bin/env python3
"""The page that makes our update file on anybody's computer, out of the official one they have.

  patcher.py BUILD OUT.html        BUILD: the folder with ui.bin, ui.blob, exfat.bin and keyshift.bin

One file that any browser opens, on macOS, Windows and Linux, without a network: patcher/page.html with patcher/patcher.js and the
patch in it. The patch holds the bytes that are not the same as in the official program, and those behind its end. The start-up logo
is Pioneer's in another colour, so it is not in there: the page gives it that colour itself.
"""
import base64
import hashlib
import json
import os
import struct
import sys

import bootscreen
import fw
import image
import numpy as np
import update

PAGE = os.path.join(fw.ROOT, "patcher")
END = 0x1BEB624                 # of the program as the boot loader unpacks it. fw.D was unpacked by the emulator, which adds 86 bytes of nothing


def pieces(old, new, gap):
    """[(where, bytes)]: what is other in new. gap: so many bytes alike go along rather than begin another piece"""
    at = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8))
    cuts = np.flatnonzero(np.diff(at) > gap + 1)
    return [(int(a), new[a:b + 1]) for a, b in zip(at[np.r_[0, cuts + 1]], at[np.r_[cuts, len(at) - 1]])]


def patch(official, program):
    """for this update file and this program of ours (image.image without a picture of one's own)"""
    old = bytearray(fw.D[:END])
    for at, now in bootscreen.pictures(fw.D):
        old[at:at + len(now)] = now
    new = pieces(bytes(old), program[:END], 0) + [(END + at, b) for at, b in pieces(bytes(len(program) - END), program[END:], 32)]
    head = {"shown": f"{update.OFFICIAL.decode()} {bootscreen.UTILITY.split()[-1].strip(bytes(1)).decode()}", "number": update.OURS.decode(),
            "official": hashlib.sha256(official).hexdigest(), "result": hashlib.sha256(update.ours(official, image.packed(program))).hexdigest(),
            "size": len(program), "bytes": sum(len(b) for _, b in new),
            "logo": {"dots": bootscreen.SIZE[0] * bootscreen.SIZE[1], "from": bootscreen.place(fw.D, bootscreen.LOGO[-1][0]),
                     "to": [[bootscreen.place(fw.D, n), light] for n, light in bootscreen.LOGO]},
            "pieces": [[at, len(b)] for at, b in new]}
    head = json.dumps(head, separators=(",", ":")).encode()
    return struct.pack("<I", len(head)) + head + image.packed(b"".join(b for _, b in new))[4:-2]


def page(patch):
    with open(os.path.join(PAGE, "page.html")) as f, open(os.path.join(PAGE, "patcher.js")) as g:
        return f.read().replace("/* patcher.js */", g.read()).replace("PATCH", base64.b64encode(patch).decode())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[2], "w") as f:
        f.write(page(patch(image.official(), image.image(sys.argv[1]))))
