#!/usr/bin/env python3
"""Static look at the unpacked XDJ-1000MK2 1.45 image (base 0x08000000).

  fw.py dis ADDR [COUNT]       disassemble (constants resolved)
  fw.py xref VALUE [...]       where a 32-bit value sits in the image (data / literal pools)
  fw.py users ADDR             instructions that load the literal at ADDR
  fw.py func ADDR              start of the function around ADDR (last sts.l pr / push run)
  fw.py find HEXBYTES          byte pattern, '..' = any byte
  fw.py strings REGEX          ASCII strings
"""
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
BASE = 0x08000000
D = open(IMAGE, "rb").read()


def u16(a):
    return struct.unpack_from("<H", D, a - BASE)[0]


def u32(a):
    return struct.unpack_from("<I", D, a - BASE)[0]


def inside(a):
    return BASE <= a < BASE + len(D) - 4


def find_all(b, align=1):
    i = D.find(b)
    while i >= 0:
        if i % align == 0:
            yield BASE + i
        i = D.find(b, i + 1)


def xref(v):
    """v itself and its uncached alias, on 4-byte boundaries"""
    out = []
    for w in {v, (v & 0x1FFFFFFF) | 0xA0000000, (v & 0x1FFFFFFF) | 0x80000000}:
        out += [(a, w) for a in find_all(struct.pack("<I", w), 4)]
    return sorted(out)


def users(pool):
    """mov.l @(disp,pc),Rn and mova that reach this literal"""
    out = []
    for pc in range(pool - 1024, pool, 2):
        if not inside(pc):
            continue
        w = u16(pc)
        if w >> 12 == 0xD and ((pc + 4) & ~3) + (w & 0xFF) * 4 == pool:
            out.append((pc, (w >> 8) & 15))
    return out


def func(a):
    """walk back to the first push of the prologue that saves pr before a"""
    a &= ~1
    pc = a
    while pc > a - 0x4000 and u16(pc) != 0x4F22:       # sts.l pr,@-r15
        pc -= 2
    while u16(pc - 2) & 0xFF0F == 0x2F06:               # mov.l Rn,@-r15
        pc -= 2
    return pc


def dis(a, count=60):
    from capstone import Cs, CS_ARCH_SH, CS_MODE_LITTLE_ENDIAN, CS_MODE_SH4A
    cs = Cs(CS_ARCH_SH, CS_MODE_SH4A | CS_MODE_LITTLE_ENDIAN)
    for pc in range(a, a + 2 * count, 2):
        w = u16(pc)
        ins = next(cs.disasm(struct.pack("<H", w), pc), None)
        s = f"{ins.mnemonic} {ins.op_str}" if ins else f".word {w:#06x}"
        if w >> 12 == 0xD:
            p = ((pc + 4) & ~3) + (w & 0xFF) * 4
            s = f"mov.l [{p:08X}]={u32(p):#010x},r{(w >> 8) & 15}"
        elif w >> 12 == 9:
            p = pc + 4 + (w & 0xFF) * 2
            s = f"mov.w [{p:08X}]={u16(p):#06x},r{(w >> 8) & 15}"
        elif w >> 12 in (0xA, 0xB):
            d = w & 0xFFF
            d -= (d & 0x800) << 1
            s = f"{'bra' if w >> 12 == 0xA else 'bsr'} {pc + 4 + 2 * d:08X}"
        elif w >> 8 in (0x89, 0x8B, 0x8D, 0x8F):
            d = w & 0xFF
            d -= (d & 0x80) << 1
            s = f"{ {0x89: 'bt', 0x8B: 'bf', 0x8D: 'bt/s', 0x8F: 'bf/s'}[w >> 8]} {pc + 4 + 2 * d:08X}"
        print(f"{pc:08X}  {w:04x}  {s}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    c, a = sys.argv[1], sys.argv[2:]
    if c == "dis":
        dis(int(a[0], 16), int(a[1]) if len(a) > 1 else 60)
    elif c == "xref":
        for v in a:
            r = xref(int(v, 16))
            print(v, len(r), "hits")
            for p, w in r[:40]:
                print(f"  {p:08X} = {w:08X}  used by", " ".join(f"{q:08X}(r{n})" for q, n in users(p)) or "-")
    elif c == "users":
        print(" ".join(f"{q:08X}(r{n})" for q, n in users(int(a[0], 16))))
    elif c == "func":
        print(f"{func(int(a[0], 16)):08X}")
    elif c == "find":
        pat = b"".join(b"." if x == ".." else re.escape(bytes.fromhex(x)) for x in re.findall("..", a[0].replace(" ", "")))
        for m in list(re.finditer(pat, D, re.S))[:40]:
            print(f"{BASE + m.start():08X}")
    elif c == "strings":
        for m in re.finditer(rb"[\x20-\x7e]{5,}", D):
            if re.search(a[0], m.group().decode(), re.I):
                print(f"{BASE + m.start():08X} {m.group().decode()[:120]}")
    else:
        sys.exit(__doc__)
