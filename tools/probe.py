"""Helpers for finding values: freeze the deck, keep its RAM, compare states."""
import os
import time

import numpy as np
from PIL import Image

import deck

LO, HI = 0x09BEC000, 0x18000000


def grab(name, picture=True):
    q = deck.Qmp()
    p = os.path.join(deck.RUN, "probe.bin")
    q("stop")
    q("memsave", val=LO, size=HI - LO, filename=p)
    if picture:
        q("screendump", filename=os.path.join(deck.RUN, "probe.ppm"))
    q("cont")
    if picture:
        Image.open(os.path.join(deck.RUN, "probe.ppm")).save(os.path.join(deck.IMAGES, f"p_{name}.png"))
    return np.fromfile(p, "<u4")


def addr(i, size=4):
    return LO + size * int(i)


def sheet(names, out, scale=2):
    ims = [Image.open(os.path.join(deck.IMAGES, f"p_{n}.png")) for n in names]
    w, h = ims[0].width // scale, ims[0].height // scale
    cols = 2
    im = Image.new("RGB", (w * cols, h * ((len(ims) + 1) // cols)))
    for i, x in enumerate(ims):
        im.paste(x.resize((w, h)), (w * (i % cols), h * (i // cols)))
    im.save(os.path.join(deck.RUN, out))
