#!/usr/bin/env python3
"""Log what the firmware's 2D engine draws, and summarise it by target.

  frames.py [SECONDS]     restart the deck from its saved point with the 2DG log on
"""
import collections
import os
import re
import sys
import time

import deck

s = lambda v: v - 0x10000 if v & 0x8000 else v
deck.stop()
time.sleep(1)
deck.start("loaded", {"CDJ_2DG_LOG": "1"})
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 6)
deck.shot(os.path.join(deck.IMAGES, "frames.png"))
deck.stop()
time.sleep(0.5)
rows = collections.Counter()
order = []
lines = [ln for ln in open(os.path.join(deck.RUN, "start.log"), errors="replace") if ln.startswith("2dg")]
for ln in lines:
    m = re.match(r"2dg src=(\w+)/(\w+) dst=(\w+)/(\w+) clip=(\w+)-(\w+) cmd: (.*)", ln)
    if not m:
        continue
    src, sp, dst, dp, c0, c1, cmd = m.groups()
    w = [int(x, 16) for x in cmd.split()]
    if w[0] >> 24 == 0x82:
        x0, y0, x1, y1 = s(w[4] >> 16), s(w[4] & 0xFFFF), s(w[6] >> 16), s(w[6] & 0xFFFF)
        k = f"blit {src}/{int(sp, 16):4d} {w[2] >> 16:3d}x{w[2] & 0xFFFF:<3d} -> {dst}/{int(dp, 16):4d} ({x0},{y0})-({x1},{y1}) flags {w[0]:08x}"
    else:
        k = f"fill -> {dst}/{int(dp, 16):4d} colour {w[2]:04x} around {w[5]:08x} {w[3]:08x} {w[4]:08x}"
    if k not in rows:
        order.append(k)
    rows[k] += 1
print(len(lines), "commands,", len(order), "distinct")
for k in order[:140]:
    print(f"{rows[k]:5d} x {k}")
