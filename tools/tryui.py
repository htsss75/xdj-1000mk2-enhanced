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
FAULT_PTR, FAULT = 0x08000414, 0x094B961C       # where the processor goes when it cannot go on
LEND_PTRS = 0x0944AE40, 0x0944B660, 0x0944BE4C, 0x0944C6F8, 0x0944CB58, 0x0944CE14        # LOAD, for callers that leave at an error
READ_PTRS = 0x0944A600, 0x0944A8C4, 0x0944AB6C, 0x0944B398, 0x0944C174, 0x0944D418, 0x0944D670, 0x0944D7E0               # for all others
# one word in each of the six functions that read an analysis file
SECTION_PTRS, SECTION = (0x09457B70, 0x09457EA4, 0x094581D4, 0x09458FD4, 0x094596C4, 0x0945A5E8), 0x09452B3A
BEATS_PTR, BEATS = 0x09458510, 0x09452D40       # and one where they read how many beats there are
PAD_PTR, PAD = 0x080FA760, 0x09550C36           # in the table of the playing screen's buttons: MEMORY's function
GIVE_PTR, GIVE = 0x09382C34, 0x0942FD6E         # all memory is given back through this one
WORDS_PTR, WORDS = 0x0959A070, 0x095A44C6       # the texts of the stick's database come through this one
TAKEN_PTRS = 0x093328A4, 0x09332B4C, 0x09333A54, 0x0933C13C, 0x0933DB98, 0x0933EF68, 0x09340848, 0x09341DA8, 0x0934287C, 0x09342E28, 0x093432A8
TIME_PTR, TIME = 0x094D024C, 0x0958BE88          # what tells the time, for the loop that draws the pictures
PASSED_PTR, PASSED = 0x09522D68, 0x09469B80      # and its timers
CATEGORY_PTR, CATEGORY = 0x092EBE24, 0x09366A22  # the categories of a stick, one by one, for the first level of its lists
MARKS_PTR, MARKS = 0x09522D34, 0x09520C72       # the table of cues and loops is made again
TAKEN = 0x0931B7DA                              # has the sound processor taken the "load"? Asked until it has
# instructions that change: (where, before, after).
# jumps of 32 beats: they are in the table already, but the numbers after the 16s are refused; and in a loop none over 4 is done
PATCHES = (0x09490C5E, b"\x09\xe5", b"\x0b\xe5"), (0x09490D26, b"\x04\xe2", b"\x20\xe2"), \
    (0x09386DDE, bytes.fromhex("4ce0b71fe60f662f0fd209d30b43262f087f"),         # a WAV file whose format is not 1, plain samples:
     bytes.fromhex("6f60fe88028b20e00eafcc064ce0b71fe60f")), \
    (0x0954B1F2, b"\x08\x88", b"\x02\x88"), (0x0954AC3C, b"\x08\x88", b"\x02\x88"), (0x0954D93A, b"\x08\x88", b"\x02\x88"), \
    (0x0954AD14, bytes.fromhex("ba835109"), bytes.fromhex("9e875109")), \
    (0x0955737E, b"\x01\x89", b"\x09\x00")
#   an update is written whatever its version is. Ours still says 1.45, and 1.45 passes over an update to 1.45 without a word: there would
#   be no way back to the original, nor from one of ours to the next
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


def read(out, name):
    with open(os.path.join(out, name), "rb") as f:
        return f.read()


def parts(out):
    """[(where, the end of its place, bytes)]: what was built in the folder `out`, ui.bin first"""
    p = [(CODE, CODE_END, read(out, "ui.bin")), (BLOB, BLOB_END, read(out, "ui.blob"))]
    if os.path.exists(os.path.join(out, "exfat.bin")):
        p.append((EXFAT, EXFAT_END, read(out, "exfat.bin")))
    assert all(len(b) <= end - at for at, end, b in p)
    return p


def changes(parts):
    """[(where, what is there in 1.45, what comes there)] in the firmware: the pointers that lead to ours, and PATCHES. The
    playing screen's is the last"""
    magic, entry, text, _, _, load, wave, touch, panel, header, _, link, beat, tempo, pad, keys, section, beats, lend, fault, _, read, give, _, named, taken, _, marks, clock, passed, category = \
        struct.unpack_from("<31I", parts[0][2])
    assert magic == 0x31304B44
    out, words = [], [(ptr, LOAD, lend) for ptr in LEND_PTRS] + [(ptr, LOAD, read) for ptr in READ_PTRS]
    for _, _, code in parts[2:]:
        magic, *new = struct.unpack_from("<6I", code)
        assert magic == 0x31304645
        words += [(ptr, stock, v) for (ptr, stock), v in zip(EXFAT_HOOKS, new)]
        out.append(UNPARTITIONED)
    words += [(LOAD_PTR, LOAD, load), (LOAD_PTR2, LOAD, load), (WAVE_PTR, WAVE, wave), (TOUCH_PTR, TOUCH, touch), (PANEL_PTR, PANEL, panel),
              (HEADER_PTR, HEADER, header), (LINK_PTR, LINK, link), (BEAT_PTR, BEAT, beat), (TEMPO_PTR, TEMPO, tempo), (PAD_PTR, PAD, pad),
              (KEYS_PTR, KEYS, keys), (FAULT_PTR, FAULT, fault), (BEATS_PTR, BEATS, beats), (GIVE_PTR, GIVE, give), (WORDS_PTR, WORDS, named), (MARKS_PTR, MARKS, marks), (TIME_PTR, TIME, clock), (PASSED_PTR, PASSED, passed),
              (CATEGORY_PTR, CATEGORY, category),
              *((ptr, TAKEN, taken) for ptr in TAKEN_PTRS),
              *((ptr, SECTION, section) for ptr in SECTION_PTRS),
              (TEXT_PTR, TEXT, text), (FLUSH_PTR, FLUSH, entry)]
    return out + list(PATCHES) + [(at, struct.pack("<I", old), struct.pack("<I", new)) for at, old, new in words]


def install(out=deck.RUN, d=deck):
    """put what was built in the folder `out` into the running deck d, unless it was started with it (image.py); the address of
    its counters. The exFAT layer works from the next stick on"""
    p = parts(out)
    code, todo = p[0][2], changes(p)
    count, = struct.unpack_from("<I", code, 16)
    g = d.Gdb()
    try:
        if any(g.read(CODE, 0x100)):
            assert all(g.read(CODE + i, 1024) == code[i:i + 1024] for i in range(0, 0x8000, 1024)), "another build is in it"
            return count
    finally:
        g.close()
    if os.path.exists(os.path.join(out, "keyshift.bin")):
        install_keyshift(out, d)
    g = d.Gdb()
    try:
        for at, old, new in todo:
            assert g.read(at, len(old)) == old and len(new) == len(old), f"{at:#x} holds {g.read(at, len(old)).hex()}"
        for at, end, b in p:
            assert not any(b"".join(g.read(a, 1024) for a in range(at, end if at == EXFAT else at + 1, 1024))), "memory in use"
            g.write(at, b)
        for at, _, new in todo:
            g.write(at, new)
    finally:
        g.close()
    return count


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
