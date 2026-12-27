#!/usr/bin/env python3
"""Find live values: three frozen moments of the emulated deck, one screenshot each.

Writes work/run/m{0,1,2}.bin (RAM 0x09BEC000-0x18000000) and work/images/m{0,1,2}.png."""
import os
import time

import deck

LO, HI = 0x09BEC000, 0x18000000
deck.stop()
time.sleep(1)
deck.start("loaded")
time.sleep(3)
q = deck.Qmp()
for i in range(3):
    q("stop")
    q("memsave", val=LO, size=HI - LO, filename=os.path.join(deck.RUN, f"m{i}.bin"))
    q("screendump", filename=os.path.join(deck.RUN, f"m{i}.ppm"))
    q("cont")
    from PIL import Image
    Image.open(os.path.join(deck.RUN, f"m{i}.ppm")).crop((100, 320, 790, 460)).save(os.path.join(deck.IMAGES, f"m{i}.png"))
    time.sleep(2.5)
