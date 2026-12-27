#!/usr/bin/env python3
"""BEFORE and AFTER pictures of a change: the committed screen and the one in the working tree.

  beforeafter.py NAME [REV] [--track FOLDER]
  beforeafter.py NAME [REV] --exfat

Both go through the same steps in two emulated decks: next track, two hot
cues, a memory point alone and one on a hot cue (all set on the original screen,
which is the same for both), then playing, stopped, another zoom, a finger on the
overview while playing, and a loop with AUTO CUE on. Written to work/images/NAME/: STEP-1-avant.png, STEP-2-apres.png,
and all.png with every pair. REV: what "before" is (HEAD). FOLDER: a copy of the
ANLZ files of a real track (.DAT, .2EX), shown in place of the test track's.
--exfat: other steps, an exFAT stick is put in and a track loaded from it.
"""
import os
import shutil
import socket
import struct
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAVE_LEN, MARKS = 0x0DA7B920, 0x0DA7B920 + 0x2EE10
ANLZ, POSMS, WAVEPOS, MODEW = 0x0B2268A4, 0x0B5DF804, 0x0E3413D4, 0x13BCB740
PLAY, CUE = "0x10:0x01", "0x10:0x02"
STEPS = ("lecture", "pause", "zoom", "doigt", "boucle")
EXFAT_STEPS = ("cle-branchee", "liste", "morceau")


def sections(path):
    d = open(path, "rb").read()
    out, i = {}, struct.unpack_from(">I", d, 4)[0]
    while i + 12 <= len(d):
        head, size = struct.unpack_from(">2I", d, i + 4)
        out[d[i:i + 4]] = d[i + head:i + size]
        i += size
    return out


def real_track(deck, folder):
    """its waveforms and beats in the memory of the loaded test track, then a second look at them"""
    new, beats = sections(os.path.join(folder, "ANLZ0000.2EX")), sections(os.path.join(folder, "ANLZ0000.DAT"))[b"PQTZ"]
    base = deck.peek(ANLZ)[0]
    n, *at = deck.peek(base + 0x420, 5)
    track, g = at[n - 1], deck.Gdb()
    try:
        for slot in range(3):
            count, *e = struct.unpack("<33I", g.read(track + 0x11E8 + slot * 0x2A8, 132))
            for k in range(min(count, 8)):
                tag, size, where = struct.pack("<I", e[4 * k + 1]), e[4 * k + 2], e[4 * k + 3]
                if tag in new and tag != b"PPTH":
                    head = {b"PWV7": 24, b"PWV6": 20, b"PWVC": 14}.get(tag, 0)
                    if head:
                        g.write(where + head, new[tag][:size - head].ljust(size - head, b"\0"))
        n, b = struct.unpack("<I", g.read(WAVE_LEN + 12, 4))[0], np.frombuffer(beats, ">u2").reshape(-1, 4)
        b = [((int(v[2]) << 16) + int(v[3]), int(v[0])) for v in b][:n]
        b += [(10 ** 7, 2)] * (n - len(b))
        g.write(WAVE_LEN + 16, b"".join(struct.pack("<2I", *v) for v in b))
        length = g.read(WAVE_LEN, 4)
        g.write(WAVE_LEN, bytes(4))
    finally:
        g.close()
    time.sleep(.3)
    deck.write(WAVE_LEN, length)
    time.sleep(.5)


def run(build, out, suffix, folder):
    """in a process of its own: DECK_RUN and DECK_PORT say which deck"""
    import deck
    import tryui

    def key(spec, wait=.6, ms=150):
        deck.key(f"{spec}:{ms}")
        time.sleep(wait)

    def play(on):
        for _ in range(3):
            a = deck.peek(POSMS)[0]
            time.sleep(.3)
            if (deck.peek(POSMS)[0] != a) == on:
                return
            key(PLAY)

    def marks():
        n = deck.peek(WAVE_LEN)[0]
        return np.frombuffer(deck.dump(deck.peek(MARKS)[0], 12 * n), "<u4").reshape(-1, 3)[:, 0]

    def until(press, done, name):
        """the emulated deck loses a press now and then"""
        for _ in range(4):
            press()
            t = time.time()
            while time.time() - t < 2.5:
                if done():
                    time.sleep(.4)
                    return
                time.sleep(.1)
        sys.exit(f"{suffix}: {name} does not work")

    def there(flags):
        return len(np.nonzero(marks() & flags)[0])

    def cue(part):
        """a cue point there; after a jump the emulated deck needs seconds before it accepts one"""
        play(True)                              # needle search is refused while waiting at a cue point
        time.sleep(.8)
        play(False)
        n = deck.peek(WAVE_LEN)[0]
        until(lambda: tryui.original(round(116 + 504 * part), 440), lambda: abs(deck.peek(WAVEPOS)[0] / n - part) < .03, "needle search")
        old = set(np.nonzero(marks() & 4)[0])

        def press():
            play(True)
            time.sleep(3)
            play(False)
            key(CUE, .8)
        until(press, lambda: set(np.nonzero(marks() & 4)[0]) - old, "CUE")

    def memory():
        n = there(3)
        until(lambda: tryui.original(748, 190), lambda: there(3) > n, "MEMORY")

    def hot(k):
        until(lambda: tryui.original(712, 37), lambda: deck.peek(MODEW)[0] == 7, "PERFORM")
        until(lambda: deck.touch(174 + 128 * k, 184), lambda: there(0x20 << k), "the pad")
        until(lambda: deck.touch(712, 37), lambda: deck.peek(MODEW)[0] == 1, "PERFORM")
        play(True)
        key(CUE, .8)                            # back to the cue point

    def shot(step):
        deck.shot(os.path.join(out, f"{STEPS.index(step) + 1}-{step}-{suffix}.png"))
    deck.start("loaded")
    try:
        time.sleep(2.2)
        tryui.install(build)
        time.sleep(.5)
        key("0x12:0x02", 3.5)
        if folder:
            real_track(deck, folder)
        cue(.12)
        hot(0)
        cue(.62)
        memory()
        cue(.36)
        hot(1)
        memory()
        play(True)
        time.sleep(2.5)
        shot("lecture")
        play(False)
        shot("pause")
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0E:255:50:rot", ("127.0.0.1", deck.KEYPORT))
        time.sleep(1)
        shot("zoom")
        play(True)
        deck.touch(round(8 + 784 * .8), 440, 300)
        time.sleep(1)
        shot("doigt")
        key("0x13:0x02", 3, 2200)               # TIME MODE held: AUTO CUE
        key("0x10:0x10", 2.6, 1500)             # LOOP IN held: 4 beats
        shot("boucle")
        d = marks() & ~np.uint32(0x18)
        print(suffix, "marks:", [(int(i), hex(d[i])) for i in np.nonzero(d)[0]])
    finally:
        deck.stop()


def run_exfat(build, out, suffix, image):
    import deck
    import tryui

    def shot(step):
        deck.shot(os.path.join(out, f"{EXFAT_STEPS.index(step) + 1}-{step}-{suffix}.png"))
    deck.start("loaded")
    try:
        time.sleep(2.2)
        tryui.install(build)
        deck.unplug()
        time.sleep(3)
        deck.plug(image)
        time.sleep(2.7)
        shot("cle-branchee")
        time.sleep(3)
        deck.key("0x13:0x04:300")               # USB
        time.sleep(4)
        shot("liste")
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:1:0:rot", ("127.0.0.1", deck.KEYPORT))
        time.sleep(1.5)
        for _ in range(3):                      # albums, the first one, its first track
            deck.key("0x11:0x01:300")
            time.sleep(3)
        time.sleep(4)
        shot("morceau")
    finally:
        deck.stop()


def main(name, rev="HEAD", folder=None, exfat=False):
    out = os.path.join(ROOT, "work", "images", name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    jobs = []
    for i, suffix in enumerate(("1-avant", "2-apres")):
        d = f"/tmp/deck-ba{i}"
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        src = os.path.join(ROOT, "deck")
        if not i:
            parts = subprocess.run(["git", "ls-tree", "--name-only", rev, "deck", "exfat"], cwd=ROOT, capture_output=True, text=True, check=True)
            tar = subprocess.run(["git", "archive", rev, *parts.stdout.split()], cwd=ROOT, capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)
            src = os.path.join(d, "deck")
        subprocess.run(["sh", os.path.join(src, "build.sh"), d], env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True)
        subprocess.run([sys.executable, os.path.join(src, "design.py"), os.path.join(d, "ui.blob")], check=True, capture_output=True)
        layer = os.path.join(os.path.dirname(src), "exfat", "build.sh")
        if os.path.exists(layer):
            subprocess.run(["sh", layer, d], env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True)
    steps = EXFAT_STEPS if exfat else STEPS
    if exfat:
        import exfatstick
        folder = "/tmp/deck-ba.img"
        exfatstick.make(folder)
    for i, suffix in enumerate(("1-avant", "2-apres")):         # once both are built
        env = dict(os.environ, DECK_RUN=f"/tmp/deck-ba{i}", DECK_PORT=str(40350 + i))
        jobs.append(subprocess.Popen([sys.executable, __file__, "--run-exfat" if exfat else "--run", f"/tmp/deck-ba{i}", out, suffix, folder or ""], env=env))
    if any([j.wait() for j in jobs]):
        sys.exit("a deck failed")
    sheet = Image.new("RGB", (1630, 510 * len(steps)), (70, 70, 70))
    for i, step in enumerate(steps):
        for k, suffix in enumerate(("1-avant", "2-apres")):
            ImageDraw.Draw(sheet).text((10 + 820 * k, 8 + 510 * i), f"{'AVANT' if not k else 'APRES'}   {step}", fill=(255, 255, 255))
            sheet.paste(Image.open(os.path.join(out, f"{i + 1}-{step}-{suffix}.png")), (5 + 820 * k, 25 + 510 * i))
    sheet.save(os.path.join(out, "all.png"))
    print(os.path.relpath(os.path.join(out, "all.png"), ROOT))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--run"]:
        run(*a[1:])
    elif a[:1] == ["--run-exfat"]:
        run_exfat(*a[1:])
    elif not a or a[0].startswith("-"):
        sys.exit(__doc__)
    else:
        track, exfat = None, "--exfat" in a
        if exfat:
            a.remove("--exfat")
        if "--track" in a:
            i = a.index("--track")
            track = a[i + 1]
            del a[i:i + 2]
        main(*a[:2], folder=track, exfat=exfat)
