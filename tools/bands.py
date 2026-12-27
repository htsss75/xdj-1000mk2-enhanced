#!/usr/bin/env python3
"""Which byte of a 3-band waveform is which band? Asks the sound of real tracks.

  bands.py STICK [TRACKS]       a stick exported by rekordbox; only read. Needs ffmpeg

For each track, how well each byte of the PWV7 entries follows the sound in
low, middle and high frequencies (1 = perfectly). The published notes on the
format say mid, high, low; every track tried says low, mid, high.
"""
import glob
import os
import struct
import subprocess
import sys

import numpy as np

RATE, HOP = 44100, 294                          # 150 entries per second
BANDS = {"20-120 Hz": (20, 120), "200-800 Hz": (200, 800), "3-12 kHz": (3000, 12000)}


def sections(path):
    with open(path, "rb") as f:
        d = f.read()
    out, i = {}, struct.unpack_from(">I", d, 4)[0]
    while i + 12 <= len(d):
        head, size = struct.unpack_from(">2I", d, i + 4)
        out[d[i:i + 4]] = d[i + head:i + size]
        i += size
    return out


def loudness(path):
    """the peak level in each of BANDS, per entry, over the first four minutes"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", "240", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
    x = np.frombuffer(raw, "<i2").astype(np.float32)
    x = x[:len(x) // HOP * HOP]
    spectrum, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / RATE)
    return [abs(np.fft.irfft(np.where((f >= a) & (f < b), spectrum, 0), len(x))).reshape(-1, HOP).max(1) for a, b in BANDS.values()]


def main(stick, tracks=5):
    files, done = sorted(glob.glob(os.path.join(glob.escape(stick), "PIONEER", "USBANLZ", "*", "*", "ANLZ0000.2EX"))), 0
    for path in files[::max(1, len(files) // (4 * int(tracks)))]:
        s = sections(path)
        sound = stick + s[b"PPTH"].decode("utf-16-be").rstrip("\0")
        if b"PWV7" not in s or not os.path.exists(sound):
            continue
        data = np.frombuffer(s[b"PWV7"], np.uint8)
        data = data[:len(data) // 3 * 3].reshape(-1, 3).astype(float)
        level = loudness(sound)
        n = min(len(data), len(level[0]))
        print(f"track {done + 1}")
        for byte in range(3):
            fit = [max(np.corrcoef(np.roll(e[:n], d)[9:-9], data[9:n - 9, byte])[0, 1] for d in range(-8, 9, 2)) for e in level]
            print(f"  byte {byte}: {list(BANDS)[int(np.argmax(fit))]:10}", *(f"{v:5.2f}" for v in fit))
        done += 1
        if done == int(tracks):
            return
    sys.exit("not enough tracks with a .2EX file and their sound" if not done else 0)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
