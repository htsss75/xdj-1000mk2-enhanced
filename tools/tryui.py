#!/usr/bin/env python3
"""Put our playing screen into the emulated deck and take a picture.

  tryui.py [OUT.png] [--keep]     restore the saved point, load, hook, picture

Emulator only: code, screen and the changed pointers live in its RAM.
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
LOAD_PTR, LOAD_PTR2, LOAD = 0x0944C428, 0x0944BBA8, 0x094537EC      # track load, neighbour read ahead

WAVE_PTR, WAVE = 0x09535FEC, 0x095345DA
TOUCH_PTR, TOUCH = 0x0949D2E4, 0x0950D29C
PANEL_PTR, PANEL = 0x0949CD88, 0x09248BE4


def install(out=deck.RUN):
    """put ui.bin and ui.blob from the folder `out` into the running deck; the address of its counters"""
    code = open(os.path.join(out, "ui.bin"), "rb").read()
    blob = open(os.path.join(out, "ui.blob"), "rb").read()
    assert len(code) <= BLOB - CODE
    magic, entry, text, on, count, load, wave, touch, panel = struct.unpack_from("<9I", code)
    assert magic == 0x31304B44
    g = deck.Gdb()
    try:
        for ptr, stock in ((FLUSH_PTR, FLUSH), (TEXT_PTR, TEXT), (LOAD_PTR, LOAD), (LOAD_PTR2, LOAD),
                           (WAVE_PTR, WAVE), (TOUCH_PTR, TOUCH), (PANEL_PTR, PANEL)):
            old, = struct.unpack("<I", g.read(ptr, 4))
            assert old == stock, f"{ptr:#x} holds {old:#x}"
        assert not any(g.read(CODE, 256)), "memory in use"
        g.write(CODE, code)
        g.write(BLOB, blob)
        g.write(LOAD_PTR, struct.pack("<I", load))
        g.write(LOAD_PTR2, struct.pack("<I", load))
        g.write(WAVE_PTR, struct.pack("<I", wave))
        g.write(TOUCH_PTR, struct.pack("<I", touch))
        g.write(PANEL_PTR, struct.pack("<I", panel))
        g.write(TEXT_PTR, struct.pack("<I", text))
        g.write(FLUSH_PTR, struct.pack("<I", entry))
    finally:
        g.close()
    return count


def original(x, y, ms=250):
    """touch the original playing screen: ours steps aside meanwhile"""
    on = deck.peek(CODE + 12)[0]
    deck.write(on, struct.pack("<I", 0))
    time.sleep(.2)
    try:
        deck.touch(x, y, ms)
        time.sleep(.2)
    finally:
        deck.write(on, struct.pack("<I", 1))


if __name__ == "__main__":
    a = [v for v in sys.argv[1:] if not v.startswith("--")]
    out = a[0] if a else os.path.join(deck.IMAGES, "ui.png")
    deck.stop()
    time.sleep(1)
    deck.start("loaded")
    time.sleep(2)
    count = install()
    time.sleep(3)
    deck.shot(out)
    names = ("frames", "full paints", "stock lists not sent", "pictures moved", "texts off", "values drawn", "tracks loaded",
             "columns", "whole waveforms", "stock waveforms saved")
    print(", ".join(f"{n} {v}" for n, v in zip(names, deck.peek(count, 10))))
    print("status:", deck.Qmp().hmp("info status").strip())
