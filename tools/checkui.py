#!/usr/bin/env python3
"""Use the emulated deck with our screen in it and picture every step.

  checkui.py OUT.png [buttons|screens]     one half of the steps, or all of them
"""
import os
import sys
import time

from PIL import Image, ImageDraw

import deck
import tryui

STEPS = (("start", None, 0), ("MASTER TEMPO", lambda: deck.key("0x14:0x04"), 1), ("SLIP (old spot)", lambda: deck.touch(51, 427), 1),
         ("SYNC (old spot)", lambda: deck.touch(675, 353), 1), ("QUANTIZE", lambda: deck.key("0x13:0x01"), 1),
         ("RANGE", lambda: deck.key("0x14:0x02"), 1), ("RANGE", lambda: deck.key("0x14:0x02"), 1),
         ("TRACK +", lambda: deck.key("0x12:0x02"), 3), ("TRACK + x2", lambda: (deck.key("0x12:0x02"), time.sleep(3), deck.key("0x12:0x02")), 3),
         ("INFO", lambda: deck.touch(433, 37), 2), ("INFO again", lambda: deck.touch(433, 37), 1.2),
         ("PERFORM", lambda: deck.touch(712, 37), 2), ("PERFORM again", lambda: deck.touch(712, 37), 1.2),
         ("BROWSE", lambda: deck.touch(165, 37), 2), ("BACK to player", lambda: deck.touch(165, 37), 1.2))

STEPS = {"buttons": STEPS[:9], "screens": STEPS[:1] + STEPS[9:]}.get("".join(sys.argv[2:]), STEPS)

deck.stop()
time.sleep(1)
deck.start("loaded")
time.sleep(1.5)
count = tryui.install()
time.sleep(1.5)
sheet = Image.new("RGB", (1600, 5 * 340), (60, 0, 60))
for i, (name, act, wait) in enumerate(STEPS):
    if act:
        act()
    time.sleep(wait)
    im = deck.shot(os.path.join(deck.IMAGES, f"c{i:02d}.png")).convert("RGB").resize((528, 317))
    ImageDraw.Draw(im).text((200, 40), f"{i} {name}  screen {deck.peek(0x13BCB740)[0]}", fill=(255, 255, 0))
    sheet.paste(im, (533 * (i % 3), 340 * (i // 3)))
sheet.save(sys.argv[1])
print(deck.peek(count, 6), deck.Qmp().hmp("info status").strip())
