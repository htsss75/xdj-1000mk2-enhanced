"""Our packed layout (deck/design.py), read and drawn again in Python.

A second implementation on purpose: the tests compare what the deck shows with
what this draws, so no reference pictures have to be kept in the repository.
"""
import struct

import numpy as np

LAMPS = {"quantize": 1, "slip": 2, "sync": 3, "mt": 4}
SOURCES = {"title": 1, "remain": 2, "ms": 3, "length": 4, "bpm": 5, "bpm10": 6, "tempo": 7,
           "range": 8, "player": 9, "track": 10, "playbpm": 11, "playbpm10": 12}


class Layout:
    def __init__(self, path):
        self.b = b = open(path, "rb").read()
        (magic, size, self.pic, fields, nf, self.fonts, self.nfonts, lamps, nl, *box, self.look, hits, nh) = struct.unpack_from("<9I8h3I", b)
        assert magic == 0x31304B44 and size == len(b)
        self.wave, self.over = tuple(box[:4]), tuple(box[4:])          # x0, y0, x1, y1
        self.fields = {}
        for i in range(nf):
            f = struct.unpack_from("<4B6hHH", b, fields + 20 * i)
            self.fields.setdefault(f[0], []).append(
                dict(font=f[1], align=f[2], x=f[4], y=f[5], box=f[6:10], col=f[10]))
        self.lamps = {}
        for i in range(nl):
            which, x, y, w, h, _, lit = struct.unpack_from("<6HI", b, lamps + 16 * i)
            self.lamps[which] = (x, y, w, h, np.frombuffer(b, "<u2", w * h, lit).reshape(h, w))
        self.hits = [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)]
        self.background = np.stack([self._row(y) for y in range(480)])

    def _row(self, y):
        o, out, x = self.pic + struct.unpack_from("<I", self.b, self.pic + 4 * y)[0], np.zeros(800, np.uint16), 0
        while x < 800:
            n, c = struct.unpack_from("<HH", self.b, o)
            out[x:x + n] = c
            x, o = x + n, o + 4
        return out

    def _glyph(self, font, ch):
        at = self.fonts + font * (4 + 96 * 8)
        bits, w, h, dx, dy, adv, _ = struct.unpack_from("<HBBbbBB", self.b, at + 4 + (ord(ch) - 32) * 8)
        return struct.unpack_from("<I", self.b, at)[0] + bits * 4, w, h, dx, dy, adv

    def text(self, source, s, n=0):
        """(box, picture) of the n-th field of this source showing s"""
        f = self.fields[SOURCES[source]][n]
        x0, y0, x1, y1 = f["box"]
        out = self.background[y0:y1, x0:x1].copy()
        width = sum(self._glyph(f["font"], c)[5] for c in s)
        room = x1 - f["x"]
        if source == "title" and width > room:
            dots, k, width = self._glyph(f["font"], "\x7f")[5], 0, 0
            while width + self._glyph(f["font"], s[k])[5] + dots <= room:
                width += self._glyph(f["font"], s[k])[5]
                k += 1
            s = s[:k] + "\x7f"
        x = f["x"] - (0, width // 2, width)[f["align"]]
        ink = np.zeros(out.shape, np.uint8)
        for c in s:
            bits, w, h, dx, dy, adv = self._glyph(f["font"], c)
            for p in range(w * h):
                byte = self.b[bits + (p >> 1)]
                xx, yy = x + dx + p % w - x0, f["y"] + dy + p // w - y0
                if 0 <= xx < x1 - x0 and 0 <= yy < y1 - y0:
                    ink[yy, xx] = max(ink[yy, xx], byte >> 4 if p & 1 else byte & 15)
            x += adv
        for yy, xx in zip(*ink.nonzero()):
            out[yy, xx] = mix(int(out[yy, xx]), f["col"], int(ink[yy, xx]))
        return f["box"], out

    def waveform(self, w):
        """the big waveform's box for this state of the player (see wave_state in test_wave.py)"""
        b, at = self.b, self.look
        v = struct.unpack_from("<20H", b, at)
        band, beat, bar, looped, step = v[:8], v[8], v[9], v[10], v[14 + w["zoom"]]
        *colour, rows, most = struct.unpack_from("<5H", b, at + 52)
        gain = [rows * g // 100 for g in w["gain"]]
        stored, cue, *memory = struct.unpack_from("<11H", b, at + 64)
        shapes = np.frombuffer(b, np.uint8, 1690, at + 88).reshape(10, 13, 13)
        out = np.zeros((196, 800), np.uint16)
        left = (w["pos"] << 8) // step - 400
        ticks = {}
        for ms, n in w["beats"]:
            c = (ms * 3 // 20 << 8) // step - left
            ticks[c] = ticks[c + 1] = bar if n == 1 else beat
        d = np.arange(98)
        for x in range(800):
            c = left + x
            i = c * step >> 8
            e = max((c + 1) * step >> 8, i + 1)
            if c < 0 or i >= w["length"]:
                continue
            flags = w["marks"][i][0]
            col = np.full(98, looped if flags & 8 else stored if flags & 16 else band[0], np.uint16)
            if x in ticks:
                col[80:90] = ticks[x]
            part = w["data"][i:e]
            if len(part):
                h = [min(int(m) * g >> 8, most) for m, g in zip(part.max(0), gain)] if w["kind"] == 7 else colour_heights(part, colour, most)
                index = (d < h[0]) * 1 + (d < h[1]) * 2 + (d < h[2]) * 4
                col = np.where(index, np.array(band, np.uint16)[index], col)
            out[:98, x], out[98:, x] = col[::-1], col
        for i in np.nonzero(w["marks"][:, 0] & ~np.uint32(0x18))[0]:
            flags, kind, colour = map(int, w["marks"][i])
            x = (int(i) << 8) // step - left - 6
            if flags & 2:
                stamp(out, shapes[8], x, 6, 0xFFFF)
            elif kind & 3:
                letter = max(k for k, f in enumerate((0x20, 0x40, 0x80, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000)) if flags & f)
                rgb = [colour >> s & 255 for s in (24, 16, 8)]
                stamp(out, shapes[letter], x, 6, rgb[0] >> 3 << 11 | rgb[1] >> 2 << 5 | rgb[2] >> 3 if colour & 255 == 9
                      else 0x07E0 if kind & 1 else 0xFB80)
            elif flags & 1:
                stamp(out, shapes[8], x, 6, memory[colour if colour < 9 else 0])
            if flags & 4:
                stamp(out, shapes[9], x, 188, cue)
        out[:, 398:402] = [0, 0xFFFF, 0xFFFF, 0]
        return out

    def still(self):
        """mask of the pixels nothing live is drawn on"""
        m = np.ones((480, 800), bool)
        for x0, y0, x1, y1 in [self.wave, self.over] + [f["box"] for v in self.fields.values() for f in v]:
            m[y0:y1, x0:x1] = False
        for x, y, w, h, _ in self.lamps.values():
            m[y:y + h, x:x + w] = False
        return m


def colour_heights(part, rows, most):
    """a colour waveform (RRRGGGBB BHHHHH00): the highest entry, its colours taken as low, mid, high"""
    v = max((int(a) << 8 | int(b) for a, b in part), key=lambda v: v & 0x7C)
    rgb = [v >> 13 & 7, v >> 10 & 7, v >> 7 & 7]
    bright = (v >> 2 & 31) * (0, 256, 128, 85, 64, 51, 43, 37)[max(rgb)]
    return [min((bright * c >> 4) * r >> 12, most) for c, r in zip(rgb, rows)]


def stamp(out, shape, x0, y0, colour):
    for (j, i), m in np.ndenumerate(shape):
        if m and 0 <= x0 + i < out.shape[1] and y0 + j < out.shape[0]:
            out[y0 + j, x0 + i] = mix(mix(int(out[y0 + j, x0 + i]), colour, int(m) >> 4), 0, int(m) & 15)


def mix(bg, fg, a):
    if a == 15:
        return fg
    b, f = (bg | bg << 16) & 0x07E0F81F, (fg | fg << 16) & 0x07E0F81F
    a = (a * 32 + 7) // 15
    b = (b + ((((f - b) * a) & 0xFFFFFFFF) >> 5)) & 0x07E0F81F
    return (b | b >> 16) & 0xFFFF
