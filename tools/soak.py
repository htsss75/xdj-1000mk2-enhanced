#!/usr/bin/env python3
"""A long, restless set: does the player still run, and does it still have its memory?

  soak.py stock|ours MINUTES [SEED] [exfat] [scattered]      our code is built from the sources as they are now

Some four times a second a key, the rotary selector, a finger anywhere on the screen, another track, now and
then the stick pulled out and put back. The same for the original firmware with "stock" and the same SEED, but
for what is under the finger. Every five minutes some tracks of one size are loaded and the free memory noted: it
has to stay where it was. exfat: with such a stick, scattered: its files in many pieces (ours only).

At the end, how much of its stack each task has used (stacks.py). The firmware catches errors of the processor (a bad address, an unknown instruction) in one place, and writes down
what it was before the task that made it is lost. That record is looked at all the time. Ends with 1 if there is
one, if the player stops answering, if memory went away, or if a task has gone past the end of its stack.
"""
import json
import os
import random
import socket
import struct
import subprocess
import sys
import tempfile
import time

import deck
import demostick
import exfatstick
import stacks
import tryui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERROR = 0x0D737D44                      # {what, where + 8, r15, sr, pr}: all 0 as long as nothing happened
HEAP_FREE = 0x0C3697D0
MODEW, POPUP, TRACK, TITLE, KEYBOARD = 0x13BCB740, 0x0DA77D90, 0x0DA7B920, 0x0DA77E0E, 0x0DA77DB0
PLAY, CUE, EXIT, OUT, IN, PUSH, NEXT, PREVIOUS = "0x10:0x01", "0x10:0x02", "0x10:0x04", "0x10:0x08", "0x10:0x10", "0x11:0x01", "0x12:0x02", "0x12:0x01"
QUANTIZE, TIME, BACK, TAG, SHORTCUT, FILTER = "0x13:0x01", "0x13:0x02", "0x13:0x04", "0x13:0x08", "0x13:0x10", "0x13:0x20"
FUNNEL = 757, 74
LINE, ALL = 0x0DA77E0C, "\u3010TRACK\u3011"            # the texts of the list: this + 0x220 * line
QUIET = 600                             # so many actions without a new track: something has got stuck


class Set:
    def __init__(self, ours, seed, out=print, exfat=False, scattered=False):
        self.ours, self.r, self.out, self.exfat, self.scattered = ours, random.Random(seed), out, exfat, scattered
        self.counts, self.titles, self.actions, self.start = None, 0, 0, time.time()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.last, self.changed = "", 0

    def u32(self, a):
        return deck.peek(a)[0]

    def key(self, spec, ms=120):
        deck.key(f"{spec}:{ms}")

    def turn(self, n):
        self.sock.sendto(b"0x0e:%d:0:rot" % (n & 255), ("127.0.0.1", deck.KEYPORT))

    def title(self):
        return deck.dump(TITLE, 60).decode("utf-16-le", "replace").split("\0")[0]

    def error(self):
        e = struct.unpack("<5I", deck.dump(ERROR, 20))
        return e if any(e) else None

    def wait(self, done, seconds):
        t = time.time()
        while time.time() - t < seconds:
            if done():
                return True
            time.sleep(.1)
        return False

    # ---- what a hand does
    def finger(self):
        r = self.r
        x, y, ms = r.randrange(800), r.randrange(480), r.choice((40, 90, 90, 150, 300, 900))
        if r.random() < .25:            # it moves
            q = deck.Qmp()
            try:
                for i in range(8):
                    x, y = max(0, min(799, x + r.randrange(-60, 61))), max(0, min(479, y + r.randrange(-60, 61)))
                    ev = [{"type": "abs", "data": {"axis": a, "value": round(v * 32767 / m)}} for a, v, m in (("x", x, 799), ("y", y, 479))]
                    q("input-send-event", events=ev + ([{"type": "btn", "data": {"down": True, "button": "left"}}] if not i else []))
                    time.sleep(.04)
            finally:
                q("input-send-event", events=[{"type": "btn", "data": {"down": False, "button": "left"}}])
                q.close()
        else:
            deck.touch(x, y, ms)

    def other_track(self):
        """from a list, by hand"""
        if self.u32(MODEW) != 2:
            self.key(BACK)
            self.wait(lambda: self.u32(MODEW) == 2, 3)
        for _ in range(self.r.randrange(1, 5)):
            self.turn(self.r.randrange(-3, 4))
            time.sleep(.15)
        self.key(PUSH)
        time.sleep(.8)
        if self.u32(MODEW) == 2:
            self.key(PUSH)

    def stick(self):
        deck.unplug()
        time.sleep(self.r.choice((.5, 2, 5)))
        deck.plug(self.image)
        time.sleep(3)

    def act(self):
        r = self.r
        what = r.choices(("track", "list", "play", "cue", "loop", "turn", "push", "key", "finger", "screen", "slider", "stick"),
                         (12, 5, 8, 5, 8, 14, 4, 6, 30, 7, 4, .25))[0]
        if what == "track":
            self.key(r.choice((NEXT, NEXT, PREVIOUS)))
        elif what == "list":
            self.other_track()
        elif what == "play":
            self.key(PLAY)
        elif what == "cue":
            self.key(CUE, r.choice((60, 120, 900)))
        elif what == "loop":
            self.key(*r.choice(((IN, 100), (OUT, 100), (EXIT, 100), (IN, 1300))))
        elif what == "turn":
            for _ in range(r.randrange(1, 8)):
                self.turn(r.choice((-2, -1, -1, 1, 1, 2, 5)))
                time.sleep(.03)
        elif what == "push":
            self.key(PUSH)
        elif what == "key":
            self.key(r.choice((QUANTIZE, TIME, BACK, TAG, SHORTCUT, "0x14:0x01", "0x14:0x02", "0x14:0x04")), r.choice((80, 80, 1000)))
        elif what == "finger":
            self.finger()
        elif what == "screen":          # its buttons, MEMORY twice, and the pads of PERFORM; and the button of TRACK FILTER, which is only on ours
            spot = r.choice(((165, 37), (299, 37), (433, 37), (567, 37), (712, 37), (51, 262), (748, 190), (748, 190), (174, 184), (302, 184), FUNNEL, FUNNEL))
            deck.touch(*spot, r.choice((120, 1000))) if spot == FUNNEL else tryui.original(*spot, 120) if self.ours else deck.touch(*spot, 120)
        elif what == "slider":
            at = min(0x8000 + round(r.uniform(-1, 1) * 0x8000), 0xFFFF)
            for byte, v in ((6, 0x80), (7, 0), (4, at >> 8), (5, at & 255)):
                self.sock.sendto(b"0x%x:%d:0:lvl" % (byte, v), ("127.0.0.1", deck.KEYPORT))
        else:
            self.stick()
        time.sleep(r.choice((.02, .1, .1, .3, .8)))
        self.actions += 1
        t = self.title()
        if t != self.last:
            self.last, self.changed, self.titles = t, self.actions, self.titles + 1

    # ---- how the player is
    def settled(self):
        """free memory with the playing screen up, a certain track loaded and nothing left to read"""
        for _ in range(40):
            m = self.u32(MODEW)
            if m == 2 and self.u32(KEYBOARD) != 1:
                break
            if deck.peek(POPUP)[0] & 8:
                tryui.original(567, 37) if self.ours else deck.touch(567, 37)
            elif m == 1:
                self.key(BACK)
            else:
                spot = {3: (299, 37), 4: (433, 37), 7: (712, 37)}.get(m, (165, 37))
                tryui.original(*spot) if self.ours else deck.touch(*spot)
            time.sleep(1)
        else:
            return None
        for _ in range(40):                                     # the list of all tracks: from one of two tracks there is no way to the others
            if self.u32(MODEW) == 1 or self.title() == ALL:
                break
            if self.title() != "USB":
                self.key(BACK)
                time.sleep(1.5)
                continue
            at = next((r for r in range(1, 8) if self.u32(LINE + 0x220 * r - 0x1C) & 8), 0)
            if deck.dump(LINE + 0x220 * at + 2, 14).decode("utf-16-le", "replace") == ALL:
                self.key(PUSH)
                time.sleep(2)
            else:
                self.turn(1 if at < 3 else -1)
                time.sleep(.6)
        alike, n = {t for t, *_ in demostick.MADE_UP}, 0       # they all have the same file: five in a row, and what is kept is of one size
        for _ in range(60):
            if self.u32(MODEW) == 1:
                n = n + 1 if self.wait(lambda: self.u32(TRACK), 6) and self.title() in alike else 0        # a busy computer needs some seconds for one
                if n > 4:
                    break
                self.key(NEXT)
                time.sleep(1.5)
            else:
                self.turn(self.r.choice((-1, 1)))
                time.sleep(.3)
                self.key(PUSH)
                time.sleep(1.5)
        else:
            return None
        seen = []
        self.wait(lambda: seen.append(self.u32(HEAP_FREE)) or len(seen) > 15 and len(set(seen[-15:])) == 1, 20)
        return seen[-1]

    def run(self, minutes):
        with tempfile.TemporaryDirectory() as t:
            self.image = os.path.join(t, "demo.img")
            demostick.make(self.image)
            if self.exfat:
                fat, self.image = self.image, os.path.join(t, "exfat.img")
                exfatstick.make(self.image, scattered=self.scattered, size="100m", stick=fat)
            deck.stop()
            time.sleep(1)
            deck.start("loaded")
            try:
                time.sleep(2)
                if self.ours:
                    self.counts = tryui.install(deck.RUN)
                deck.unplug()
                time.sleep(3)
                deck.plug(self.image)
                time.sleep(8)
                return self.go(minutes)
            finally:
                deck.stop()

    def go(self, minutes):
        memory, check, end = [], time.time(), time.time() + 60 * minutes
        while True:
            error = self.error()
            if error or self.actions - self.changed > QUIET:
                self.out(json.dumps(dict(failed="processor error" if error else "no new track any more", error=[hex(e) for e in error or ()], actions=self.actions,
                                         mode=self.u32(MODEW), registers=deck.Qmp().hmp("info registers")[:600])))
                deck.shot(os.path.join(deck.RUN, "failed.png"))
                return 1
            if time.time() > check:
                memory.append(self.settled())
                frames = deck.peek(self.counts)[0] if self.ours else None
                self.out(json.dumps(dict(minutes=round((time.time() - self.start) / 60, 1), actions=self.actions, titles=self.titles, free=memory[-1], pictures=frames)))
                self.changed = self.actions
                check = time.time() + 300
                if time.time() > end:
                    break
            self.act()
        deep = stacks.stacks()
        self.out(json.dumps(dict(stacks=[f"{name} {size - free}/{size}" for free, size, name, _ in deep[:8]])))
        good = [m for m in memory[1:] if m]
        lost = good[0] - min(good[-3:]) if len(good) > 3 else 0
        self.out(json.dumps(dict(done=True, actions=self.actions, titles=self.titles, lost=lost)))
        return int(lost > 100000 or len(good) < len(memory) / 2 or any(gone or not free for free, _, _, gone in deep))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("stock", "ours"):
        sys.exit(__doc__)
    if sys.argv[1] == "ours":
        os.makedirs(deck.RUN, exist_ok=True)
        for script in (["sh", "deck/build.sh", deck.RUN], [sys.executable, "deck/design.py", os.path.join(deck.RUN, "ui.blob")],
                       ["sh", "exfat/build.sh", deck.RUN], ["sh", "keyshift/build.sh", deck.RUN]):
            subprocess.run(script, cwd=ROOT, env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True)
    words = sys.argv[3:]
    sys.exit(Set(sys.argv[1] == "ours", int(next((w for w in words if w.isdigit()), 1)), lambda s: print(s, flush=True), "exfat" in words, "scattered" in words).run(float(sys.argv[2])))
