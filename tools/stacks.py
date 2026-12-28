#!/usr/bin/env python3
"""How much of its stack has each of the firmware's tasks used since power-on?

  stacks.py [ALL]        the running emulated deck: the ten that came closest to the end, or all of them

The firmware fills a task's stack with one letter before the task starts, and puts "StackCheckArea" and 256 zeros at its
far end. It keeps a list of these places and looks after the mark, but only shows it when one is gone. The lowest byte that
is not as it was filled is how deep the task has ever been, interrupts included.
"""
import struct
import sys

import deck

COUNT, LIST, TASKS = 0x0D737D40, 0x0D737DEC, 0x0CFCC3BC     # list: {place, task, name[24], mark lost}; tasks: -> what is known of each
MARK = b"StackCheckArea\0"


def stacks(d=deck):
    """[(bytes never used, size, name, mark lost)], the closest to the end first"""
    n = d.peek(COUNT)[0]
    out, rows = [], d.dump(LIST, 36 * n)
    for i in range(n):
        place, task, name, lost = struct.unpack_from("<2I24sI", rows, 36 * i)
        made = d.peek(d.peek(TASKS + 4 * task)[0] + 24)[0]              # {0, 0, function, priority, size, place, name}
        size = d.peek((made & 0x1FFFFFFF) + 16)[0]
        mem = d.dump(place, size)
        kept = mem.startswith(MARK) and not any(mem[len(MARK):256])
        free = len(MARK) + 256
        while free < size and mem[free] == task & 255:
            free += 1
        if not kept or free < 280:                                      # into the zeros: where they end
            free = next((j for j in range(len(MARK), size) if mem[j]), size) if mem.startswith(MARK) else 0
        out.append((free, size, name.split(b"\0")[0].decode("ascii", "replace"), bool(lost)))
    return sorted(out)


if __name__ == "__main__":
    for free, size, name, lost in stacks()[:None if len(sys.argv) > 1 else 10]:
        print(f"{name:24} {size - free:6} of {size:6} used, {free:6} never{'   ITS END IS LOST' if lost or not free else ''}")
