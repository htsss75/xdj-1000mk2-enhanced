#!/usr/bin/env python3
"""Is the firmware's heap whole? Walks it from piece to piece in the player that runs, and adds up. One place with two owners, or
somebody who wrote past the end of theirs, shows here long before the player stops for it."""
import struct
import time

import deck

HEAP, LOCKS = 0x0C3697C0, 0x0CFCCDC8            # the heap; where the RTOS has its locks, by number
USED, ASIDE = 0x48454150, 0x4C415445            # the last word of a piece somebody has; of one that waits to be given back, see deck/heap.c


def monitor(line):
    q = deck.Qmp()
    try:
        q(line)
    finally:
        q.close()


def walk():
    """{pieces: that somebody has, aside: how many of them wait, mistakes: refused by the firmware}; damaged: where, if it is"""
    for _ in range(100):
        monitor("stop")
        try:
            start, _, first, size, left, used, _, mistakes, lock = deck.peek(HEAP, 9)
            busy = deck.dump(deck.peek(LOCKS + 4 * lock)[0] + 10, 1)[0]
            a = None if busy else struct.unpack(f"<{size // 4}I", deck.dump(start, size))
        finally:
            monitor("cont")
        if a:
            break
        time.sleep(.05)                         # somebody is changing it right now
    else:
        return {"damaged": "its lock is never given back"}
    at = free = pieces = aside = 0
    first = (first & 0x1FFFFFFF) - start
    while at < size - 8:
        if at == first:
            n, first = a[at // 4 + 1], (a[at // 4] & 0x1FFFFFFF) - start
            free += n
            right = n >= 8 and n % 4 == 0 and first > at
        else:
            n = a[at // 4]
            right = 12 <= n <= size - at and n % 4 == 0 and a[(at + n) // 4 - 1] in (USED, ASIDE) and not at < first < at + n
            pieces, aside = pieces + 1, aside + (right and a[(at + n) // 4 - 1] == ASIDE)
        if not right:
            return {"damaged": hex(start + at)}
        at += n
    if (pieces, free) != (used, left):
        return {"damaged": f"{pieces} pieces and {free} bytes, but it says {used} and {left}"}
    return {"pieces": pieces, "aside": aside, "mistakes": mistakes}


if __name__ == "__main__":
    print(walk())
