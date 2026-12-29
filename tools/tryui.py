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
import fw

sys.path.append(os.path.join(deck.ROOT, "keyshift"))
import patch  # noqa: E402

CODE, CODE_END, BLOB, BLOB_END = 0x0A000000, 0x0A050000, 0x0A090000, 0x0A110000
FLUSH_PTR, FLUSH = 0x093CC010, 0x096103CC       # pointer word, the firmware's own function
TEXT_PTR, TEXT = 0x09363EE8, 0x0935F364
LOAD_PTR, LOAD_PTR2, LOAD = 0x0944C428, 0x0944BBA8, 0x094537EC      # track load, neighbour read ahead

WAVE_PTR, WAVE = 0x09535FEC, 0x095345DA
TOUCH_PTR, TOUCH = 0x0949D2E4, 0x0950D29C
PANEL_PTR, PANEL = 0x0949CD88, 0x09248BE4
HEADER_PTR, HEADER = 0x0954CF84, 0x095140C4
LINK_PTR, LINK = 0x092BD1B8, 0x092CAA82
BEAT_PTR, BEAT = 0x09584604, 0x0948E630
TEMPO_PTR, TEMPO = 0x09316B08, 0x0931B392
KEYS_PTR, KEYS = 0x0949D31C, 0x09542BE6
LEND_PTRS = 0x0944AE40, 0x0944B660, 0x0944BE4C, 0x0944C6F8, 0x0944CB58, 0x0944CE14        # LOAD, for callers that leave at an error
# one word in each of the six functions that read an analysis file
SECTION_PTRS, SECTION = (0x09457B70, 0x09457EA4, 0x094581D4, 0x09458FD4, 0x094596C4, 0x0945A5E8), 0x09452B3A
BEATS_PTR, BEATS = 0x09458510, 0x09452D40       # and one where they read how many beats there are
PAD_PTR, PAD = 0x080FA760, 0x09550C36           # in the table of the playing screen's buttons: MEMORY's function
# instructions that change: (where, before, after).
# jumps of 32 beats: they are in the table already, but the numbers after the 16s are refused; and in a loop none over 4 is done
PATCHES = (0x09490C5E, b"\x09\xe5", b"\x0b\xe5"), (0x09490D26, b"\x04\xe2", b"\x20\xe2"), \
    (0x09386DDE, bytes.fromhex("4ce0b71fe60f662f0fd209d30b43262f087f"),         # a WAV file whose format is not 1, plain samples:
     bytes.fromhex("6f60fe88028b20e00eafcc064ce0b71fe60f")), \
    (0x0954B1F2, b"\x08\x88", b"\x02\x88"), (0x0954AC3C, b"\x08\x88", b"\x02\x88"), (0x0954D93A, b"\x08\x88", b"\x02\x88"), \
    (0x0954AD14, bytes.fromhex("ba835109"), bytes.fromhex("9e875109"))
#   TRACK FILTER, see deck/filter.c. What is to be looked for, "follow the master", and the database's answer when it is asked what it has
#   kept were only heard on a screen this player has not (8): now in a list (2). And "follow the master" asks it that, for nothing else does
#   exts.w r6,r0; cmp/eq #-2,r0; bf 1f; mov #32,r0; bra 09386C06; mov.b @(r0,r12),r6; 1: mov #76,r0; mov.l r11,@(28,r15); mov.l r14,@(r0,r15)
#   "extensible", the newer way to say it: look again, at the format that is given further on. In the place of a message for the
#   firmware's programmers; what follows refuses the file as before

# the exFAT layer (exfat/): its place, the end of the memory it uses, its hooks
EXFAT, EXFAT_END = 0x0A050000, 0x0A080000
EXFAT_HOOKS = ((0x09280D60, 0x09281694), (0x09281708, 0x093A52D2), (0x09281714, 0x093A503C), (0x0928171C, 0x093A5008),
               (0x09281C70, 0x092825EC))
# the key shift (keyshift/): where what puts it into the sound processor's program may be for a moment
DSPLOAD, DSPLOAD_END = 0x0A080000, 0x0A090000
UNPARTITIONED = 0x0809B9E0, b"BSD  4.4", b"EXFAT   "       # a name the firmware accepts in sector 0 of a stick without partitions


def install(out=deck.RUN, d=deck):
    """put ui.bin, ui.blob and, if it was built, exfat.bin from the folder `out` into the running deck d; the address of its counters"""
    if os.path.exists(os.path.join(out, "exfat.bin")):
        install_exfat(out, d)
    if os.path.exists(os.path.join(out, "keyshift.bin")):
        install_keyshift(out, d)
    code = open(os.path.join(out, "ui.bin"), "rb").read()
    blob = open(os.path.join(out, "ui.blob"), "rb").read()
    assert len(code) <= CODE_END - CODE and len(blob) <= BLOB_END - BLOB
    magic, entry, text, on, count, load, wave, touch, panel, header, _, link, beat, tempo, pad, keys, section, beats, lend = \
        struct.unpack_from("<19I", code)
    assert magic == 0x31304B44
    g = d.Gdb()
    try:
        for ptr, stock in ((FLUSH_PTR, FLUSH), (TEXT_PTR, TEXT), (LOAD_PTR, LOAD), (LOAD_PTR2, LOAD),
                           (WAVE_PTR, WAVE), (TOUCH_PTR, TOUCH), (PANEL_PTR, PANEL), (HEADER_PTR, HEADER),
                           (LINK_PTR, LINK), (BEAT_PTR, BEAT), (TEMPO_PTR, TEMPO), (PAD_PTR, PAD), (KEYS_PTR, KEYS),
                           (BEATS_PTR, BEATS), *((ptr, SECTION) for ptr in SECTION_PTRS), *((ptr, LOAD) for ptr in LEND_PTRS)):
            old, = struct.unpack("<I", g.read(ptr, 4))
            assert old == stock, f"{ptr:#x} holds {old:#x}"
        assert not any(g.read(CODE, 256)), "memory in use"
        for at, old, new in PATCHES:
            assert g.read(at, len(old)) == old and len(new) == len(old), f"{at:#x}"
            g.write(at, new)
        g.write(CODE, code)
        g.write(BLOB, blob)
        g.write(LOAD_PTR, struct.pack("<I", load))
        g.write(LOAD_PTR2, struct.pack("<I", load))
        g.write(WAVE_PTR, struct.pack("<I", wave))
        g.write(TOUCH_PTR, struct.pack("<I", touch))
        g.write(PANEL_PTR, struct.pack("<I", panel))
        g.write(HEADER_PTR, struct.pack("<I", header))
        g.write(LINK_PTR, struct.pack("<I", link))
        g.write(BEAT_PTR, struct.pack("<I", beat))
        g.write(TEMPO_PTR, struct.pack("<I", tempo))
        g.write(PAD_PTR, struct.pack("<I", pad))
        g.write(KEYS_PTR, struct.pack("<I", keys))
        g.write(BEATS_PTR, struct.pack("<I", beats))
        for ptr in SECTION_PTRS:
            g.write(ptr, struct.pack("<I", section))
        for ptr in LEND_PTRS:
            g.write(ptr, struct.pack("<I", lend))
        g.write(TEXT_PTR, struct.pack("<I", text))
        g.write(FLUSH_PTR, struct.pack("<I", entry))
    finally:
        g.close()
    return count


def install_exfat(out=deck.RUN, d=deck):
    """put exfat.bin from the folder `out` into the running deck. It works from the next stick on"""
    code = open(os.path.join(out, "exfat.bin"), "rb").read()
    magic, *new = struct.unpack_from("<6I", code)
    assert magic == 0x31304645 and len(code) <= EXFAT_END - EXFAT
    g = d.Gdb()
    try:
        at, stock, name = UNPARTITIONED
        assert g.read(at, len(stock)) == stock
        for ptr, old in EXFAT_HOOKS:
            assert struct.unpack("<I", g.read(ptr, 4))[0] == old, f"{ptr:#x}"
        assert not any(b"".join(g.read(a, 1024) for a in range(EXFAT, EXFAT_END, 1024))), "memory in use"
        g.write(EXFAT, code)
        g.write(at, name)
        for (ptr, _), v in zip(EXFAT_HOOKS, new):
            g.write(ptr, struct.pack("<I", v))
    finally:
        g.close()


def install_keyshift(out=deck.RUN, d=deck):
    """put keyshift.bin from the folder `out` into the sound processor's program. dspload.bin does it, from inside"""
    loader = open(os.path.join(out, "dspload.bin"), "rb").read()
    program = patch.program_of(fw.D)
    todo = b""
    for at, new in patch.writes(program, open(os.path.join(out, "keyshift.bin"), "rb").read()):
        new += bytes(-len(new) % 4)
        i = at - patch.LOAD
        todo += struct.pack("<2I", at, len(new) // 4) + program[i:i + len(new)] + new
    state = DSPLOAD + len(loader)
    everything = loader + bytes(4) + todo + bytes(4)
    assert len(everything) <= DSPLOAD_END - DSPLOAD
    g = d.Gdb()
    try:
        assert not any(g.read(DSPLOAD, len(everything))), "memory in use"
        assert struct.unpack("<I", g.read(TEMPO_PTR, 4))[0] == TEMPO
        g.write(DSPLOAD, everything)
        g.write(TEMPO_PTR, struct.pack("<I", DSPLOAD))
    finally:
        g.close()
    for _ in range(100):
        time.sleep(.05)
        g = d.Gdb()
        try:
            how, = struct.unpack("<I", g.read(state, 4))
            if how:
                g.write(TEMPO_PTR, struct.pack("<I", TEMPO))
        finally:
            g.close()
        if how:
            break
    assert how == 1, "the sound processor's program is not the one that was expected" if how else "the tempo is never sent"
    time.sleep(.05)
    d.write(DSPLOAD, bytes(len(everything)))


def original(x, y, ms=250):
    """touch the original playing screen: ours, if it is there, steps aside meanwhile"""
    on = deck.peek(CODE + 12)[0]
    if not on:
        return deck.touch(x, y, ms)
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
