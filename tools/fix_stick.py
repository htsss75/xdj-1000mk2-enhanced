#!/usr/bin/env python3
"""Put the 3-band entries of the emulator's test stick in rekordbox's order.

  fix_stick.py [IMAGE]      once per image; a second run changes nothing

rekordbox writes every PWV6 / PWV7 entry as mid, high, low. baken, which makes
the emulator's sticks, writes low, mid, high: a kick drum alone comes out as
"high". Colours tuned on such a stick would be wrong on real ones.

The saved points of the emulator belong to one image: after this, start the
deck once with `deck.py start` and give it a minute.
"""
import hashlib
import os
import struct
import sys

import deck

IMAGE = os.path.join(deck.EMU, "extract", "usbmedia3.img")


def main(path=IMAGE):
    note = path + ".bands"
    d = bytearray(open(path, "rb").read())
    if os.path.exists(note) and open(note).read().strip() == hashlib.sha256(d).hexdigest():
        return print("already in rekordbox's order")
    done = 0
    for tag, head in ((b"PWV7", 24), (b"PWV6", 20)):
        i = d.find(tag)
        while i >= 0:
            hl, size, entry = struct.unpack_from(">3I", d, i + 4)
            if hl == head and entry == 3 and hl < size < 1 << 24:
                a, b = i + hl, i + hl + (size - hl) // 3 * 3
                low, mid, high = d[a:b:3], d[a + 1:b:3], d[a + 2:b:3]
                d[a:b:3], d[a + 1:b:3], d[a + 2:b:3] = mid, high, low
                done += 1
            i = d.find(tag, i + 4)
    assert done, "no 3-band sections in this image"
    with open(path, "wb") as f:
        f.write(d)
    with open(note, "w") as f:
        f.write(hashlib.sha256(d).hexdigest() + "\n")
    print(done, "sections put in order")


if __name__ == "__main__":
    main(*sys.argv[1:])
