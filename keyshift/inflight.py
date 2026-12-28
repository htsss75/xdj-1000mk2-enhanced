#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""An instruction of the C6747 may take some cycles to give its result, and until then its register still has what was in it.
Code that reads the old value in that time works, unless an interrupt comes right there: it waits for the result first.
This follows every way through our code and lists such places. During a branch's delay slots no interrupt comes.

  inflight.py KEYSHIFT.ELF
"""
import os
import re
import subprocess
import sys

OBJDUMP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "tic6x-tools", "bin", "tic6x-elf-objdump")
LATER = {"ldw": 4, "ldh": 4, "ldhu": 4, "ldb": 4, "ldbu": 4, "lddw": 4, "ldndw": 4, "ldnw": 4, "mpysp": 3, "addsp": 3, "subsp": 3,
         "intsp": 3, "intspu": 3, "spint": 3, "sptrunc": 3, "mpy32": 3}
AT_ONCE = {"mvk", "mvkh", "mvklh", "mv", "add", "sub", "addaw", "addah", "addab", "addad", "addk", "shl", "shr", "shru", "or", "and", "xor", "clr", "set",
           "ext", "extu", "cmpeq", "cmpgt", "cmplt", "cmpgtu", "cmpltu", "cmpgtsp", "cmpltsp", "cmpeqsp", "zero", "neg", "addkpc", "callp", "b", "nop",
           "stw", "sth", "stb", "stdw", "subaw", "not", "andn", "min2", "max2", "sshl", "mvc"}


def names(text):
    """registers in a piece of text; a pair is both"""
    return re.findall(r"\b[ab]\d+\b", text)


def read(elf):
    """{address: (parallel with the one before, op, written, read, target, cycles, on condition)}"""
    out = {}
    for line in subprocess.run([OBJDUMP, "-d", elf], capture_output=True, text=True, check=True).stdout.splitlines():
        m = re.match(r"([0-9a-f]{8}):\t[0-9a-f]+ \t(\|\| )?(?:\[(!?)([ab]\d+)\] )?(\w+)(?: (\.\w+))?(?: (.*))?$", line)
        if not m:
            continue
        a, par, _, cond, op, _, rest = m.groups()
        rest = re.sub(r"<[^>]*>", "", rest or "").strip()
        assert op in LATER or op in AT_ONCE, op
        args = [v for v in re.split(r",(?![^()]*\))", rest) if v]
        target, cycles, w, r = None, 1, [], names(cond or "")
        if op == "nop":
            cycles = int(args[0]) if args else 1
        elif op in ("b", "callp"):
            r += names(args[0])
            target = None if names(args[0]) else int(args[0], 16)
            w = [(v, 0) for v in args[1:] for v in names(v)]
            if op == "callp":
                cycles = 6
        elif op.startswith("st"):
            r += names(rest)
        elif op == "addkpc":
            w, cycles = [(v, 0) for v in names(args[1])], 1 + int(args[2])
        else:
            w = [(v, LATER.get(op, 0)) for v in names(args[-1])]
            r += names(",".join(args[:-1]))
            if op in ("addk", "mvkh", "mvklh"):
                r += names(args[-1])
            if "++" in rest or "--" in rest:
                w += [(v, 0) for v in names(re.search(r"\*[^,]*", rest)[0])]
        out[int(a, 16)] = (bool(par), op, w, r, target, cycles, bool(cond))
    return out


def places(elf):
    """[(address, register)] where a value is read that is about to change"""
    code, seen, bad, sizes = read(elf), set(), set(), {}
    order = sorted(code)
    for i, a in enumerate(order):
        if not code[a][0]:
            j = i + 1
            while j < len(order) and code[order[j]][0]:
                j += 1
            sizes[a] = order[i:j]
    calls = {v[4] for v in code.values() if v[1] == "callp"} | {order[0] + 8 * i for i in range(5)}
    todo = [(a, frozenset(), None) for a in calls if a in code]
    while todo:
        state = todo.pop()
        if state in seen or state[0] not in sizes:
            continue
        seen.add(state)
        a, late, away = state                                   # away: (where to, in how many cycles)
        packet = [code[v] for v in sizes[a]]
        if away is None:
            busy = {v for v, _ in late}
            bad |= {(sizes[a][i], v) for i, p in enumerate(packet) for v in p[3] if v in busy}
        cycles = max(p[5] for p in packet)
        late = {v: n for v, n in late}
        ways = [away]
        for p in packet:
            for v, n in p[2]:
                if n:
                    late[v] = n + 1
            if p[1] == "b":
                assert away is None, f"a branch in a branch's delay slots at {a:#x}"
                ways = [(p[4], 6)] + ([None] if p[6] else [])
        late = frozenset((v, n - cycles) for v, n in late.items() if n > cycles)
        for w in ways:
            if w and w[1] <= cycles:
                if w[0] is not None:
                    todo.append((w[0], late, None))
            else:
                todo.append((sizes[a][-1] + 4, late, w and (w[0], w[1] - cycles)))
    return sorted(bad), len(seen)


if __name__ == "__main__":
    bad, n = places(sys.argv[1])
    print(n, "states;", ", ".join(f"{a:#x} {r}" for a, r in bad) or "no such place")
    sys.exit(bool(bad))
