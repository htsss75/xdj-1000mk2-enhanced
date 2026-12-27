#!/usr/bin/env python3
"""Find on/off flags: press each control four times on the stock screen and keep
the bytes that follow it and nothing else.   states.py"""
import os
import time

import numpy as np
from PIL import Image

import deck

WIN = ((0x09BEC000, 0x0B600000), (0x0B720000, 0x10000000), (0x13B80000, 0x13C40000))
CTL = {"mt": lambda: deck.key("0x14:0x04"), "slip": lambda: deck.touch(51, 427),
       "sync": lambda: deck.touch(675, 353), "master": lambda: deck.touch(748, 353)}


def grab():
    q, out = deck.Qmp(), []
    p = os.path.join(deck.RUN, "probe.bin")
    q("stop")
    for a, b in WIN:
        q("memsave", val=a, size=b - a, filename=p)
        out.append(np.fromfile(p, "u1"))
    q("cont")
    return np.concatenate(out)


def addr(i):
    for a, b in WIN:
        if i < b - a:
            return a + i
        i -= b - a


deck.stop()
time.sleep(1)
deck.start("loaded")
time.sleep(1.5)
base = grab()
runs, pics = {}, []
for name, press in CTL.items():
    caps = [base]
    for k in range(4):
        press()
        time.sleep(1.1)
        caps.append(grab())
        im = deck.shot(os.path.join(deck.IMAGES, "state.png")).convert("RGB")
        pics.append(im.crop((0, 315, 800, 462)).resize((400, 74)))
    on = (caps[1] == caps[3]) & (caps[0] == caps[2]) & (caps[2] == caps[4]) & (caps[0] != caps[1])
    runs[name] = (on, caps[0].copy(), caps[1])
    base = caps[4]
sheet = Image.new("RGB", (1600, 74 * len(CTL)))
for i, im in enumerate(pics):
    sheet.paste(im, (400 * (i % 4), 74 * (i // 4)))
sheet.save(os.path.join(deck.IMAGES, "states.png"))
for name, (on, off, lit) in runs.items():
    for other, (o2, *_ ) in runs.items():
        if other != name:
            on = on & ~o2
    i = np.nonzero(on)[0]
    small = [k for k in i if off[k] < 16 and lit[k] < 16]
    print(name, len(i), "follow it;", " ".join(f"{addr(int(k)):08X}:{off[k]}>{lit[k]}" for k in small[:40]))
