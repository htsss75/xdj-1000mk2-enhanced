#!/usr/bin/env python3
"""Stop the emulated deck where something happens and say who did it.

  catch.py write ADDR [N]    N stops on writes to ADDR
  catch.py exec ADDR [N]     N stops at an instruction

Each stop prints pc, pr, r0-r15 and return addresses found on the stack.
"""
import collections
import struct
import sys

import deck
import fw


def callers(g, sp, n=96):
    """stack words that follow a jsr/bsr in the image: likely return addresses"""
    out = []
    for w in struct.unpack(f"<{n}I", g.read(sp, 4 * n)):
        a = (w & 0x1FFFFFFF)
        if fw.BASE + 0x800 <= a < fw.BASE + len(fw.D) - 4 and not a & 1:
            op = fw.u16(a - 4)
            if op & 0xF0FF == 0x400B or op >> 12 == 0xB or op & 0xF0FF == 0x0003:
                out.append(a)
    return out


def main(kind, addr, count=5):
    g = deck.Gdb()
    z = {"write": b"2,%x,4", "exec": b"0,%x,2"}[kind] % addr
    assert g.cmd(b"Z" + z) == b"OK"
    seen = collections.Counter()
    try:
        for _ in range(count):
            if not g.cont():
                print("nothing in 10 s")
                break
            r = g.regs()
            seen[r[16], r[17]] += 1
            if seen[r[16], r[17]] == 1:
                print(f"pc={r[16]:08X} pr={r[17]:08X} | " + " ".join(f"r{i}={v:X}" for i, v in enumerate(r[:16])))
                print("   stack:", " ".join(f"{a:08X}" for a in callers(g, r[15])[:14]))
            if kind == "exec":           # step off the breakpoint
                g.cmd(b"z" + z); g.s.sendall(b"$s#73"); g.packet(); g.cmd(b"Z" + z)
    finally:
        g.cmd(b"z" + z)
        g.close()
    for (pc, pr), n in seen.most_common():
        print(f"{n:4d} x pc={pc:08X} pr={pr:08X}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]) if len(sys.argv) > 3 else 5)
