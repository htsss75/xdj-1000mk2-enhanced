#!/usr/bin/env python3
"""Make a few synthetic, tagged club tracks for the emulated USB stick.

usage: make_test_tracks.py OUT_DIR     (needs numpy, and ffmpeg on PATH)

Nothing here is copyrighted music: kick, hats, bass and a pad, arranged in
intro / build / drop / break sections so overviews have a readable shape.
"""
import os
import subprocess
import sys

import numpy as np

SR = 44100
TRACKS = [  # title, artist, album, genre, bpm, key, root Hz, bars
    ("Midnight Drive", "Test Artist One", "Lab Tests", "House", 128, "F#m", 46.25, 96),
    ("Glass Harbour", "Test Artist Two", "Lab Tests", "Techno", 134, "Am", 55.00, 96),
    ("Slow Burner With A Rather Long Title", "Test Artist Three", "Second Lab", "Deep House", 122, "Cm", 65.41, 88),
    ("Night Bus", "Test Artist One", "Second Lab", "Breaks", 140, "Gm", 49.00, 96),
]


def synth(bpm, root, bars, seed):
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    n = int(bars * 4 * beat * SR) + SR
    out = np.zeros(n, np.float32)
    t = np.arange(int(0.30 * SR)) / SR
    kick = np.sin(2 * np.pi * (45 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 11)
    th = np.arange(int(0.06 * SR)) / SR
    hat = np.diff(rng.standard_normal(th.size + 1)) * np.exp(-th * 70) * 0.5
    tb = np.arange(int(beat / 2 * SR)) / SR
    bass = np.tanh(2.5 * np.sin(2 * np.pi * root * tb)) * np.exp(-tb * 5)
    clap = rng.standard_normal(int(0.12 * SR)) * np.exp(-np.arange(int(0.12 * SR)) / SR * 32) * 0.45

    def add(s, at, g):
        i = int(at * SR)
        out[i:i + s.size] += (s * g)[:max(0, n - i)]

    for b in range(bars * 4):
        bar, at, part = b // 4, b * beat, b / (bars * 4)
        intro, brk = part < .12 or part > .9, .45 < part < .58
        if not brk:
            add(kick, at, .85)
        if part > .06 and not brk:
            add(hat, at + beat / 2, .5)
        if not intro and not brk:
            add(bass, at + beat / 2, .42)
            if b % 2:
                add(clap, at, .5)
        if brk or .3 < part < .45:
            tp = np.arange(int(beat * SR)) / SR
            f = root * 4 * (1, 1.19, 1.5, 1.19)[bar % 4]
            add(sum(np.sin(2 * np.pi * f * k * tp) for k in (1, 1.5, 2)) * np.hanning(tp.size), at, .13)
    return np.clip(out / max(1e-6, np.abs(out).max()) * .9, -1, 1)


def main(dst):
    os.makedirs(dst, exist_ok=True)
    for i, (title, artist, album, genre, bpm, key, root, bars) in enumerate(TRACKS):
        pcm = (synth(bpm, root, bars, i) * 32767).astype("<i2")
        path = os.path.join(dst, title + ".mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                        "-ac", "2", "-b:a", "192k", "-id3v2_version", "3"]
                       + [x for k, v in dict(title=title, artist=artist, album=album, genre=genre, TBPM=bpm,
                                             TKEY=key, track=i + 1).items() for x in ("-metadata", f"{k}={v}")]
                       + [path], input=pcm.tobytes(), check=True)
        print(f"{path}  {len(pcm) / SR:.0f} s  {bpm} BPM  {key}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
