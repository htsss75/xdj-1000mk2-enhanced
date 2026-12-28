#!/usr/bin/env python3
"""What the player's processor spends per picture, in instructions.

  cost.py [stock|ours] [SECONDS]      per function, most expensive first

Emulated time is not the player's time; the number of instructions is the same
on both. Memory accesses that bypass the cache are counted apart, for our code:
they are the expensive ones.
"""
import bisect
import collections
import os
import struct
import subprocess
import sys
import time

import deck
import fw

SO = os.path.join(deck.ROOT, "work", "sh-tools", "insncount.so")
SRC = os.path.join(deck.ROOT, "tools", "insncount.c")
CODE, CODE_END = 0x0A000000, 0x0A050000


def plugin():
    """build it when the source is newer"""
    if not os.path.exists(SO) or os.path.getmtime(SO) < os.path.getmtime(SRC):
        flags = subprocess.run(["pkg-config", "--cflags", "--libs", "glib-2.0"], capture_output=True, text=True, check=True)
        link = ["-undefined", "dynamic_lookup"] if sys.platform == "darwin" else []
        subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-fPIC", "-shared", *link,
                        "-I" + os.path.join(deck.EMU, "qemu-src", "include", "plugins"), "-o", SO, SRC, *flags.stdout.split()],
                       check=True)
    return SO


def out(run=None):
    """run: the folder of one of a pair"""
    return os.path.join(run or deck.RUN, "insncount.bin")


def args(run=None):
    return f" -plugin {plugin()},out={out(run)},lo={CODE:#x},hi={CODE_END:#x}"


def read(run=None):
    """{(block, length): (instructions, accesses past the cache)}"""
    d = open(out(run), "rb").read()
    return {(a, n): (c, u) for a, n, c, u in struct.iter_unpack("<IIQQ", d[4:4 + 24 * struct.unpack_from("<I", d)[0]])}


def span(seconds, run=None):
    """what was executed in between"""
    a = read(run)
    time.sleep(seconds)
    b = read(run)
    return {k: (v[0] - a.get(k, (0, 0))[0], v[1] - a.get(k, (0, 0))[1]) for k, v in b.items() if v[0] != a.get(k, (0, 0))[0]}


PAINTER = 0x09535C1E            # draws the centre waveform: once a picture
# the firmware looks through its memory for some text all the time, one byte after the
# other: nine tenths of everything, whatever the screen does. Left out
SEARCH = (0x094B94E2, 0x094B938A, 0x094B9378, 0x095A65EC, 0x095A72B4, 0x095A4FEC)
_starts = []


def function(a):
    """start of the firmware function around a: after an rts and its delay slot, first push"""
    if not _starts:
        prev = True
        for p in range(fw.BASE + 0x1000, fw.BASE + len(fw.D) - 4, 2):
            w = fw.u16(p)
            if w == 0x000B:
                prev = True
            elif prev and (w & 0xFF0F == 0x2F06 or w == 0x4F22):
                _starts.append(p)
                prev = False
    i = bisect.bisect_right(_starts, a) - 1
    return _starts[i] if i >= 0 else a


def runs(d, at):
    """how often the block that starts at this address ran"""
    return sum(c // n for (a, n), (c, _) in d.items() if a & 0x1FFFFFFF == at)


def by_function(d):
    f = collections.Counter()
    for (a, n), (c, _) in d.items():
        p = a & 0x1FFFFFFF
        f["our code" if CODE <= p < CODE_END else function(p) if fw.inside(p) else p >> 16 << 16] += c
    return f


def work(d):
    """instructions without that search"""
    return sum(c for f, c in by_function(d).items() if f not in {function(a) for a in SEARCH})


def ours(d):
    """(instructions, accesses past the cache) of our code"""
    v = [x for (a, n), x in d.items() if CODE <= a & 0x1FFFFFFF < CODE_END]
    return sum(c for c, _ in v), sum(u for _, u in v)


def parts(d, elf):
    """the same for each function of our code: {name: (instructions, accesses past the cache)}"""
    nm = subprocess.run([os.path.join(deck.ROOT, "work", "sh-tools", "bin", "sh-elf-nm"), "-n", elf], capture_output=True, text=True, check=True)
    f = [(int(a, 16), name.lstrip("_")) for a, kind, name in map(str.split, nm.stdout.splitlines()) if kind in "tT"]
    out = {}
    for (a, n), (c, u) in d.items():
        p = a & 0x1FFFFFFF
        if CODE <= p < CODE_END:
            name = f[max(bisect.bisect_right(f, (p, "~")) - 1, 0)][1]
            out[name] = (out.get(name, (0, 0))[0] + c, out.get(name, (0, 0))[1] + u)
    return out


if __name__ == "__main__":
    what, secs = (sys.argv[1:] + ["ours", "4"][len(sys.argv) - 1:])[:2]
    deck.stop()
    time.sleep(.6)
    deck.start("loaded", args=args())
    time.sleep(2.5)
    if what == "ours":
        import tryui
        tryui.install()
        time.sleep(1.5)
    s = span(float(secs))
    deck.stop()
    n, total = runs(s, PAINTER), work(s)
    print(f"{what}: {n} pictures, {total / n:,.0f} instructions each")
    for f, c in [x for x in by_function(s).most_common(24) if x[0] not in {function(a) for a in SEARCH}]:
        print(f"  {f if isinstance(f, str) else format(f, '08X'):>9} {c / total:6.1%} {c / n:12,.0f}  runs {runs(s, f) / n if isinstance(f, int) else 0:.1f}")
    print(f"  our code: {ours(s)[0] / n:,.0f} instructions, {ours(s)[1] / n:,.0f} memory accesses past the cache")
    if what == "ours":
        for f, (c, u) in sorted(parts(s, os.path.join(deck.RUN, "ui.elf")).items(), key=lambda v: -v[1][0]):
            print(f"    {f:<14}{c / n:10,.0f} {u / n:8,.0f}")
