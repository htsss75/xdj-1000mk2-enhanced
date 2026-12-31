#!/usr/bin/env python3
"""A long, restless set: does the player still run, and does it still have its memory?

  soak.py stock|ours MINUTES [SEED] [exfat] [scattered]      our code is built from the sources as they are now

Some four times a second a key, the rotary selector, a finger anywhere on the screen, another track, now and
then the stick pulled out and put back. The same for the original firmware with "stock" and the same SEED, but
for what is under the finger. Ours is powered on with the whole image, see image.py. Every five minutes the stick is out
for some seconds and the free memory noted: without a stick and a track it is the same to the byte, and has to stay
where it was. The firmware's heap is walked through as well, see heap.py. exfat: with such a stick, scattered: its files in many pieces (ours only).

At the end, how much of its stack each task has used (stacks.py). The firmware catches errors of the processor (a bad address,
an unknown instruction) in one place, writes down what it was, and stops everything. That record is looked at all the time,
and that of deck/rescue.c, which gets out of ours. Ends with 1 if there is one in either, if the player stops answering, if a track never comes, if memory went away, if the heap is damaged, or if a task has gone past the end of its stack.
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
import heap
import image
import stacks
import tryui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERROR = 0x0D737D44                      # {what, where + 8, r15, sr, pr}: all 0 as long as nothing happened
HEAP_FREE = 0x0C3697D0
MODEW, POPUP, KEYBOARD = 0x13BCB740, 0x0DA77D90, 0x0DA77DB0
STATE = 0x0D5B0E34                      # 0 no track, 2 one is being loaded, 6 the stick is gone and a loop goes on
MANAGER = 0x0CFCC3BC + 4 * 126          # the task that loads the tracks' sound. Its stack says where it is:
FOREVER = range(0x09332640, 0x09332728) # here it waits for the sound processor, without an end
STOPPED = 0x0A000000 + 4 * 26            # -> how often a lost "stop" was said again (deck/sound.c)
PLAY, CUE, EXIT, OUT, IN, PUSH, NEXT, PREVIOUS = "0x10:0x01", "0x10:0x02", "0x10:0x04", "0x10:0x08", "0x10:0x10", "0x11:0x01", "0x12:0x02", "0x12:0x01"
QUANTIZE, TIME, BACK, TAG, SHORTCUT, FILTER = "0x13:0x01", "0x13:0x02", "0x13:0x04", "0x13:0x08", "0x13:0x10", "0x13:0x20"
BROWSE, USB, PADS, MENU = (165, 37), (51, 262), (712, 37), (567, 37)            # on the original; the third is PERFORM
FUNNEL, OUR_PADS = (755, 74), (705, 26)                 # TRACK FILTER, PERFORM
LINES = (770, 26), (680, 80), (680, 133), (680, 186), (680, 239), (770, 26)          # the three lines and the menu under them, on ours: opened, a line of it, or closed again
QUIET = 600                             # so many actions without a new track: something has got stuck
NEVER = 30                              # seconds: a track that has not come by then does not come any more


class Set:
    def __init__(self, ours, seed, out=print, exfat=False, scattered=False):
        self.ours, self.r, self.out, self.exfat, self.scattered = ours, random.Random(seed), out, exfat, scattered
        self.counts, self.tracks, self.actions, self.start = None, 0, 0, time.time()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.changed, self.called, self.late = 0, None, 0

    def u32(self, a):
        return deck.peek(a)[0]

    def key(self, spec, ms=120):
        deck.key(f"{spec}:{ms}")

    def turn(self, n):
        self.sock.sendto(b"0x0e:%d:0:rot" % (n & 255), ("127.0.0.1", deck.KEYPORT))

    def error(self):
        e = struct.unpack("<5I", deck.dump(ERROR, 20))
        if not any(e) and self.ours:
            e = deck.peek(self.u32(0x0A000050), 6)         # one of ours that did not stop it, see deck/rescue.c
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

    def spot(self, x, y):
        (tryui.original if self.ours else deck.touch)(x, y, 120)

    def other_track(self):
        """from a list, by hand; from the first level of the stick down to a track it takes some pushes"""
        lost = self.u32(STATE) in (0, 6)
        if lost:                                                    # any list may be up, or none. This way leads to a track before long
            for _ in range(4):
                mode = self.u32(MODEW)
                if mode == 2:
                    break
                self.spot(*(PADS if mode == 7 else BROWSE))         # out of the original's PERFORM only its button leads
                self.wait(lambda: self.u32(MODEW) != mode, 2)
            if self.r.random() < .3:                                # it may be LINK or REKORDBOX, where there is nothing. Not always: on
                self.spot(*USB)                                     # the stick's lists already, this opens a menu
                time.sleep(1)
            for _ in range(self.r.randrange(3)):                    # out of a list that has nothing in it
                self.key(BACK)
                time.sleep(.5)
            self.turn(-30)
            time.sleep(.3)
            self.turn(self.r.randrange(3))                          # one of the first three categories, if it is the first level
            time.sleep(.3)
        else:
            if self.u32(MODEW) != 2:
                self.key(BACK)
                self.wait(lambda: self.u32(MODEW) == 2, 3)
            for _ in range(self.r.randrange(1, 5)):
                self.turn(self.r.randrange(-3, 4))
                time.sleep(.15)
        for _ in range(5):
            self.key(PUSH)
            if self.wait(lambda: self.u32(MODEW) != 2, .8):
                break

    def stuck(self):
        """a track is being loaded, or the sound processor waited for, and has been for too long"""
        waits = self.u32(STATE) == 2 or self.u32(self.u32(self.u32(MANAGER) & 0x1FFFFFFF) + 0x38) in FOREVER
        self.called = (self.called or time.time()) if waits else None
        return self.called and time.time() - self.called > NEVER

    def comes_after_all(self):
        """a hand that is quick enough starts one track after the other for half a minute, and none of them is stuck: so all is left alone for
        as long again. What has really got stuck stays so"""
        if not self.wait(lambda: not self.stuck(), NEVER):
            return False
        self.late += 1
        self.called = None
        return True

    def loads(self):
        """counts the tracks that do come"""
        if self.wait(lambda: self.u32(STATE) == 2, .5):
            self.changed, self.tracks = self.actions, self.tracks + 1

    def stick(self):
        deck.unplug()
        time.sleep(self.r.choice((.5, 2, 5)))
        deck.plug(self.image)
        time.sleep(3)

    def act(self):
        r = self.r
        what = "list" if self.u32(STATE) in (0, 6) and r.random() < .3 else r.choices(("track", "list", "play", "cue", "loop", "turn", "push", "key", "finger", "screen", "slider", "stick"),
                         (12, 5, 8, 5, 8, 14, 4, 6, 30, 7, 4, .25))[0]
        if what == "track":
            self.key(r.choice((NEXT, NEXT, PREVIOUS)))
            self.loads()
        elif what == "list":
            self.other_track()
            self.loads()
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
            spot = r.choice((BROWSE, (299, 37), (433, 37), MENU, PADS, USB, (748, 190), (748, 190), (174, 184), (302, 184), FUNNEL, FUNNEL))
            if self.ours and spot == PADS:
                spot = OUR_PADS                 # nobody gets to the original's page there
            if self.ours and spot == MENU:
                deck.touch(*LINES[0], r.choice((120, 120, 1000)))
                time.sleep(r.choice((.05, .4)))
                spot = r.choice(LINES[1:])
            deck.touch(*spot, r.choice((120, 1000))) if spot in (FUNNEL, OUR_PADS, *LINES) else self.spot(*spot)
        elif what == "slider":
            at = min(0x8000 + round(r.uniform(-1, 1) * 0x8000), 0xFFFF)
            for byte, v in ((6, 0x80), (7, 0), (4, at >> 8), (5, at & 255)):
                self.sock.sendto(b"0x%x:%d:0:lvl" % (byte, v), ("127.0.0.1", deck.KEYPORT))
        else:
            self.stick()
        time.sleep(r.choice((.02, .1, .1, .3, .8)))
        self.actions += 1

    # ---- how the player is
    def settled(self):
        """free memory without a stick, when nothing more is given back"""
        deck.unplug()
        time.sleep(3)
        seen = []
        self.wait(lambda: seen.append(self.u32(HEAP_FREE)) or len(seen) > 25 and len(set(seen[-25:])) == 1, 20)
        deck.plug(self.image)
        time.sleep(8)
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
            main = os.path.join(t, "main")
            if self.ours:
                with open(main, "wb") as f:
                    f.write(image.image(deck.RUN))
            deck.start("", {"DECK_MAIN": main} if self.ours else None)
            try:
                if not self.wait(lambda: self.u32(MODEW) == 2, 90):         # ours opens the stick's lists by itself
                    self.key(BACK)
                time.sleep(5)
                if self.ours:
                    self.counts = tryui.install(deck.RUN)                   # it is in already: where its counters are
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
            stuck = self.stuck() and not self.comes_after_all()
            if error or stuck or self.actions - self.changed > QUIET:
                self.out(json.dumps(dict(failed="processor error" if error else "a track that never comes" if stuck else "no new track any more", error=[hex(e) for e in error or ()], actions=self.actions,
                                         mode=self.u32(MODEW), registers=deck.Qmp().hmp("info registers")[:600])))
                deck.shot(os.path.join(deck.RUN, "failed.png"))
                return 1
            if time.time() > check:
                whole = heap.walk()
                if "damaged" in whole:
                    self.out(json.dumps(dict(failed="the heap", actions=self.actions, **whole)))
                    return 1
                memory.append(self.settled())
                frames = deck.peek(self.counts)[0] if self.ours else None
                self.out(json.dumps(dict(minutes=round((time.time() - self.start) / 60, 1), actions=self.actions, tracks=self.tracks, late=self.late, stopped=self.u32(self.u32(STOPPED)) if self.ours else None, free=memory[-1], pictures=frames, heap=whole)))
                check = time.time() + 300
                if time.time() > end:
                    break
            self.act()
        deep = stacks.stacks()
        self.out(json.dumps(dict(stacks=[f"{name} {size - free}/{size}" for free, size, name, _ in deep[:8]])))
        lost = memory[len(memory) // 3] - memory[-1]            # some things are only fetched once, when they are first needed
        self.out(json.dumps(dict(done=True, actions=self.actions, tracks=self.tracks, lost=lost)))
        return int(lost > 100000 or any(gone or not free for free, _, _, gone in deep))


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
