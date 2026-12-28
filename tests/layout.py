"""Our packed layout (deck/design.py), read and drawn again in Python.

A second implementation on purpose: the tests compare what the deck shows with
what this draws, so no reference pictures have to be kept in the repository.
"""
import struct

import numpy as np

BOTTOM = (60, 399, 800, 480)                    # the black box the overview is in: x0, y0, x1, y1
OVER, OVER_WIDTH = 68, 724                      # the track in it: first column, columns
MESSAGE = 166, 694                              # and the firmware's messages, such as EMERGENCY LOOP
ORANGE = 0xF425
SOON = 0xE9C6                                   # red: the last four bars, the last 30 seconds
EYE = 378, 42
KEY, KEY_SYNC, KEY_DOWN, KEY_ZERO, KEY_UP = (278, 42), (38, 323), (91, 323), (132, 323), (172, 323)     # the key, and the buttons it opens
STEM = [*range(59, 107), 110, 111, 112, 309, 310, 311], slice(399, 401)     # the middle line above and under the waveform
LAMPS = {"quantize": 1, "slip": 2, "sync": 3, "mt": 4, "autocue": 5, "looping": 6, "master": 7, "autohot": 8, "autohot on": 9,
         "master is 1": 10, "master is 2": 11, "master is 3": 12, "master is 4": 13, "master is mixer": 14, "master is rekordbox": 15,
         "master beat 1": 16, "master beat 2": 17, "master beat 3": 18, "master beat 4": 19,
         "beat 1": 20, "beat 2": 21, "beat 3": 22, "beat 4": 23, "beat 2, master": 24, "beat 3, master": 25, "beat 4, master": 26,
         "grid": 27, "with key": 28, "over link": 29, "time played": 30, "title hidden": 31, "shows 1": 32, "shows 2": 33, "shows 3": 34, "shows 4": 35,
         "keys": 36, "key sync none": 37, "key sync off": 38, "key sync on": 39, "pads": 44, "choosing": 45, "tagged": 46}
PADS = {"hot": 1, "loop": 2, "jump": 3, "hot cue": 4, "delete": 5, "as drawn": 6}      # what a pad is
SMALL_STEM = [*range(59, 107), 110, 111, 112, 185, 186, 187], slice(399, 401)      # that line with the pads up
SOURCES = {"title": 1, "remain": 2, "ms": 3, "length": 4, "bpm": 5, "bpm10": 6, "tempo": 7,
           "range": 8, "player": 9, "track": 10, "playbpm": 11, "playbpm10": 12, "loop": 13,
           "bars": 14, "masterbars": 15, "barslabel": 16, "masterlabel": 17, "key": 18, "source": 19, "beatvalue": 20, "slider": 21, "apart": 22, "shift": 23}
CARD = {"number": 40, "title": 41, "artist": 42, "bpm": 43, "bpm10": 44, "key": 45, "nobody": 46}       # the values of a card
CARD_LAMPS = {"plays": 40, "stands": 41, "master": 42, "sync": 43}
CARD_COVER = 54, 58                                                                                       # its cover, w and h
SETTINGS = {"time": 1, "autocue": 2, "key": 3, "lock": 4, "hotload": 5, "hotcolour": 6, "quantize": 7, "slipflash": 8, "light": 9, "wave": 10, "phase": 11, "vinyl": 12}
BLUE, RGB, SPLIT, BANDS = 1, 2, 5, 7            # what a waveform is drawn from: PWV3, PWV5, PWV5 as bands, PWV7
# the firmware's own shades: the waveform's, and those of the back and the front of its overview
BLUES = (0x09F1, 0x0AF7, 0x037F, 0x0D5E, 0x55BE, 0x757F, 0x757F, 0xCF3F)
BACKS = (0x0A4E, 0x0B11, 0x0377, 0x0C55, 0x5C95, 0x6C97, 0x6C97, 0x9D77)
FRONTS = (0x1313, 0x1417, 0x0C9F, 0x15DD, 0x7E1C, 0x961F, 0x961F, 0xD75F)
# the buttons at the top
BROWSE, TAG_LIST, INFO, MENU, PERFORM, LINK, REKORDBOX, SHORTCUT = [(x, 26) for x in (421, 474, 523, 572, 629, 684, 736, 779)]


class Layout:
    def __init__(self, path):
        self.b = b = open(path, "rb").read()
        magic, size, self.pic, fields, nf, self.fonts, self.nfonts, lamps, nl = struct.unpack_from("<9I", b)
        *box, self.look, hits, nh, page = struct.unpack_from("<8h4I", b, 36)
        assert magic == 0x31304B44 and size == len(b)
        self.colours = struct.unpack_from("<256H", b, struct.unpack_from("<I", b, 96)[0])
        self.wave, self.over = tuple(box[:4]), tuple(box[4:])          # x0, y0, x1, y1
        self.mate = struct.unpack_from("<4h", b, 68)
        self.fields, self.lamps = self._fields(fields, nf), self._lamps(lamps, nl)
        self.hits = [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)]
        self.background = np.stack([self._row(self.pic, y) for y in range(480)])
        pic, _, self.rows, n, _, _ = struct.unpack_from("<2I4H", b, page)
        self.sheet = np.stack([self._row(pic, y) for y in range(self.rows)])
        self.choices = [struct.unpack_from("<4B4H", b, page + 272 + 12 * i) for i in range(n)]
        info, cards, *pads, _ = struct.unpack_from("<6I", b, 76)       # the page about the other players; those of pads
        self.info = np.stack([self._row(struct.unpack_from("<I", b, info)[0], y) for y in range(self.rows)])
        self.card_top, self.card_high, *self.card_art, self.card_pitch, nf, nl, _, fields, lamps = struct.unpack_from("<4h4H2I", b, cards)
        self.card_fields, self.card_lamps = self._fields(fields, nf), self._lamps(lamps, nl)
        self.pads = {}
        for number, at in zip((3, 4, 5), pads):
            pic, hits, end, _, nh, self.pads_top = struct.unpack_from("<2I4H", b, at)
            assert end == self.rows
            self.pads[number] = (np.stack([self._row(pic, y) for y in range(end)]), [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)])

    def _fields(self, at, n):
        out = {}
        for i in range(n):
            f = struct.unpack_from("<4B6hHH", self.b, at + 20 * i)
            out.setdefault(f[0], []).append(dict(font=f[1], align=f[2], x=f[4], y=f[5], box=f[6:10], col=f[10]))
        return out

    def _lamps(self, at, n):
        out = {}
        for i in range(n):
            which, x, y, w, h, _, lit = struct.unpack_from("<6HI", self.b, at + 16 * i)
            seen, flat = 0, np.zeros(w * h, np.uint16)
            while seen < w * h:
                many, colour = struct.unpack_from("<HH", self.b, lit)
                flat[seen:seen + many] = colour
                seen, lit = seen + many, lit + 4
            assert seen == w * h
            out[which] = (x, y, w, h, flat.reshape(h, w))
        return out

    def _row(self, pic, y):
        o, out, x = pic + struct.unpack_from("<I", self.b, pic + 4 * y)[0], np.zeros(800, np.uint16), 0
        while x < 800:
            n, c = self.b[o:o + 2]
            out[x:x + n] = self.colours[c]
            x, o = x + n, o + 2
        return out

    def _glyph(self, font, ch):
        at = self.fonts + font * (4 + 96 * 8)
        bits, w, h, dx, dy, adv, _ = struct.unpack_from("<HBBbbBB", self.b, at + 4 + (ord(ch) - 32) * 8)
        return struct.unpack_from("<I", self.b, at)[0] + bits * 4, w, h, dx, dy, adv

    def text(self, source, s, n=0, colour=None):
        """(box, picture) of the n-th field of this source showing s"""
        f = self.fields[SOURCES[source]][n]
        return f["box"], self._write(f, s, self.background, colour, source == "title")

    def _write(self, f, s, over, colour=None, cut=False):
        """the field's box out of this picture with the text in it. cut: too long, it ends in three dots"""
        x0, y0, x1, y1 = f["box"]
        out = over[y0:y1, x0:x1].copy()
        width = sum(self._glyph(f["font"], c)[5] for c in s)
        room = x1 - f["x"]
        if cut and width > room:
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
            out[yy, xx] = mix(int(out[yy, xx]), colour or f["col"], int(ink[yy, xx]))
        return out

    def link_info(self, players):
        """the page about the other players, for these: dicts of number, title (None: no track), artist, bpm (x10, None), key, plays, master, sync.
        Without covers: where those are, see card_cover()"""
        out = self.info.copy()
        out[self.card_top + len(players) * self.card_pitch:] = 0
        if not players:
            f = self.card_fields[CARD["nobody"]][0]
            x0, y0, x1, y1 = f["box"]
            out[y0:y1, x0:x1] = self._write(f, "No other player is linked", out)
        for i, p in enumerate(players):
            there, bpm = p["title"] is not None, p["bpm"]
            for name, s in (("number", str(p["number"])), ("title", p["title"] if there else "No track"), ("artist", p["artist"] if there else ""),
                            ("bpm", "---" if bpm is None else str(bpm // 10)), ("bpm10", "" if bpm is None else f".{bpm % 10}"),
                            ("key", p["key"] if there else "")):
                f = self.card_fields[CARD[name]][0]
                x0, y0, x1, y1 = f["box"]
                out[y0 + i * self.card_pitch:y1 + i * self.card_pitch, x0:x1] = self._write(
                    f, s, self.info, None if there or name != "title" else 0x632C, name in ("title", "artist"))
            for name, on in (("plays", p["plays"]), ("stands", there and not p["plays"]), ("master", p["master"]), ("sync", p["sync"])):
                x, y, w, h, lit = self.card_lamps[CARD_LAMPS[name]]
                if on:
                    out[y + i * self.card_pitch:y + h + i * self.card_pitch, x:x + w] = lit
        return out

    def card_cover(self, i):
        x, y = self.card_art[0], self.card_art[1] + i * self.card_pitch
        return slice(y, y + CARD_COVER[1]), slice(x, x + CARD_COVER[0])

    def page(self, values):
        """the page of settings, the upper part of the screen, with these {setting: value}"""
        out, blue, fill = self.sheet.copy(), (26, 117, 240), 50
        for setting, value, upto, under, x, y, w, h in self.choices:
            now = values[setting]
            if now != value and not (upto and now > value):
                continue
            old = out[y:y + h, x:x + w].copy()
            grey = (old >> 5 & 63) * 255 / 63
            part, ink = np.clip((grey - 24 * under) / (fill - 24 * under), 0, 1)[..., None], np.clip((grey - fill) / (255 - fill), 0, 1)[..., None]
            new = packed((24 * under * (1 - part) + np.array(blue) * part) * (1 - ink) + 255 * ink)
            small = (old >> 11 != old & 31) | (grey < 24 * under - 2)       # the small pictures' colours and black edges stay
            out[y:y + h, x:x + w] = np.where(small, old, new)
        return out

    def spot(self, setting, value):
        """where to touch to choose this"""
        return next((x + w // 2, y + h // 2) for s, v, _, _, x, y, w, h in self.choices if (s, v) == (SETTINGS[setting], value))

    def lamp(self, name):
        """(its place, how it looks lit, which of its pixels no value stands on)"""
        x, y, w, h, lit = self.lamps[LAMPS[name]]
        free = np.ones((480, 800), bool)
        for x0, y0, x1, y1 in [f["box"] for v in self.fields.values() for f in v]:
            free[y0:y1, x0:x1] = False
        place = slice(y, y + h), slice(x, x + w)
        return place, lit, free[place]

    def body(self, w, part, rows, shrink=lambda h: h):
        """these entries in one column of the big waveform, from the middle line outwards: the colour of each row, 0 where there is none"""
        band = struct.unpack_from("<8H", self.b, self.look)
        *colour, high, most = struct.unpack_from("<5H", self.b, self.look + 52)
        d = np.arange(rows)
        if not len(part):
            return np.zeros(rows, np.uint16)
        if w["kind"] in (RGB, BLUE):
            h, one = one_colour(part, w["kind"])
            return np.where(d < shrink(h * most // 31), one, 0).astype(np.uint16)
        h = [min(int(m) * (high * g // 100) >> 8, most) for m, g in zip(part.max(0), w["gain"])] if w["kind"] == 7 else colour_heights(part, colour, most)
        return np.array(band, np.uint16)[sum((d < shrink(v)) << k for k, v in enumerate(h))]

    def strip(self, w, more=0):
        """another player's waveform above ours: its state is like that for waveform(). With more, so many columns more on both sides"""
        v = struct.unpack_from("<20H", self.b, self.look)
        beat, bar, step = v[8], v[9], v[14 + w["zoom"]]
        first = (w["pos"] << 8) // step - 400 + self.mate[0] - more
        out = np.zeros((48, 800 - self.mate[0] + 2 * more), np.uint16)
        for x in range(out.shape[1]):
            c = first + x
            i, e = c * step >> 8, (c + 1) * step >> 8
            if c >= 0 and i < len(w["data"]):
                half = self.body(w, w["data"][i:max(e, i + 1)], 17, lambda h: (h * 13 + 32) >> 6)
                out[7:24, x], out[24:41, x] = half[::-1], half
        for ms, n in w["beats"]:
            c = (ms * 3 // 20 << 8) // step - first
            for x in (c, c + 1):
                if 0 <= x < out.shape[1]:
                    out[:6, x] = out[42:, x] = bar if n == 1 else beat
        return out

    def lines(self, w, ours):
        """the beats of another player and ours as lines, for the places of both"""
        v, colours = struct.unpack_from("<20H", self.b, self.look), struct.unpack_from("<2H", self.b, self.look + 86)
        step, out = v[14 + w["zoom"]], np.zeros((48, 800 - self.mate[0]), np.uint16)
        for s, colour, rows in ((w, colours[0], range(22, -1, -1)), (ours, colours[1], range(25, 48))):
            for ms, n in s["beats"]:
                c = (ms * 3 // 20 << 8) // step - (s["pos"] << 8) // step + 400 - self.mate[0]
                for x in (c, c + 1):
                    if 0 <= x < out.shape[1]:
                        out[list(rows)[:20 if n == 1 else 10], x] = colour
        return out

    def pad(self, what, index=0):
        """where to touch this pad, or this button on the page of pads"""
        area = next(h[:4] for page in self.pads.values() for h in page[1] if h[11] == 8 and h[12:] == (PADS[what], index))
        return (area[0] + area[2]) // 2, (area[1] + area[3]) // 2

    def perform(self, page, hots, loop=None, mode=0, pressed=None):
        """the rows with the pads. hots: {1..8: RGB, or None for one that can be called}; loop: the firmware's number of the running
        loop; mode: 1 DELETE, 2 CALL; pressed: (what, index)"""
        out = self.sheet_of_pads(page).copy()
        amber, red, frame = 0xBAC2, 0xC0E3, 0xDF1B
        for *_, x0, y0, x1, y1, _, _, wide, kind, what, index in self.pads[page][1]:
            if kind != 8:
                continue
            own, top, fill, ink = 12, 63, None, 0xFFFF              # greys: the pad's own, its letters'
            if what == PADS["hot"]:
                top, ink = 37, 0x94B2
                if index in hots and hots[index] is None:
                    ink = ORANGE
                    fill = 0x3186
                elif index in hots:
                    r, g, b = hots[index]
                    fill, ink = opaque(r >> 3 << 11 | g >> 2 << 5 | b >> 3), 0
            elif what == PADS["loop"]:
                own, fill = 6, amber if wide == loop else None
            elif what == PADS["hot cue"]:
                own = 0
                if mode != 1:
                    fill, ink = ORANGE if mode else frame, 0
            elif what == PADS["delete"]:
                own, fill = 0, red if mode == 1 else None
            if pressed == (what, index):
                fill = mix({0: 0, 6: 0x18C3, 12: 0x3186}[own] if fill is None else fill, 0xFFFF, 4)
            if fill is None:
                continue
            part = out[y0:y1, x0:x1]
            for j, i in np.ndindex(part.shape):
                c = int(part[j, i])
                if c >> 11 == c & 31:
                    g = c >> 5 & 63
                    part[j, i] = mix(0, fill, g * 15 // own) if g < own else mix(fill, ink, 15 if g >= top else (g - own) * 15 // (top - own))
        return out[self.pads_top:]

    def sheet_of_pads(self, page):
        return self.pads[page][0]

    def waveform(self, w, tall=196):
        """the big waveform's box for this state of the player (see wave_state in test_wave.py). tall: 72 over the pads"""
        b, at = self.b, self.look
        v = struct.unpack_from("<20H", b, at)
        band, beat, bar, looped, step = v[:8], v[8], v[9], v[10], v[14 + w["zoom"]]
        stored, cue, *memory = struct.unpack_from("<11H", b, at + 64)
        shapes = np.frombuffer(b, np.uint8, 1690, at + 92).reshape(10, 13, 13)
        small, mid = tall < 196, tall // 2
        out = np.zeros((tall, 800), np.uint16)
        left = (w["pos"] << 8) // step - 400
        ticks = {}
        for ms, n in w["beats"]:
            c = (ms * 3 // 20 << 8) // step - left
            ticks[c] = ticks[c + 1] = bar if n == 1 else beat
        for x in range(800):
            c = left + x
            i = c * step >> 8
            e = max((c + 1) * step >> 8, i + 1)
            if c < 0 or i >= w["length"]:
                continue
            flags = w["marks"][i][0]
            col = np.full(mid, looped if flags & 8 else stored if flags & 16 else band[0], np.uint16)
            if x in ticks:
                col[slice(31, 36) if small else slice(80, 90)] = ticks[x]
            body = self.body(w, w["data"][i:e], mid, (lambda h: h * 100 >> 8) if small else (lambda h: h))
            col = np.where(body, body, col)
            out[:mid, x], out[mid:, x] = col[::-1], col
        for i in np.nonzero(w["marks"][:, 0] & ~np.uint32(0x18))[0]:
            letter, colour, point, cued = mark(w["marks"][i], memory)
            x = (int(i) << 8) // step - left - 6
            if point is not None and letter is None:
                stamp(out, shapes[8], x, 1 if small else 6, point)
            elif point is not None:
                edged(out, tip(shapes[8]), x, 9 if small else 14, point, 1)
            if letter is not None:
                stamp(out, shapes[letter], x, 1 if small else 6, colour)
            if cued:
                stamp(out, shapes[9], x, tall - 8, cue)
        out[:, 398:402] = [0, w["head"], w["head"], 0]
        return out

    def overview(self, w):
        """the black box under the screen, BOTTOM, for this state of the player"""
        b, at = self.b, self.look
        v = struct.unpack_from("<20H", b, at)
        beat, colours, weight = v[8], v[11:14], struct.unpack_from("<6H", b, at + 40)[0 if len(w["small"][0]) == 3 else 3:][:3]
        cue, *memory = struct.unpack_from("<10H", b, at + 66)
        shapes = np.frombuffer(b, np.uint8, 1690, at + 92).reshape(10, 13, 13)
        x0, y0, x1, _ = self.over
        width, n, length = x1 - x0, len(w["small"]), w["length"]
        table = w["kind"] in (RGB, BLUE)
        tops = None if table else np.cumsum(w["small"][:, -3:].astype(int) * weight, 1)
        head = min(w["pos"], length - 1) * width // length
        out = np.zeros((80, width), np.uint16)
        for x in range(width):
            i, e = x * n // width, max((x + 1) * n // width, x * n // width + 1)
            if table:                                                               # the firmware's own: 40 high at most
                back, front, bits = map(int, w["small"][i])
                front = opaque(front)
                if w["kind"] == BLUE:
                    back, front = BACKS[bits >> 1 & 7], FRONTS[bits >> 1 & 7]
                high = (bits >> 10) * 46 // 40
                low = min((bits >> 4 & 63) * 46 // 40, high)
                col = np.array([front] * low + [back] * (high - low), np.uint16)
            else:
                low, mid, high = max(tops[i:e][::-1], key=lambda t: t[2]) >> 8     # the last of the highest
                col = np.array([colours[0]] * low + [colours[1]] * (mid - low) + [colours[2]] * (high - mid), np.uint16)[:46]
            if x < head:                                                            # played: half as bright
                r, g, l = col >> 11, col >> 5 & 63, col & 31
                col = r // 2 << 11 | g // 2 << 5 | l // 2
            out[60 - len(col):60, x] = col[::-1]
            out[62:65, x] = beat if x < head else w.get("bar", 0xFFFF)
        minute = [min(x for x in range(width) if x * length // width >= m) for m in range(0, (width - 1) * length // width + 1, 9000)]
        out[67:73, minute] = 0xFFFF
        box = BOTTOM
        whole = np.zeros((box[3] - box[1], box[2] - box[0]), np.uint16)
        dy, dx = y0 - box[1], x0 - box[0]
        whole[dy:dy + 80, dx:dx + width] = out
        whole[dy + 14:dy + 65, dx + head - 1:dx + head + 3] = [0, w["head"], w["head"], 0]
        if w.get("needle") is not None:                                             # where a finger would jump to
            whole[dy + 14:dy + 65, dx + w["needle"] - 1:dx + w["needle"] + 3] = [0, 0x07E0, 0x07E0, 0]
        letters, others = [], []
        for i in np.nonzero(w["marks"][:, 0] & ~np.uint32(0x18))[0]:
            letter, colour, point, cued = mark(w["marks"][i], memory)
            x = int(i) * width // length + dx - 6
            if letter is not None:
                letters.append((x, letter, colour))
            if point is not None:
                others.append((x, 8, point))
            if cued:
                others.append((x, 9, cue))
        for x, shape, colour in others:
            if shape == 9:
                edged(whole, shapes[9], x, dy + 67, colour, -1)
            elif any(abs(x - at) < 8 for at, *_ in letters):
                edged(whole, tip(shapes[8]), x, dy + 9, colour, 1)
            else:
                stamp(whole, shapes[8], x, dy + 1, colour)
        for x, shape, colour in letters:
            stamp(whole, shapes[shape], x, dy + 1, colour)
        return whole

    def still(self):
        """mask of the pixels nothing live is drawn on"""
        m = np.ones((480, 800), bool)
        m[STEM[0], STEM[1]] = False
        for x0, y0, x1, y1 in [self.wave, BOTTOM] + [f["box"] for v in self.fields.values() for f in v]:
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


def one_colour(part, kind):
    """the highest of these entries: (0..31, its colour)"""
    if not len(part):
        return 0, 0
    if kind == BLUE:                                        # PWV3: height in 5 bits, shade in 3
        v = max(map(int, part[:, 0]), key=lambda v: v & 31)
        return v & 31, BLUES[v >> 5]
    v = max((int(a) << 8 | int(b) for a, b in part), key=lambda v: v & 0x7C)
    r, g, b = v >> 13, v >> 10 & 7, v >> 7 & 7              # low, mid, high
    return v >> 2 & 31, opaque(round(r * 31 / 7) << 11 | 9 * g << 5 | round(b * 31 / 7))


def opaque(c):
    """where the player finds this magenta it shows what is under our picture"""
    return 0xF83F if c == 0xF81F else c


def mark(entry, memory):
    """an entry of the firmware's table: hot cue or None, its colour, colour of a memory point or None, cue point?"""
    flags, kind, colour = map(int, entry)
    letter = [k for k, f in enumerate((0x20, 0x40, 0x80, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000)) if flags & f and kind & 3]
    rgb = [colour >> s & 255 for s in (24, 16, 8)]
    return (letter[-1] if letter else None,
            opaque(rgb[0] >> 3 << 11 | rgb[1] >> 2 << 5 | rgb[2] >> 3) if colour & 255 == 9 else 0x07E0 if kind & 1 else 0xFB80,
            0xFFFF if flags & 2 else memory[colour if colour < 9 else 0] if flags & 1 else None,
            bool(flags & 4))


def tip(shape):
    """what shows of a memory point that hangs under a letter"""
    shape = shape.copy()
    shape[:5] = 0
    return shape


def edged(out, shape, x, y, colour, down):
    for dx, dy in ((-1, 0), (1, 0), (0, down)):
        stamp(out, shape, x + dx, y + dy, 0)
    stamp(out, shape, x, y, colour)


def stamp(out, shape, x0, y0, colour):
    for (j, i), m in np.ndenumerate(shape):
        if m and 0 <= x0 + i < out.shape[1] and y0 + j < out.shape[0]:
            out[y0 + j, x0 + i] = mix(mix(int(out[y0 + j, x0 + i]), colour, int(m) >> 4), 0, int(m) & 15)


def packed(rgb):
    """RGB565"""
    r, g, b = np.moveaxis(np.round(rgb).astype(np.uint16), -1, 0)
    return r >> 3 << 11 | g >> 2 << 5 | b >> 3


def near(a, b):
    """the same colours, but for one step of each part"""
    return all((np.abs((a >> s & m).astype(int) - (b >> s & m).astype(int)) <= 1).all() for s, m in ((11, 31), (5, 63), (0, 31)))


def mix(bg, fg, a):
    if a == 15:
        return fg
    b, f = (bg | bg << 16) & 0x07E0F81F, (fg | fg << 16) & 0x07E0F81F
    a = (a * 32 + 7) // 15
    b = (b + ((((f - b) * a) & 0xFFFFFFFF) >> 5)) & 0x07E0F81F
    return (b | b >> 16) & 0xFFFF
