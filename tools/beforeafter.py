#!/usr/bin/env python3
"""BEFORE and AFTER pictures: the original firmware 1.45 and ours.

  beforeafter.py base [--track FOLDER]     once: every screen of the original, kept in work/ref/base-1.45/
  beforeafter.py base PART...              these again, or for the first time; the others stay
  beforeafter.py NAME [--light] [PART...]  ours now, next to those, in the light theme or as it comes. PART: playing (if none is given), selector, pads, colours, title, end, screens, lists, settings, exfat, trouble, link, sync, other, cards, shift, boot

Each picture is taken at the same step of the same story: a stick with keys and covers, two hot cues, a
memory point alone and one on a hot cue, then playing, stopped, another zoom, a finger
on the overview while playing, and a loop with AUTO CUE on. selector: a loop with TAG TRACK and the rotary selector. pads: then PERFORM, with
hot cues, a loop, beat jumps and deleting. screens: the other screens (BROWSE, MENU...). lists: INFO of the track; then a stick with more tracks, all of
them, in the colour the stick is given, those that go with what is played (ours only), sorted by artist, BPM and key, the window for that, with all the columns ours can have, and a search. settings: UTILITY there, our page SHORTCUT here. colours: the three
looks of our waveform, next to the only one there. title: hidden. end: the last 30 seconds. exfat: an exFAT stick is put in and a track loaded from it.
trouble: the stick is pulled out while its track plays; then one without the file of the track that is to be loaded.
link: a track from the stick of a second, linked player, which has the original firmware on both sides. sync: that one
is the tempo master and plays a track of its own, ours follows it with its slider elsewhere. other: both play the same
track in step, at two places; the three ways ours shows the other player. cards: LINK INFO, with that player playing.
shift: another key for our track, by hand and with KEY SYNC, while that player plays.
boot: the start-up screen.
Ours are written to work/images/NAME/, with every pair in all.png.
FOLDER: a copy of the ANLZ files of a real track (.DAT, .EXT, .2EX), whose waveforms and
beats take the place of the test track's on the emulated stick, for both sides.
"""
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image, ImageDraw

import bootscreen
import brokenstick
import coverstick
import deck
import demostick
import exfatstick
import tryui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAVE_LEN, MARKS = 0x0DA7B920, 0x0DA7B920 + 0x2EE10
POSMS, WAVEPOS, MODEW, POPUP, KIND = 0x0E3413DC, 0x0E3413D4, 0x13BCB740, 0x0DA77D90, 0x0DA77D94
PLAY, CUE = "0x10:0x01", "0x10:0x02"
BASE = os.path.join(ROOT, "work", "ref", "base-1.45")
# where the original screen is touched to open each one, and for how many ms
OPEN = (("perform", (712, 37), 250), ("browse", (165, 37), 250), ("tag-list", (299, 37), 250),
        ("info", (433, 37), 250), ("link-info", (433, 37), 1500), ("menu", (567, 37), 250), ("utility", (567, 37), 1500),
        ("usb", (51, 262), 250), ("search", (165, 37), 1500), ("link", (51, 161), 250), ("rekordbox", (51, 60), 250))
CLOSE = {1: (567, 37), 2: (165, 37), 3: (299, 37), 4: (433, 37), 6: (165, 37), 7: (712, 37)}      # by the screen's number
OURS = {1: (770, 26), 2: (173, 26), 3: (397, 26), 4: (624, 26)}                                                  # and where that is on ours
SONGS, SEARCH, SORT_LINE = 0x83, 0x91, {"ARTIST": 3, "BPM": 5, "KEY": 7}
STEPS = {"playing": ("lecture", "pause", "zoom", "doigt", "boucle"),
         "selector": ("boucle-choisie", "boucle-au-selecteur"),
         "pads": ("pads", "pads-boucle", "pads-beat-jump", "pads-effacer"),
         "screens": ("perform", "perform-beat-jump", *(n for n, *_ in OPEN[1:])),
         "lists": ("info-du-morceau", "liste-premier-niveau", "couleur-choix", "couleur-message", "couleur-liste", "liste-morceaux", "liste-plus-loin", "liste-info", "filtre-page", "filtre-liste", "liste-tri", "liste-par-artiste", "liste-par-bpm", "liste-par-tonalite", "liste-colonnes", "liste-recherche"),
         "settings": ("reglages", "reglages-changes", "reglages-lecture"),
         "colours": ("couleurs-3band", "couleurs-rgb", "couleurs-blue"),
         "title": ("titre-cache",), "end": ("fin-du-morceau",),
         "exfat": ("exfat-branchee", "exfat-liste", "exfat-morceau"), "trouble": ("cle-retiree", "fichier-absent"), "link": ("par-link",), "sync": ("sync-slider",),
         "other": ("autre-lecteur", "autre-lecteur-type-1", "autre-lecteur-type-2"), "cards": ("page-link-info",),
         "shift": ("tonalite-decalee", "tonalite-key-sync"), "boot": ("demarrage",)}
LINKED = "link", "sync", "other", "cards", "shift"
# the original's picture for a step it does not have
SAME = {**dict.fromkeys(STEPS["colours"] + STEPS["title"], "pause"), **dict.fromkeys(STEPS["other"] + STEPS["shift"], "autre-lecteur"),
        "liste-colonnes": "liste-par-tonalite", "filtre-page": "liste-morceaux", "filtre-liste": "liste-morceaux", "boucle-choisie": "lecture", "boucle-au-selecteur": "boucle", **dict.fromkeys(STEPS["pads"], "perform"), "pads-beat-jump": "perform-beat-jump"}
DETAIL, WHOLE = (b"PWV3", b"PWV5", b"PWV7"), (b"PWAV", b"PWV2", b"PWV4", b"PWV6")     # waveforms: 150 columns a second; a fixed number


def sections(d):
    """tag: (start, end) of what follows its header"""
    out, i = {}, struct.unpack_from(">I", d, 4)[0]
    while i + 12 <= len(d):
        head, size = struct.unpack_from(">2I", d, i + 4)
        out[d[i:i + 4]] = i + head, i + size
        i += size
    return out


def swap_track(folder, stick, to=deck):
    """on the stick in the running deck "to", the second track gets the waveforms and beats of the real one, cut to the same length.
    The stick's image file stays as it is: the emulator throws away what is written"""
    from pyfatfs.PyFatFS import PyFatFS
    with open(stick, "rb") as f:
        image = f.read()
    fs, real = PyFatFS(stick, offset=63 * 512, read_only=True), {}
    for ext in ("DAT", "EXT", "2EX"):
        with open(os.path.join(folder, "ANLZ0000." + ext), "rb") as f:
            d = f.read()
        real.update({tag: d[i:j] for tag, (i, j) in sections(d).items()})
    files = [d for d in map(fs.readbytes, fs.walk.files("/PIONEER/USBANLZ")) if "Midnight Drive".encode("utf-16-be") in d]
    assert len(files) == 3
    ours = {tag: j - i for d in files for tag, (i, j) in sections(d).items()}
    part = ours[b"PWV3"] / len(real[b"PWV3"])
    if part > 1 or ours[b"PQTZ"] > len(real[b"PQTZ"]):
        sys.exit("this track is too short: take one of 3 minutes or more")
    for old in files:
        new = bytearray(old)
        for tag, (i, j) in sections(old).items():
            if tag in DETAIL or tag in (b"PQTZ", b"PWVC"):          # PWVC: how high each band is drawn
                new[i:j] = real[tag][:j - i]
            elif tag in WHOLE:
                n = {b"PWAV": 400, b"PWV2": 100}.get(tag, 1200)
                new[i:j] = np.frombuffer(real[tag], "u1").reshape(n, -1)[(np.arange(n) * part).astype(int)].tobytes()
        assert len(new) == len(old) and image.count(old) == 1           # in one piece on the stick
        at = image.index(old)
        new += image[at + len(old):][:-len(old) % 512]
        q, part_file = to.Qmp(), os.path.join(to.RUN, "part.bin")
        with open(part_file, "wb") as f:
            f.write(new)
        try:
            drive = next(b["device"] for b in q("query-block") if stick in json.dumps(b))
            q.hmp(f'qemu-io {drive} "write -s {part_file} {at} {len(new)}"')
        finally:
            q.close()
    time.sleep(.2)
    with open(os.path.join(to.RUN, "start.log"), errors="replace") as f:
        assert f.read().count("wrote ") == 3, "the stick was not changed"


def run(build, out, folder, covers, exfat, demo, broken, parts, light):
    """build: the folder with our code, None for the original firmware. covers, exfat, demo, broken: the images of the sticks"""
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
        sys.exit(f"{name} does not work")

    def there(flags):
        return len(np.nonzero(marks() & flags)[0])

    def cue(part):
        """a cue point there; after a jump the emulated deck needs seconds before it accepts one"""
        play(True)                              # needle search is refused while waiting at a cue point
        time.sleep(.8)
        play(False)
        end = time.time() + 20                  # with several emulators at work the track may still be loading
        while not (n := deck.peek(WAVE_LEN)[0]):
            if time.time() > end:
                sys.exit("no track is loaded")
            time.sleep(.2)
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
        deck.shot(os.path.join(out, step + ".png"))

    def choose(*settings, page=None):
        """on our page of settings; page: its picture, before and after"""
        sys.path.append(os.path.join(ROOT, "deck"))
        import design
        key("0x13:0x10", 1)                     # SHORTCUT
        if page:
            shot(page)
        for name, value in settings:
            tabs = [design.build_page(i) for i in range(len(design.TABS))]
            tab, h = next((i, h) for i, p in enumerate(tabs) for h in p.hits if h[11] == 4 and h[12:14] == (design.SETTINGS[name], value))
            for x0, y0, x1, y1 in (next(h[4:8] for h in tabs[0].hits if h[11] == 4 and h[12:14] == (design.SETTINGS["tab"], tab)), h[4:8]):
                deck.touch((x0 + x1) // 2, (y0 + y1) // 2)
                time.sleep(.6)
        if page:
            shot(page + "-changes")
        deck.touch(27, 26)
        time.sleep(1)

    def playing():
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
        if build and "colours" in parts:
            for step, value in zip(STEPS["colours"], (0, 1, 2)):
                choose(("wave", value))
                shot(step)
            choose(("wave", 0))
        if build and "title" in parts:
            deck.touch(472, 48)
            time.sleep(1)
            shot("titre-cache")
            deck.touch(472, 48)
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0E:255:50:rot", ("127.0.0.1", deck.KEYPORT))
        time.sleep(1)
        shot("zoom")
        play(True)
        deck.touch(round(76 + 708 * .8 if build else 116 + 504 * .8), 440, 300)
        time.sleep(1)
        shot("doigt")
        key("0x13:0x02", 3, 2200)               # TIME MODE held: AUTO CUE
        key("0x10:0x10", 2.6, 1500)             # LOOP IN held: 4 beats
        shot("boucle")
        d = marks() & ~np.uint32(0x18)
        print("marks:", [(int(i), hex(d[i])) for i in np.nonzero(d)[0]])

    def end():
        key("0x10:0x04", 1)                     # out of the loop
        play(False)
        n = deck.peek(WAVE_LEN)[0]
        spot = (round(76 + 708 * .82), 440) if build else (round(116 + 504 * .82), 440)
        until(lambda: deck.touch(*spot), lambda: abs(deck.peek(WAVEPOS)[0] / n - .82) < .03, "needle search")
        play(True)
        while n - deck.peek(WAVEPOS)[0] > 28 * 150:
            time.sleep(.2)
        for _ in range(60):                     # the bar flashes: when it is lit
            shot("fin-du-morceau")
            if max(Image.open(os.path.join(out, "fin-du-morceau.png")).convert("RGB").getpixel((600, 463 if build else 431))) > 200:
                break

    def selector():
        """ours only: TAG TRACK held, a loop of 8 chosen with the rotary selector, then started"""
        def send(spec):
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(spec, ("127.0.0.1", deck.KEYPORT))
            time.sleep(.5)
        play(True)
        key("0x10:0x04", 1)
        send(b"0x13:8:0:hold")
        send(b"0x0e:247:0:rot")                 # to the shortest, and five up
        send(b"0x0e:5:0:rot")
        shot("boucle-choisie")
        send(b"0x11:1:200:or")
        time.sleep(1)
        shot("boucle-au-selecteur")
        send(b"0x13:8:0:rel")
        key("0x10:0x04", 1)

    def pads():
        """ours only: the original's PERFORM is among the screens"""
        def pad(row, i, wait=1.0):
            deck.touch(117 + 78 * i, (228, 297)[row], 300)
            time.sleep(wait)
        play(True)
        key("0x10:0x04", 1)                     # out of the loop
        deck.touch(705, 26)
        time.sleep(1)
        pad(0, 2)
        time.sleep(2)
        pad(0, 4)
        time.sleep(1.5)
        shot("pads")
        pad(1, 4, 1.5)
        pad(0, 5)
        shot("pads-boucle")
        deck.touch(46, 297)                     # LOOP / JUMP, and the second page of jumps
        time.sleep(.6)
        deck.touch(747, 297)
        key("0x10:0x04", 1)
        shot("pads-beat-jump")
        deck.touch(46, 228)                     # HOT CUE / DELETE
        time.sleep(1)
        shot("pads-effacer")
        deck.touch(46, 297)
        time.sleep(.5)
        deck.touch(705, 26)
        time.sleep(1)

    def closed():
        return deck.peek(MODEW)[0] == 1 and not deck.peek(POPUP)[0] & 8

    def screens():
        for name, spot, ms in OPEN:
            if build and name == "menu":        # ours opens under the three lines; its second line is what the original has there
                deck.touch(770, 26, 150)
                time.sleep(.8)
                shot("menu")
                deck.touch(770, 26, 150)
                time.sleep(.8)
                continue
            if build and name == "perform":     # pages of ours: the firmware goes on showing its playing screen, so they are opened by a finger on ours
                deck.touch(705, 26, 150)
                time.sleep(1.5)
                shot(name)
                deck.touch(46, 297)             # LOOP / JUMP
                time.sleep(1.2)
                shot("perform-beat-jump")
                deck.touch(46, 297)
                time.sleep(.6)
                deck.touch(705, 26, 150)
                time.sleep(1)
                continue
            if build and name == "link-info":
                deck.touch(630, 26, 1500)
                time.sleep(1.5)
                shot(name)
                deck.touch(27, 26, 150)
                time.sleep(1)
                continue
            if build and name == "utility":     # that line of the menu opens our page of settings
                deck.touch(770, 26, 150)
                time.sleep(.8)
                deck.touch(680, 80, 150)
                time.sleep(1.5)
                shot(name)
                deck.touch(27, 26, 150)
                time.sleep(1)
                continue
            until(lambda: tryui.original(*spot, ms), lambda: not closed(), name)
            time.sleep(1.5)
            shot(name)
            if name == "perform":
                deck.touch(52, 50)
                time.sleep(1.2)
                shot("perform-beat-jump")
                deck.touch(52, 50)
                time.sleep(.6)
            until(lambda: deck.touch(*(CLOSE | (OURS if build else {})).get(deck.peek(MODEW)[0], (165, 37))), closed, "leaving " + name)

    def lists():
        """with the rotary selector and the original's buttons on both sides"""
        cell = 0x0DA77E0C

        def turn(n):
            for _ in range(abs(n)):
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:%d:0:rot" % (1 if n > 0 else 255), ("127.0.0.1", deck.KEYPORT))
                time.sleep(.3)
            time.sleep(1.5)

        def line(c=0):
            return next((r for r in range(1, 8) if deck.peek(cell + 0x110C * c + 0x220 * r - 0x1C)[0] & 8), 0)
        deck.unplug()
        time.sleep(3)
        deck.plug(demo)
        time.sleep(8)
        until(lambda: tryui.original(51, 262), lambda: deck.peek(MODEW)[0] == 2, "USB")
        time.sleep(4)
        turn(-6)
        while deck.peek(cell + 0x220 * line() - 0x14)[0] & 255 != SONGS:
            turn(1)
        key("0x11:0x01", 3, 300)
        turn(6)
        until(lambda: key("0x11:0x01", 3, 300), lambda: deck.peek(MODEW)[0] == 1, "loading a track")        # the other stick's goes on in an emergency loop
        play(True)
        until(lambda: deck.touch(*((630, 26) if build else (433, 37))), lambda: deck.peek(MODEW)[0] == 4, "INFO of the track")
        time.sleep(2)
        shot("info-du-morceau")
        until(lambda: deck.touch(*((624, 26) if build else (433, 37))), lambda: deck.peek(MODEW)[0] == 1, "the playing screen")
        until(lambda: key("0x13:0x04", 1.5), lambda: deck.peek(MODEW)[0] == 2, "BROWSE")
        key("0x13:0x04", 3)                     # BACK
        shot("liste-premier-niveau")

        def colour(which):                      # the stick's: 0 none, 2 red
            until(lambda: deck.touch(*((770, 26, 1000) if build else (567, 37))), lambda: deck.peek(POPUP)[0] & 8, "MENU")
            turn(3 - line(1))
            key("0x11:0x01", 2, 300)
            turn(9 * (1 if which else -1))      # to one end, for it opens at the one that is chosen
            turn(which - 8 if which else 0)
        colour(2)
        shot("couleur-choix")
        key("0x11:0x01", 1, 300)
        shot("couleur-message")
        time.sleep(5)
        key("0x11:0x01", 3, 300)
        shot("couleur-liste")
        key("0x13:0x04", 3)
        colour(0)
        key("0x11:0x01", 6, 300)
        key("0x11:0x01", 3, 300)
        shot("liste-morceaux")
        turn(9)
        shot("liste-plus-loin")
        info = (624, 26) if build else (433, 37)
        until(lambda: deck.touch(*info), lambda: deck.peek(KIND)[0] == 6, "INFO")
        time.sleep(2)
        shot("liste-info")
        until(lambda: deck.touch(*info), lambda: deck.peek(KIND)[0] != 6, "no INFO")
        time.sleep(1.5)
        if build:                               # what goes with the track that plays
            deck.touch(750, 80, 1000)
            time.sleep(3)
            deck.touch(710, 140)                # MASTER PLAYER
            time.sleep(3)
            shot("filtre-page")
            deck.touch(27, 26)
            time.sleep(1.5)
            shot("filtre-liste")
            deck.touch(750, 80)
            time.sleep(2)
        for by, step in (("ARTIST", "liste-par-artiste"), ("BPM", "liste-par-bpm"), ("KEY", "liste-par-tonalite")):
            until(lambda: deck.touch(770, 26, 1000) if build else deck.touch(567, 37), lambda: deck.peek(POPUP)[0] & 8, "MENU")
            time.sleep(1)
            if by == "ARTIST":
                shot("liste-tri")
            turn(SORT_LINE[by] - line(1))
            key("0x11:0x01", 3, 300)
            shot(step)
        if build:
            choose(("artists", 1), ("times", 1))
            time.sleep(4)
            shot("liste-colonnes")
            choose(("artists", 0), ("times", 0))
        key("0x13:0x04", 3)
        while deck.peek(cell + 0x220 * line() - 0x14)[0] & 255 != SEARCH:
            turn(1)
        key("0x11:0x01", 3, 300)
        for letter in ((199, 350), (265, 350)):         # E, R: the keyboard is the same one on both sides
            deck.touch(*letter)
            time.sleep(1.5)
        turn(3)
        shot("liste-recherche")

    def settings():
        """as the player comes; then QUANTIZE by the half beat, the time played, and the key as 8A (ours only)"""
        def turn(n):
            for _ in range(abs(n)):
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:%d:0:rot" % (1 if n > 0 else -1), ("127.0.0.1", deck.KEYPORT))
                time.sleep(.5)
        if build:
            choose(("quantize", 1), ("time", 0), ("key", 2), page="reglages")
        else:
            until(lambda: tryui.original(567, 37, 1500), lambda: not closed(), "UTILITY")
            time.sleep(1.5)
            shot("reglages")
            turn(2)
            key("0x11:0x01")
            turn(-1)
            key("0x11:0x01", 1)
            key("0x13:0x02", 1)                 # TIME MODE
            shot("reglages-changes")
            until(lambda: deck.touch(165, 37), closed, "leaving UTILITY")
            time.sleep(1)
        shot("reglages-lecture")

    def other_stick(image, name=None):
        """put in, and the first track of the first album loaded. name: pictures on the way"""
        deck.unplug()
        time.sleep(3)
        deck.plug(image)
        if image == covers and folder:
            swap_track(folder, image)
        time.sleep(2.7)
        if name:
            shot(name + "-branchee")
        time.sleep(3)
        key("0x13:0x04", 4, 300)                # USB
        if name:
            shot(name + "-liste")
        line = lambda: [r for r in range(1, 8) if deck.peek(0x0DA77E0C + 0x220 * r - 0x1C)[0] & 8]
        while (at := line()) != (album := [r for r in range(1, 8) if deck.peek(0x0DA77E0C + 0x220 * r - 0x14)[0] & 255 == 0x82]):
            if at and album:
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:%d:0:rot" % (1 if at < album else 255), ("127.0.0.1", deck.KEYPORT))
            time.sleep(1.5)
        for _ in range(3):                      # albums, the first one, its first track
            key("0x11:0x01", 3, 300)
        time.sleep(4)
        if name:
            shot(name + "-morceau")

    def trouble():
        play(True)
        time.sleep(3)
        deck.unplug()
        time.sleep(4)
        shot("cle-retiree")
        other_stick(broken)
        key("0x12:0x02", 3)
        shot("fichier-absent")

    deck.stop()
    time.sleep(1)
    deck.start("loaded")
    try:
        time.sleep(2.2)
        if build:
            tryui.install(build)
        time.sleep(.5)
        if light:
            choose(("theme", 1))
        if set(parts) - {"exfat", "lists", "trouble"}:
            other_stick(covers)
            key("0x12:0x02", 3.5)               # the second track, with the real waveforms
            playing()
        if build and "selector" in parts:
            selector()
        if build and "pads" in parts:
            pads()
        if "end" in parts:
            end()
        if "screens" in parts:
            key("0x10:0x04", 1.5)               # out of the loop
            screens()
        if "settings" in parts:
            settings()
        if "lists" in parts:
            lists()
        if "exfat" in parts:
            other_stick(exfat, "exfat")
        if "trouble" in parts:
            trouble()
    finally:
        deck.stop()


def boot(build, out):
    """power on, and the last picture before the playing screen"""
    env, last = {}, None
    if build:
        env["DECK_MAIN"] = os.path.join(out, "main")
        with open(os.path.join(deck.EMU, "extract", "xdj1000mk2", "main_unpacked.bin"), "rb") as f, open(env["DECK_MAIN"], "wb") as g:
            g.write(bootscreen.ours(f.read()))
    deck.stop()
    time.sleep(1)
    deck.start("", env)
    try:
        while not last or not np.asarray(last)[:80].any():
            last = deck.shot(os.path.join(out, "now.png")).convert("RGB")
            if not np.asarray(last)[:80].any():
                last.save(os.path.join(out, "demarrage.png"))
    finally:
        deck.stop()
        for name in ("main", "now.png"):
            if os.path.exists(os.path.join(out, name)):
                os.remove(os.path.join(out, name))


def linked(build, out, folder, covers, parts, light):
    """player 1, playing the second track on player 2's stick"""
    from pair import Pair
    pair = Pair(tempfile.mkdtemp(prefix="pair-", dir="/tmp"))
    one, two = pair.players

    def turn(p=one):
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:1:0:rot", ("127.0.0.1", p.KEYPORT))
        time.sleep(1.5)

    def key(spec, wait, p=one):
        p.key(spec + ":150")
        time.sleep(wait)

    def slider(p, part):
        """-1 to 1. The panel sends its place and its middle"""
        for byte, v in ((6, 0x80), (7, 0), (4, 0x80 + round(part * 0x7F)), (5, 0)):
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x%x:%d:0:lvl" % (byte, v), ("127.0.0.1", p.KEYPORT))
            time.sleep(.05)

    def until(p, spot, word, value):
        for _ in range(4):
            p.touch(*spot)
            t = time.time()
            while time.time() - t < 2.5:
                if p.peek(word)[0] == value:
                    return time.sleep(.5)
                time.sleep(.1)
        sys.exit(f"{word:#x} does not become {value}")

    def together(track):
        """player 2 plays this one of its tracks and is the tempo master, player 1 follows"""
        for p in (one, two):                        # before: a player that is given the same track as the master's follows at once
            slider(p, 0)
        key("0x13:0x04", 4, two)
        if two.dump(0x0DA77E0E, 6).decode("utf-16-le") == "USB":
            turn(two)
            turn(two)
            key("0x11:0x01", 3, two)
        else:                                       # the list it was left in, on the track of then
            for _ in range(3):
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:255:0:rot", ("127.0.0.1", two.KEYPORT))
                time.sleep(1.5)
        for _ in range(track):
            turn(two)
        key("0x11:0x01", 8, two)
        slider(two, .15)
        until(two, (748, 353), 0x0E341404, 1)       # MASTER
        for p in (one, two):
            a = p.peek(POSMS)[0]
            time.sleep(.5)
            if p.peek(POSMS)[0] == a:
                p.key(PLAY + ":150")
        if not one.peek(0x0D5AEA88)[0]:
            until(one, (701, 362) if build else (675, 353), 0x0D5AEA88, 1)

    def choose(name, value):
        """on our page of settings"""
        sys.path.append(os.path.join(ROOT, "deck"))
        import design
        one.key("0x13:0x10:150")
        time.sleep(1)
        tabs = [design.build_page(i) for i in range(len(design.TABS))]
        tab, spot = next((i, h[4:8]) for i, p in enumerate(tabs) for h in p.hits if h[11] == 4 and h[12:14] == (design.SETTINGS[name], value))
        for x0, y0, x1, y1 in (next(h[4:8] for h in tabs[0].hits if h[11] == 4 and h[12:14] == (design.SETTINGS["tab"], tab)), spot, (27, 26, 27, 26)):
            one.touch((x0 + x1) // 2, (y0 + y1) // 2)
            time.sleep(1)

    def other():
        together(1)
        two.touch(round(116 + 504 * .2), 440)
        time.sleep(8)
        one.shot(os.path.join(out, "autre-lecteur.png"))
        if build:
            for value, name in ((1, "-type-1"), (2, "-type-2"), (0, None)):
                choose("phase", value)
                if name:
                    time.sleep(2)
                    one.shot(os.path.join(out, f"autre-lecteur{name}.png"))

    def cards():
        together(0)
        one.touch(*((630, 26, 1500) if build else (433, 37, 1500)))       # INFO, held
        time.sleep(6)
        one.shot(os.path.join(out, "page-link-info.png"))
        one.touch(*((27, 26) if build else (433, 37)))
        time.sleep(1.5)

    def shift():
        together(0)
        time.sleep(3)
        for spot in ((286, 48), (180, 317), (180, 317), (180, 317)):    # the key; + three times
            one.touch(*spot, 150)
            time.sleep(.7)
        one.shot(os.path.join(out, "tonalite-decalee.png"))
        one.touch(46, 317, 150)
        time.sleep(1)
        one.shot(os.path.join(out, "tonalite-key-sync.png"))
        for spot in ((140, 317), (286, 48)):
            one.touch(*spot, 150)
            time.sleep(.7)

    def sync():
        together(0)
        slider(one, .38)
        time.sleep(5)                               # the firmware says that this changes nothing
        one.shot(os.path.join(out, "sync-slider.png"))
    try:
        if build:
            tryui.install(build, one)
            time.sleep(.5)
            if light:
                choose("theme", 1)
        two.unplug()
        time.sleep(3)
        two.plug(covers)
        if folder:
            swap_track(folder, covers, two)
        time.sleep(6)
        if build:                               # it is a line of the menu there
            one.touch(770, 26, 150)
            time.sleep(.5)
        one.touch(*((672, 139) if build else (51, 161)))
        time.sleep(3)
        turn()
        turn()
        key("0x11:0x01", 3)                     # TRACK, its second line
        turn()
        key("0x11:0x01", 9)
        key(PLAY, 1.5)
        one.touch(round(76 + 708 * .36 if build else 116 + 504 * .36), 440)
        time.sleep(3)
        key(PLAY, 5)
        assert one.peek(MODEW)[0] == 1 and one.dump(0x0DA77E0E, 28).decode("utf-16-le") == "Midnight Drive"
        if "link" in parts:
            one.shot(os.path.join(out, "par-link.png"))
        if "other" in parts:
            other()
        if "cards" in parts:
            cards()
        if "shift" in parts and build:
            shift()
        if "sync" in parts:
            sync()
    finally:
        pair.stop()
        shutil.rmtree(os.path.dirname(one.RUN), ignore_errors=True)


def main(name, parts, folder, again=False, light=False):
    base, note = name == "base", os.path.join(BASE, "track.txt")
    out = BASE if base else os.path.join(ROOT, "work", "images", name)
    if not base or again:
        if not os.path.exists(note):
            sys.exit("no pictures of the original yet: beforeafter.py base")
        with open(note) as f:
            folder = f.read()
    if not base:
        os.makedirs(deck.RUN, exist_ok=True)
        for script in (["sh", "deck/build.sh", deck.RUN], [sys.executable, "deck/design.py", os.path.join(deck.RUN, "ui.blob")],
                       ["sh", "exfat/build.sh", deck.RUN], ["sh", "keyshift/build.sh", deck.RUN]):
            subprocess.run(script, cwd=ROOT, env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True)
    with tempfile.TemporaryDirectory() as t:
        covers, exfat, demo, broken = (os.path.join(t, n) for n in ("covers.img", "exfat.img", "demo.img", "broken.img"))
        coverstick.make(covers)
        if "exfat" in parts:
            exfatstick.make(exfat)
        if "lists" in parts:
            demostick.make(demo)
        if "trouble" in parts:
            brokenstick.make(broken)
        new = os.path.join(t, "new")
        os.makedirs(new)
        what = None if base else deck.RUN, new, folder and os.path.join(ROOT, folder), covers
        if "boot" in parts:
            boot(*what[:2])
        if set(parts) - set(LINKED) - {"boot"}:
            run(*what, exfat, demo, broken, [p for p in parts if p not in LINKED + ("boot",)], light)
        if set(parts) & set(LINKED):
            linked(*what, parts, light)
        if not again:
            shutil.rmtree(out, ignore_errors=True)          # only now: a run that fails takes nothing away
        shutil.copytree(new, out, dirs_exist_ok=again)
    if again:
        return
    if base:
        with open(note, "w") as f:              # last: the set is complete
            f.write(folder)
    sheet(out, parts)


def sheet(out, parts):
    """all.png: the original's pictures alone, or ours next to them"""
    steps = [s for p in parts for s in STEPS[p]]
    if out == BASE:
        cells = [(k % 3, k // 3, s, BASE) for k, s in enumerate(steps)]
    else:
        cells = [(k, i, f"{side}   {SAME.get(s, s) if at == BASE else s}", at) for i, s in enumerate(steps)
                 for k, (side, at) in enumerate((("AVANT (firmware officiel 1.45)", BASE), ("APRES (notre mod)", out)))]
    im = Image.new("RGB", (820 * (max(c[0] for c in cells) + 1) - 10, 510 * (cells[-1][1] + 1)), (70, 70, 70))
    for x, y, title, at in cells:
        ImageDraw.Draw(im).text((10 + 820 * x, 8 + 510 * y), title, fill=(255, 255, 255))
        im.paste(Image.open(os.path.join(at, title.split()[-1] + ".png")), (5 + 820 * x, 25 + 510 * y))
    im.save(os.path.join(out, "all.png"))
    print(os.path.relpath(os.path.join(out, "all.png"), ROOT))


if __name__ == "__main__":
    a, track = sys.argv[1:], ""
    if "--track" in a:
        i = a.index("--track")
        track = a[i + 1]
        del a[i:i + 2]
    light = "--light" in a
    if light:
        a.remove("--light")
    if not a or a[0].startswith("-") or light and a[0] == "base" or set(a[1:]) - set(STEPS):
        sys.exit(__doc__)
    main(a[0], a[1:] or ([p for p in STEPS if p not in ("colours", "title", "shift", "selector", "pads")] if a[0] == "base" else ["playing"]), track, a[0] == "base" and len(a) > 1, light)
