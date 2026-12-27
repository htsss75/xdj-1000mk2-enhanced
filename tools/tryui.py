#!/usr/bin/env python3
"""Put our playing screen into the emulated deck and take a picture.

  tryui.py [OUT.png] [--keep]     restore the saved point, load, hook, picture

Emulator only: code, screen and the two changed pointers live in its RAM.
"""
import os
import struct
import subprocess
import sys
import time

import deck

CODE, BLOB = 0x0A000000, 0x0A020000
FLUSH_PTR, FLUSH = 0x093CC010, 0x096103CC       # pointer word, the firmware's own function
TEXT_PTR, TEXT = 0x09363EE8, 0x0935F364


def install():
    code = open(os.path.join(deck.RUN, "ui.bin"), "rb").read()
    blob = open(os.path.join(deck.RUN, "ui.blob"), "rb").read()
    assert len(code) <= BLOB - CODE
    magic, entry, text, on, count = struct.unpack_from("<5I", code)
    assert magic == 0x31304B44
    g = deck.Gdb()
    try:
        old = struct.unpack("<I", g.read(FLUSH_PTR, 4)) + struct.unpack("<I", g.read(TEXT_PTR, 4))
        assert old == (FLUSH, TEXT), [hex(v) for v in old]
        assert not any(g.read(CODE, 256)), "memory in use"
        g.write(CODE, code)
        g.write(BLOB, blob)
        g.write(TEXT_PTR, struct.pack("<I", text))
        g.write(FLUSH_PTR, struct.pack("<I", entry))
    finally:
        g.close()
    return count


if __name__ == "__main__":
    a = [v for v in sys.argv[1:] if not v.startswith("--")]
    out = a[0] if a else os.path.join(deck.RUN, "ui.png")
    deck.stop()
    time.sleep(1)
    deck.start("loaded")
    time.sleep(2)
    count = install()
    time.sleep(3)
    deck.shot(out)
    names = ("frames", "full paints", "commands off", "pictures moved", "texts off", "values drawn")
    print(", ".join(f"{n} {v}" for n, v in zip(names, deck.peek(count, 6))))
    print("status:", deck.Qmp().hmp("info status").strip())
