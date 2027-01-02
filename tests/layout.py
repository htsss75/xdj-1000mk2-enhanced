"""Our packed layout (deck/design.py), read and drawn again in Python.

A second implementation on purpose: the tests compare what the deck shows with
what this draws, so no reference pictures have to be kept in the repository.
"""
import os
import struct

import numpy as np

BOTTOM = (68, 393, 800, 480)                    # the black box the overview is in: x0, y0, x1, y1
OVER, OVER_WIDTH = 76, 708                      # the track in it: first column, columns
MESSAGE = 166, 694                              # and the firmware's messages, such as EMERGENCY LOOP
ORANGE = 0xF425
SOON = 0xE9C6                                   # red: the last four bars, the last 30 seconds
EYE = 480, 42
KEY, KEY_SYNC, KEY_DOWN, KEY_ZERO, KEY_UP = (278, 42), (46, 317), (99, 317), (140, 317), (180, 317)     # the key, and the buttons it opens
PLAYHEAD = 216                                  # a good quarter of what is seen is over: the right one of its two columns
STEM = [110, 111, 112, 303, 304, 305], slice(PLAYHEAD - 1, PLAYHEAD + 1)        # its ends above and under the waveform
LAMPS = {"quantize": 1, "slip": 2, "sync": 3, "mt": 4, "autocue": 5, "looping": 6, "master": 7, "autohot": 8, "autohot on": 9,
         "master is 1": 10, "master is 2": 11, "master is 3": 12, "master is 4": 13, "master is mixer": 14, "master is rekordbox": 15,
         "master beat 1": 16, "master beat 2": 17, "master beat 3": 18, "master beat 4": 19,
         "beat 1": 20, "beat 2": 21, "beat 3": 22, "beat 4": 23, "beat 2, master": 24, "beat 3, master": 25, "beat 4, master": 26,
         "grid": 27, "with key": 28, "over link": 29, "time played": 30, "title hidden": 31, "shows 1": 32, "shows 2": 33, "shows 3": 34, "shows 4": 35,
         "keys": 36, "key sync none": 37, "key sync off": 38, "key sync on": 39, "pads": 44, "choosing": 45, "tagged": 46, "browsing": 47, "tag list": 48, "info": 49, "filter off": 50, "filter on": 51,
         "by bpm": 52, "by key": 53, "by rating": 54, "by colour": 55, "follows": 56, "filtering": 57, **{f"{i} stars": 57 + i for i in range(1, 6)}, **{f"colour {i}": 62 + i for i in range(1, 9)},
         "range 6": 71, "range 10": 72, "range 16": 73, "range wide": 74, "single": 75}
PADS = {"hot": 1, "loop": 2, "jump": 3, "hot cue": 4, "delete": 5, "as drawn": 6}      # what a pad is
SMALL_STEM = [110, 111, 112, 191, 192, 193], STEM[1]                              # with the pads up
SOURCES = {"title": 1, "remain": 2, "ms": 3, "length": 4, "bpm": 5, "bpm10": 6, "tempo": 7,
           "player": 9, "track": 10, "playbpm": 11, "playbpm10": 12, "loop": 13,
           "bars": 14, "masterbars": 15, "barslabel": 16, "masterlabel": 17, "key": 18, "source": 19, "beatvalue": 20, "slider": 21, "apart": 22, "shift": 23}
CARD = {"number": 40, "title": 41, "artist": 42, "bpm": 43, "bpm10": 44, "key": 45, "nobody": 46}       # the values of a card
CONDITIONS = {"bpm": 50, "range": 51, "key": 52, "keys": 53, "count": 54}                                  # the values of TRACK FILTER
FUNNEL = 714                                                                                             # its button starts at this column of the lists
CARD_LAMPS = {"plays": 40, "stands": 41, "master": 42, "sync": 43}
SIDE = 38                                               # a cover in a list's line
CARD_COVER = 54, 58                                                                                       # its cover, w and h
SETTINGS = {"time": 1, "autocue": 2, "key": 3, "lock": 4, "hotload": 5, "hotcolour": 6, "quantize": 7, "slipflash": 8, "light": 9, "wave": 10, "phase": 11, "vinyl": 12, "times": 13, "artists": 14, "theme": 15,
            "playmode": 16, "cuelevel": 17, "onair": 18, "player": 19, "midi": 20, "digital": 21, "power": 22, "saver": 23, "tab": 24, "utility": 25}
OWN = {"key": (1, 3), "wave": (3, 3), "phase": (9, 3), "vinyl": (27, 2), "times": (54, 2), "artists": (108, 2)}      # ours, in one byte of the player's settings: worth, how many values
BLUE, RGB, SPLIT, BANDS = 1, 2, 5, 7            # what a waveform is drawn from: PWV3, PWV5, PWV5 as bands, PWV7
# the firmware's own shades: the waveform's, and those of the back and the front of its overview
BLUES = (0x09F1, 0x0AF7, 0x037F, 0x0D5E, 0x55BE, 0x757F, 0x757F, 0xCF3F)
BACKS = (0x0A4E, 0x0B11, 0x0377, 0x0C55, 0x5C95, 0x6C97, 0x6C97, 0x9D77)
FRONTS = (0x1313, 0x1417, 0x0C9F, 0x15DD, 0x7E1C, 0x961F, 0x961F, 0xD75F)
# the buttons at the top
BROWSE, INFO, PERFORM, MENU = [(x, 26) for x in (555, 630, 705, 770)]
UTILITY, LINK, REKORDBOX, PREVIOUS = [(680, y) for y in (80, 133, 186, 239)]            # the lines of the menu under the three lines, on every screen


def written(s):
    """in the letters we have"""
    for a, b in (("e\u0301", "\u00e9"), ("\u2019", "'"), ("\u2013", "-"), ("\u65e5\u672c", "??")):
        s = s.replace(a, b)
    return s


def own(byte, name):
    """what that byte says about a setting of ours. A byte that is none of ours: as the player comes"""
    worth, few = OWN[name]
    return (byte - 20) // worth % few if 20 <= byte < 236 else 0


def themed(packed):
    """1: the light theme, by the player's 8 bytes of settings: a bit of the last but one, if the last is ours"""
    return packed[6] >> 4 & 1 if 20 <= packed[7] < 236 else 0


LIGHT = int(os.environ.get("DECK_THEME") == "light")        # the theme the tests are run in
TINT = (0, 0xA8F2, 0xB0A3, 0xBAA0, 0x8BE0, 0x2BE5, 0x0BEF, 0x1A78, 0x69B4)       # the ground of the stick at the top left, by the number the stick has for it: none, pink, red .. purple
INFO_END = 540                                              # INFO of the loaded track: where its lines end


def twice(cover):
    """a picture twice as large. What is between two points is made of both"""
    def between(a, b):
        return (a & b) + (((a ^ b) & 0xF7DE) >> 1)
    a = cover.astype(np.uint32)
    b, c = np.vstack([a[1:], a[-1:]]), np.hstack([a[:, 1:], a[:, -1:]])
    d = np.vstack([c[1:], c[-1:]])
    out = np.zeros((2 * a.shape[0], 2 * a.shape[1]), np.uint32)
    out[::2, ::2], out[::2, 1::2], out[1::2, ::2], out[1::2, 1::2] = a, between(a, c), between(a, b), between(between(a, c), between(b, d))
    return out.astype(np.uint16)


class Layout:
    def __init__(self, path, view=0, light=LIGHT):
        """view: 0 the playing screen, 1 the lists; light: 1 the light theme"""
        self.light, self.made = light, (path, view)
        self.b = b = open(path, "rb").read()
        magic, size = struct.unpack_from("<2I", b)
        assert magic == 0x31304B44 and size == len(b)
        self.pic, fields, nf, lamps, nl, hits, nh, *over = struct.unpack_from("<7I4h", b, 8 + 36 * view)
        self.over = tuple(over)                                        # x0, y0, x1, y1
        self.fonts, self.nfonts, *wave, self.look, page = struct.unpack_from("<2I4h2I", b, 80)
        self.wave, self.mate = tuple(wave), struct.unpack_from("<4h", b, 104)
        info, cards, *pads, tones, letters, lists, conditions, values, menu = struct.unpack_from("<11I", b, 112)
        self.tones = dict(zip("body ink panel button line dim frame orange nothing pad".split(), struct.unpack_from("<10H", b, tones + 20 * light)))
        n, npairs, at = struct.unpack_from("<2HI", b, letters)         # the letters beyond ASCII, which only the first two fonts have
        self.more, self.plain = (letters + 8, struct.unpack_from("<I", b, 172)[0]), b[letters + 8 + 1024:letters + 8 + 1152]
        self.table = dict(struct.iter_unpack("<2H", b[letters + 8 + 1152:letters + 8 + 1152 + 4 * n]))
        self.lists = lists
        self.fields, self.lamps = self._fields(fields, nf), self._lamps(lamps, nl)
        self.hits = [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)]
        self.background = self._picture(self.pic, 480)
        self.tabs = []                                                 # of the page of settings: its picture, that of the dark theme, what can be chosen there, what can be touched
        for at in (page, *struct.unpack_from("<2I", b, 164)):
            pic, hits, self.rows, n, nh, _ = struct.unpack_from("<2I4H", b, at)
            self.tabs.append((self._picture(pic, self.rows, light), self._picture(pic, self.rows, 0), [struct.unpack_from("<4B4H", b, at + 528 + 12 * i) for i in range(n)],
                              [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)]))
        self.info = self._picture(struct.unpack_from("<I", b, info)[0], self.rows)
        self.card_top, self.card_high, *self.card_art, self.card_pitch, nf, nl, _, fields, lamps = struct.unpack_from("<4h4H2I", b, cards)
        self.card_fields, self.card_lamps = self._fields(fields, nf), self._lamps(lamps, nl)
        self.pads = {}
        for number, at in zip((3, 4, 5), pads):
            pic, hits, end, _, nh, self.pads_top = struct.unpack_from("<2I4H", b, at)
            assert end == self.rows
            self.pads[number] = (self._picture(pic, end), [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)], self._picture(pic, end, 0))

        pic, hits, high, _, nh, _ = struct.unpack_from("<2I4H", b, conditions)
        self.filter = self._picture(pic, high)
        self.filter_parts = {tuple(h[12:14]): ((h[4] + h[6]) // 2, (h[5] + h[7]) // 2) for h in (struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh))}      # (what, which): its centre
        nf, nl, fields, lamps = struct.unpack_from("<2H2I", b, values)
        self.filter_fields, self.filter_lamps = self._fields(fields, nf), self._lamps(lamps, nl)

        pic, hits, high, _, nh, _ = struct.unpack_from("<2I4H", b, menu)
        self.menu, self.drop, parts = self._picture(pic, high), struct.unpack_from("<4h", b, 156), [struct.unpack_from("<10hH3B", b, hits + 28 * i) for i in range(nh)]
        self.menu_lines = {h[12]: h[4:8] for h in parts}               # 0 the square, then the lines from the top

    def menu_parts(self, lit=0):
        """the menu under the three lines, and the square it hangs from. lit: the line with a finger on it"""
        out, blue = self.menu.copy(), 0x1BBD
        if lit:
            x0, y0, x1, y1 = self.menu_lines[lit]
            pic = self.in_theme(0).menu[y0:y1, x0:x1]
            out[y0:y1, x0:x1] = [[blue if (c >> 5 & 63) <= 12 else mix(blue, 0xFFFF, ((c >> 5 & 63) - 12) * 15 // 51) for c in map(int, row)] for row in pic]
        return [(slice(y0, y1), slice(x0, x1), out[y0:y1, x0:x1]) for x0, y0, x1, y1 in (self.menu_lines[0], self.drop)]

    def in_theme(self, light):
        """the same, in this theme"""
        if light != self.light and not hasattr(self, "other"):
            self.other = Layout(*self.made, light)
        return self if light == self.light else self.other

    def _fields(self, at, n):
        out = {}
        for i in range(n):
            f = struct.unpack_from("<4B6hHH", self.b, at + 20 * (i + self.light * n))
            out.setdefault(f[0], []).append(dict(font=f[1], align=f[2], x=f[4], y=f[5], box=f[6:10], col=f[10]))
        return out

    def _lamps(self, at, n):
        out = {}
        for i in range(n):
            which, x, y, w, h, few, lit = struct.unpack_from("<6HI", self.b, at + 16 * i)
            colours, lit = struct.unpack_from(f"<{few}H", self.b, lit + 2 * few * self.light), lit + 4 * few
            seen, flat = 0, np.zeros(w * h, np.uint16)
            while seen < w * h:
                many, colour = self.b[lit:lit + 2]
                flat[seen:seen + many] = colours[colour]
                seen, lit = seen + many, lit + 2
            assert seen == w * h
            out[which] = (x, y, w, h, flat.reshape(h, w))
        return out

    def _picture(self, pic, high, light=None):
        """light: not that of this theme, but 0 the dark one"""
        at, *rows = struct.unpack_from(f"<{1 + high}I", self.b, pic)
        colours = struct.unpack_from("<256H", self.b, pic + at + 512 * (self.light if light is None else light))
        out = np.zeros((high, 800), np.uint16)
        for y, o in enumerate(rows):
            x, o = 0, pic + o
            while x < 800:
                n, c = self.b[o:o + 2]
                out[y, x:x + n] = colours[c]
                x, o = x + n, o + 2
        return out

    def _glyph(self, font, ch):
        """(where its shapes are, width, height, dx, dy, how far it is to the next in 1/64 px, the plain letter that is drawn as well or None, is there only one shape)"""
        at, code = self.fonts + font * (8 + 96 * 8), ord(ch)
        if code > 127:
            code = self.table.get(code, 63)
        head = at + 8 + (code - 32) * 8
        if code > 127 and font < 2:
            head = self.more[font] + (code - 128) * 8
        elif code > 127:
            head = at + 8 + (self.plain[code - 128] - 32) * 8
        bits, w, h, dx, dy, adv = struct.unpack_from("<HBBbbH", self.b, head)
        return struct.unpack_from("<I", self.b, at)[0] + bits * 4, w, h, dx, dy, adv & 0x3FFF, chr(self.plain[code - 128]) if adv & 0x8000 else None, bool(adv & 0x4000)

    def _steps(self, font, s):
        """how far it is from each letter to the next, in 1/64 px"""
        pairs = struct.unpack_from("<I", self.b, self.fonts + font * (8 + 96 * 8) + 4)[0]
        steps = [self._glyph(font, c)[5] for c in s]
        if pairs:
            across, first, second = struct.unpack_from("<I", self.b, pairs)[0], self.b[pairs + 4:pairs + 100], self.b[pairs + 100:pairs + 196]
            codes = [ord(c) if ord(c) < 128 else self.plain[self.table.get(ord(c), 63) - 128] if self.table.get(ord(c), 63) > 127 else self.table.get(ord(c), 63) for c in s]
            for i, (a, b) in enumerate(zip(codes, codes[1:])):
                if a > 31 and b > 31:
                    steps[i] += struct.unpack_from("b", self.b, pairs + 196 + first[a - 32] * across + second[b - 32])[0]
        return steps

    def wide(self, font, s):
        """how wide a text is, whole pixels"""
        return -(-sum(self._steps(font, s)) // 64)

    def text(self, source, s, n=0, colour=None):
        """(box, picture) of the n-th field of this source showing s"""
        f = self.fields[SOURCES[source]][n]
        return f["box"], self._write(f, s, self.background, colour, source == "title")

    def _write(self, f, s, over, colour=None, cut=False):
        """the field's box out of this picture with the text in it. cut: too long, it ends in three dots"""
        x0, y0, x1, y1 = f["box"]
        out = over[y0:y1, x0:x1].copy()
        steps = self._steps(f["font"], s)
        width, room = sum(steps), 64 * (x1 - f["x"])
        if cut and width > room:
            dots, k, width = self._glyph(f["font"], "\x7f")[5], 0, 0
            while width + self._glyph(f["font"], s[k])[5] + dots <= room:
                width += steps[k]
                k += 1
            s = s[:k] + "\x7f"
            steps = self._steps(f["font"], s)
        x = 64 * f["x"] - (0, width // 2, width)[f["align"]]
        words = struct.unpack_from("<I", self.b, self.fonts + f["font"] * (8 + 96 * 8) + 4)[0]       # its letters stand at quarters of a pixel, and have a shape for each
        ink = np.zeros(out.shape, np.uint8)
        for c, step in zip(s, steps):
            while c:
                bits, w, h, dx, dy, _, c, once = self._glyph(f["font"], c)
                left, quarter = divmod((x + 8) // 16, 4) if words and not once else ((x + 32) // 64, 0)
                bits += quarter * (-(-w * h // 8) * 4)
                for p in range(w * h):
                    byte = self.b[bits + (p >> 1)]
                    xx, yy = left + dx + p % w - x0, f["y"] + dy + p // w - y0
                    if 0 <= xx < x1 - x0 and 0 <= yy < y1 - y0:
                        ink[yy, xx] = max(ink[yy, xx], byte >> 4 if p & 1 else byte & 15)
            x += step
        for yy, xx in zip(*ink.nonzero()):
            out[yy, xx] = mix(int(out[yy, xx]), colour or f["col"], int(ink[yy, xx]))
        return out

    # ---- the lists
    def geometry(self):
        """(sizes and places by name, fonts, colours, {number of a kind of line: (letter of the pictures, category?, name, label)})"""
        names = ("y high x end art icon text base bpm bpm_end key key_text wide wide_text less less_text time time_end bar bar_wide head head_high head_base "
                 "title title_base title_end crumb_base under_base cats_end sort cats_x mark").split()
        form = f"<{len(names) + 8}h8B26HI"
        v = struct.unpack_from(form, self.b, self.lists + self.light * struct.calcsize(form))
        n = len(names) + 8
        marks = {}
        for i in range(v[n + 32]):
            number, letter, category, _, name, label = struct.unpack_from("<4B16s12s", self.b, v[n + 34] + 32 * i)
            marks[number] = letter, category, name.split(b"\0")[0].decode(), label.split(b"\0")[0].decode()
        return (dict(zip(names, v)), v[len(names):n], dict(zip(("letters", "heads", "labels", "small", "large", "big"), v[n:])),
                dict(zip(("odd", "even", "lit", "open", "white", "green", "grey", "hair", "panel", "thumb", "soft",
                          "played", "sorted", "no cover", "no note", "body", "on", "on green", "on played", "on grey", "band", "names", "box", "boxes"), v[n + 8:])), marks)

    @staticmethod
    def _lit(c):
        """the colours on the line that is lit: blue in both themes"""
        return {**c, "white": c["on"], "green": c["on green"], "played": c["on played"], "grey": c["on grey"]}

    def _say(self, out, font, align, x, base, box, colour, s):
        """a text on what is there already, cut at the box's end if it starts at its left"""
        x0, y0, x1, y1 = box
        out[y0:y1, x0:x1] = self._write(dict(font=font, align=align, x=x, y=base, box=box, col=colour), s, out, None, not align)

    def list_line(self, r, text, number, chosen=False, loaded=False, tracks=True, dim=False, bpm=None, key="", goes=False, wide=None, rolled=False, short=False, time=None, card=False, stars=False, played=False):
        """line r, 1..7, of a list as the player has to paint it: (rows, columns, picture). With tracks, their cover's place is left black.
        dim: what is in the chosen category; bpm and key, or wide: the text on the right; time: how long it is, with those two; rolled: the end of a text that is too long;
        short: the panel about the chosen track is beside it; card: it is one of INFO of the loaded track, the cover is beside it; stars: they are being changed; played: already, in a softer green"""
        g, _, f, c, marks = self.geometry()
        out = np.zeros((480, 800), np.uint16)
        y = g["y"] + (r - 1) * g["high"]
        e, base = y + g["high"], y + g["base"]
        tracks &= not card
        out[y:e, g["x"]:g["end"]] = c["open"] if stars else c["lit"] if chosen else c["odd"] if r % 2 else c["even"]
        if chosen and not stars:
            c = self._lit(c)
        ink = c["green"] if loaded else c["played"] if played else c["soft"] if dim else c["white"]
        if text or card:
            less = 0 if tracks else g["icon"] - g["art"] - 12
            three = bpm is not None and wide is not None
            right = g["less"] if three else g["time"] if time is not None else g["bpm"] if bpm is not None else g["wide"] if wide is not None else g["sort"] - 2 if short else INFO_END if card else g["end"]
            if stars:
                right -= 150
                self._say(out, f["labels"], 2, right + 138, base - 2, (right, y, right + 150, e), c["white"], "TURN, THEN PUSH")
            icon = c["green"] if loaded or number == 0x34 else c["grey"] if dim else c["white"]
            x, size = g["icon"] - less, self._glyph(f["small"], " ")[5] // 64
            self._say(out, f["small"], 0, x, y + g["mark"], (x, y + g["mark"] - 21, x + size, y + g["mark"] + 1), icon, chr(marks[0x5A if loaded else number][0]))
            at, box = g["text"] - less, (g["text"] - less, y, right - 2, e)
            if rolled:
                at = right - 2 - self.wide(f["letters"], text)
                out[y:e, box[0]:box[2]] = self._write(dict(font=f["letters"], align=0, x=at, y=base, box=box, col=ink), text, out)
            else:
                self._say(out, f["letters"], 0, at, base, box, ink, text)
            if bpm is not None:
                self._say(out, f["letters"], 2, g["bpm_end"], base, (g["bpm"] + 2, y, g["key"] - 2, e), ink, bpm)
                self._say(out, f["letters"], 0, g["key_text"], base, (g["key_text"], y, g["end"], e), c["green"] if goes else ink, key)
            if wide is not None:
                self._say(out, f["letters"], 0, g["less_text" if three else "wide_text"], base, (g["less_text" if three else "wide_text"], y, g["bpm" if time is None else "time"] - 2 if three else g["end"], e), ink, wide)
            if time is not None:
                self._say(out, f["letters"], 2, g["time_end"], base, (g["time"] + 2, y, g["bpm"], e), ink, time)
            if not chosen:
                for x in ([g["bpm"], g["key"]] if bpm is not None else []) + ([g["less" if three else "wide"]] if wide is not None else []) + ([g["time"]] if time is not None else []):
                    out[y:e, x] = c["hair"]
            if tracks:
                out[y:e, g["art"]:g["art"] + SIDE] = 0
        place = slice(y, e), slice(g["x"], g["sort"] - 2 if short else INFO_END if card else g["end"])
        return (*place, out[place])

    def info_head(self, text):
        """the row over INFO of the loaded track. text: which one it is of how many"""
        g, _, f, c, _ = self.geometry()
        out = np.full((480, 800), c["band"], np.uint16)
        y, e, base = g["head"], g["head"] + g["head_high"], g["head"] + g["head_base"]
        self._say(out, f["heads"], 0, g["x"] + 12, base, (g["x"], y, INFO_END, e), c["names"], "INFO")
        self._say(out, f["heads"], 2, g["end"] - 8, base, (INFO_END, y, g["end"], e), c["names"], text)
        place = slice(y, e), slice(g["x"], g["end"])
        return (*place, out[place])

    def info_art(self, cover):
        """what is beside those lines. cover: 117 x 109 colours, or None"""
        g, _, _, c, _ = self.geometry()
        out = np.full((7 * g["high"], g["end"] - INFO_END), c["panel"], np.uint16)
        y, x = (7 * g["high"] - 234) // 2, g["end"] - INFO_END - 218 - 8
        out[y:y + 234, x:x + 218] = self.no_cover(218, 234) if cover is None else twice(cover)
        return slice(g["y"], g["y"] + 7 * g["high"]), slice(INFO_END, g["end"]), out

    def no_cover(self, wide, high):
        """in place of a cover in INFO: a note on a square"""
        _, _, f, c, marks = self.geometry()
        out, side = np.full((high, wide), c["no cover"], np.uint16), self._glyph(f["big"], " ")[1]
        x, y = (wide - side) // 2 & ~1, (high - side) // 2
        self._say(out, f["big"], 0, x, y + side, (x, y, x + side, y + side), c["no note"], chr(marks[4][0]))
        return out

    def info_row(self, r, text, number):
        """row r, 1..7, of the panel about the chosen track, where no cover is"""
        g, _, f, c, marks = self.geometry()
        out = np.full((480, 800), c["panel"], np.uint16)
        y, x, end = g["y"] + (r - 1) * g["high"], g["sort"], g["end"] - 109 - 20 if 1 < r < 5 else g["end"]
        green = number == 0x34
        self._say(out, f["small"], 0, x + 14, y + g["mark"], (x + 14, y + g["mark"] - 21, x + 34, y + g["mark"] + 1), c["green"] if green else c["grey"], chr(marks[number][0]))
        self._say(out, f["letters"], 0, x + 44, y + g["base"], (x + 44, y, end - 8, y + g["high"] - 1), c["green"] if green else c["white"], text)
        if r < 7:
            out[y + g["high"] - 1, x + 44:end - 8] = c["hair"]
        place = slice(y, y + g["high"]), slice(x, end)
        return (*place, out[place])

    def window_line(self, r, text, number=0, chosen=False, grey=False, arrow=None):
        """line r, 1..7, of a window of the menu, or 0 its name. grey: it cannot be chosen now; arrow: another window opens, or there are more lines there"""
        g, _, f, c, marks = self.geometry()
        out = np.zeros((480, 800), np.uint16)
        x, end = g["sort"], g["end"]
        y, e = (g["y"] + (r - 1) * g["high"], g["y"] + r * g["high"]) if r else (g["head"], g["y"])
        out[:, :x] = c["body"]
        out[y:e, x:end] = c["band"] if not r else c["lit"] if chosen else c["panel"]
        c = self._lit(c) if chosen else c
        if not r:
            self._say(out, f["heads"], 0, x + 14, y + g["head_base"] + 1, (x, y, end, e), c["white"], text)
        else:
            bare = number in (0, 1, 0x63, 0x9D, 0x9E)
            if not bare and text and number != 0x64:
                self._say(out, f["small"], 0, x + 14, y + g["mark"], (x + 14, y + g["mark"] - 21, x + 34, y + g["mark"] + 1), c["white"] if chosen else c["grey"], chr(marks[number][0]))
            at = x + (14 if bare else 44)
            self._say(out, f["letters"], 0, at, y + g["base"], (at, y, end - 36 if arrow else end, e - 1), c["grey"] if grey else c["white"], text)
            if arrow:
                self._say(out, f["letters"], 1, end - 20, y + g["base"], (end - 36, y, end, e - 1), c["white"] if chosen else c["grey"], arrow)
            if not chosen:
                out[e - 1, x:end] = c["hair"]
        place = slice(y, e), slice(x - 2, end)
        return (*place, out[place])

    def filter_page(self, on, count, bpm, key, keys, spread=6, rating=0, colours=(), by=(), master=False):
        """TRACK FILTER, the upper 400 rows. on: it does; key, and keys that go with it: as they are written; spread: +- %; by: "bpm", "key", "rating", "colour", what counts"""
        out = self.filter.copy()
        lit = [f"by {n}" for n in by] + ["filtering"] * on + ["follows"] * master
        lit += [f"{i} stars" for i in range(1, rating + 1) if "rating" in by] + [f"colour {i}" for i in colours if "colour" in by]
        for name in lit:
            x, y, w, h, picture = self.filter_lamps[LAMPS[name]]
            out[y:y + h, x:x + w] = picture
        for name, s in (("bpm", str(bpm)), ("range", f"`{spread} %"), ("key", key), ("keys", "   ".join(keys)), ("count", f"{count} track" + "s" * (count != 1))):
            f = self.filter_fields[CONDITIONS[name]][0]
            x0, y0, x1, y1 = f["box"]
            out[y0:y1, x0:x1] = self._write(f, s, out)
        return slice(0, len(out)), slice(0, 800), out

    def filter_button(self, on):
        """on the right of a list's name"""
        x, y, w, h, picture = self.lamps[LAMPS["filter on" if on else "filter off"]]
        return slice(y, y + h), slice(x, x + w), picture

    def list_title(self, text, number, above=None):
        """the list's name, as far as TRACK FILTER's button may be. above: that of the category it is in, over it"""
        g, _, f, c, marks = self.geometry()
        out = np.full((480, 800), c["panel"], np.uint16)
        x, base = g["title"], g["under_base"] if above else g["title_base"]
        if number and marks[number][0] < 32 + 31:
            self._say(out, f["small"], 0, x, base + 3, (x, base - 17, x + 20, 94), c["white"], chr(marks[number][0]))
            x += 28
        if above:
            self._say(out, f["labels"], 0, x, g["crumb_base"], (x, 56, g["title_end"], g["crumb_base"] + 3), c["grey"], above)
        self._say(out, f["letters"], 0, x, base, (x, g["crumb_base"] + 3 if above else 56, g["title_end"], 94), c["white"], text)
        place = slice(56, 94), slice(g["title"], FUNNEL - 4)
        return (*place, out[place])

    def list_head(self, text, right=None, names=("BPM", "Key"), by="Track", time=False, sorts=None):
        """the row with the columns' names. right: None, "bpm", "wide", "info" (that panel is there) or "all" (names: three); by: which of the names the list is sorted by, all tracks by theirs if nothing was chosen;
        time: that column is there too; sorts: a finger on a name sorts it, if not said where BPM and key are"""
        g, _, f, c, marks = self.geometry()
        out = np.full((480, 800), c["band"], np.uint16)
        y, e, base = g["head"], g["head"] + g["head_high"], g["head"] + g["head_base"]
        sorts = right in ("bpm", "all") if sorts is None else sorts
        def name(s, ends, x, x0, x1, arrow):
            """with its arrow; and where that ends"""
            col, at = c["sorted"] if s == by and arrow else c["names"], x1
            if arrow:
                at = (x - 14 if ends else x + self.wide(f["heads"], s) + 2) & ~1
                self._say(out, f["small"], 0, at, base + 6, (at, y, at + 20, e), col, chr(marks[0xF0][0]))
                x = at - 1 if ends else x
            self._say(out, f["heads"], 2 if ends else 0, x, base, (x0, y, at, e), col, s)
            return at + 20
        end = {None: g["end"], "bpm": g["time" if time else "bpm"], "wide": g["wide"], "all": g["less"], "info": g["sort"] - 2}[right]
        x = g["x"]
        if sorts and "   " in text:
            first, text = text.split("   ")
            x = name(first, False, x + 12, x, end, True)
        self._say(out, f["heads"], 0, x + (8 if x > g["x"] else 12), base, (x, y, end, e), c["names"], text)
        if right == "all":
            name(names[0], False, g["less_text"], g["less"] + 2, g["time" if time else "bpm"], names[0] == by)
            out[y:e, g["less"]:g["less"] + 2] = c["body"]
            names = names[1:]
        if time:
            name("Time", True, g["time_end"], g["time"] + 2, g["bpm"], False)
            out[y:e, g["time"]:g["time"] + 2] = c["body"]
        if right in ("bpm", "all"):
            name(names[0], True, g["bpm_end"], g["bpm"] + 2, g["key"], sorts)
            name(names[1], False, g["key_text"], g["key"] + 2, g["end"], sorts)
            out[y:e, g["bpm"]:g["bpm"] + 2] = out[y:e, g["key"]:g["key"] + 2] = c["body"]
        if right == "wide":
            name(names[0], False, g["wide_text"], g["wide"] + 2, g["end"], names[0] == by)
            out[y:e, g["wide"]:g["wide"] + 2] = c["body"]
        place = slice(y, e), slice(g["x"], g["sort"] - 2 if right == "info" else g["end"])
        return (*place, out[place])

    def categories(self, numbers, now=None, cursor=False, rows=7):
        """the left column with these. now: the one it is in; cursor: it is the list itself"""
        g, cats, f, c, marks = self.geometry()
        out = np.full((480, 800), c["boxes"], np.uint16)
        out[:, :g["cats_x"]] = c["body"]
        for i, n in enumerate(numbers):
            y, e, x0, x1 = cats[i], cats[i + 1] - 1, g["cats_x"], g["cats_end"]
            on = n and n == now
            out[y:e, x0:x1] = (c["lit"] if cursor else c["open"]) if on else c["box"]
            if n:
                ink, size = (c["on"] if cursor else c["green"]) if on else c["grey"], self._glyph(f["large"], " ")[5] // 64
                x = (x0 + x1 - size) // 2 & ~1
                self._say(out, f["large"], 0, x, y + 27, (x, y + 2, x + size, y + 28), ink, chr(marks[n][0]))
                self._say(out, f["labels"], 1, (x0 + x1) // 2, y + 37, (x0, y + 28, x1, e), ink, marks[n][3])
        place = slice(cats[0], cats[rows]), slice(0, g["cats_end"])
        return (*place, out[place])

    def list_bar(self, top, total, rows=7):
        """the bar at the right: which part of the list is seen"""
        g, _, _, c, _ = self.geometry()
        high = rows * g["high"]
        out = np.full((high, g["bar_wide"]), c["panel"], np.uint16)
        if total > rows:
            size = max(high * rows // total, 30)
            at = (high - size) * min(top, total - rows) // (total - rows)
            out[at:at + size] = c["thumb"]
        return slice(g["y"], g["y"] + high), slice(g["bar"], g["bar"] + g["bar_wide"]), out

    def icon(self, colour):
        """the stick at the top left, under the number in its corner. colour: the one it was given, 1..8: from blue to white becomes from that to white"""
        out = self.background[14:53, :54].copy()
        for j, i in np.ndindex(out.shape):
            green = int(out[j, i]) >> 5 & 63
            out[j, i] = out[j, i] if not colour else TINT[colour] if green <= 10 else mix(TINT[colour], 0xFFFF, (green - 10) * 15 // 53)
        return slice(14, 53), slice(0, 54), out

    def reason(self, said, why):
        """(rows, columns, picture) of the overview's middle when a track does not load: the firmware's message, and what it means"""
        f, (x0, y0, x1, _) = self.geometry()[2], self.over
        middle, half = (x0 + x1) // 2, min(x1 - x0, 528) // 2
        out, a, b = np.zeros((480, 800), np.uint16), middle - half, middle + half
        self._say(out, f["letters"], 1, middle, y0 + 31, (a, y0 + 14, b, y0 + 37), SOON, said)
        self._say(out, f["heads"], 1, middle, y0 + 51, (a, y0 + 37, b, y0 + 57), 0xFFFF, why)
        place = slice(y0 + 14, y0 + 57), slice(a, b)
        return (*place, out[place])

    def link_info(self, players):
        """the page about the other players, for these: dicts of number, title (None: no track), artist, bpm (x10, None), key, plays, master, sync.
        Without covers: where those are, see card_cover()"""
        out = self.info.copy()
        out[self.card_top + len(players) * self.card_pitch:] = self.tones["body"]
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
                    f, s, self.info, None if there or name != "title" else self.tones["nothing"], name in ("title", "artist"))
            for name, on in (("plays", p["plays"]), ("stands", there and not p["plays"]), ("master", p["master"]), ("sync", p["sync"])):
                x, y, w, h, lit = self.card_lamps[CARD_LAMPS[name]]
                if on:
                    out[y + i * self.card_pitch:y + h + i * self.card_pitch, x:x + w] = lit
        return out

    def card_cover(self, i):
        x, y = self.card_art[0], self.card_art[1] + i * self.card_pitch
        return slice(y, y + CARD_COVER[1]), slice(x, x + CARD_COVER[0])

    def page(self, values):
        """the page of settings, the upper part of the screen, with these {setting: value}. One of them is its tab"""
        sheet, greys, choices, _ = self.tabs[values[SETTINGS["tab"]]]
        out, blue, fill = sheet.copy(), np.array((57, 112, 232)), 50
        for setting, value, upto, under, x, y, w, h in choices:
            now = values[setting]
            if now != value and not (upto and now > value):
                continue
            place = slice(y, y + h), slice(x, x + w)
            old, dark = sheet[place], greys[place]
            grey, low = (dark >> 5 & 63) * 255 / 63, 24 * under
            beside = 255 - 25 * under if self.light else low
            part, ink = np.clip((grey - low) / (fill - low), 0, 1)[..., None], np.clip((grey - fill) / (255 - fill), 0, 1)[..., None]
            new = packed((beside * (1 - part) + blue * part) * (1 - ink) + 255 * ink)
            edge = packed(blue * (grey / max(low, 1))[..., None]) if self.light else old        # the small pictures' colours and black edges stay
            out[place] = np.where(dark >> 11 != dark & 31, old, np.where(grey < low - 2, edge, new))
        return out

    def spot(self, setting, value):
        """(on which tab, where to touch to choose this)"""
        return next((i, ((h[4] + h[6]) // 2, (h[5] + h[7]) // 2)) for i, t in enumerate(self.tabs) for h in t[3] if h[11] == 4 and h[12:14] == (SETTINGS[setting], value))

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

    @staticmethod
    def faint(w, i, e):
        """sound too low for a row in entries [i, e)? Where PWV7 has nothing, PWV5's colour tells it from silence, which is white"""
        near = w["hue"][max(i - 4, 0):e + 4]
        return bool((w["kind"] == BANDS and w["data"][i:e].any()) or (near @ [256, 1] != 0xFF80).any())

    def strip(self, w, more=0):
        """another player's waveform above ours: its state is like that for waveform(). With more, so many columns more on both sides"""
        v = struct.unpack_from("<20H", self.b, self.look)
        beat, bar, step = v[8], v[9], v[14 + w["zoom"]]
        first = (w["pos"] << 8) // step - PLAYHEAD + self.mate[0] - more
        out = np.zeros((48, 800 - self.mate[0] + 2 * more), np.uint16)
        for x in range(out.shape[1]):
            c = first + x
            i, e = c * step >> 8, (c + 1) * step >> 8
            if c >= 0 and i < len(w["data"]):
                half = self.body(w, w["data"][i:max(e, i + 1)], 17, lambda h: (h * 13 + 32) >> 6)
                if not half.any() and self.faint(w, i, max(e, i + 1)):
                    half[:1] = 0xFFFF if w["kind"] in (RGB, BLUE) else struct.unpack_from("<8H", self.b, self.look)[7]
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
                c = (ms * 3 // 20 << 8) // step - (s["pos"] << 8) // step + PLAYHEAD - self.mate[0]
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
        t = self.tones
        out, greys, finger = self.pads[page][0].copy(), self.pads[page][2], 0 if self.light else 0xFFFF
        amber, red = 0xBAC2, 0xC0E3
        for *_, x0, y0, x1, y1, _, _, wide, kind, what, index in self.pads[page][1]:
            if kind != 8:
                continue
            place = slice(y0, y1), slice(x0, x1)
            if what == PADS["hot"]:
                self._hot(out[place], greys[place], hots.get(index, False), pressed == (what, index), finger)
                continue
            own, fill, ink = 12, None, t["ink"]                     # greys: the pad's own, its letters'
            if what == PADS["loop"]:
                own = 6
                if wide == loop:
                    fill, ink = amber, 0xFFFF
            elif what == PADS["hot cue"]:
                own = 0
                if mode != 1:
                    fill, ink = t["orange"] if mode else t["frame"], t["body"]
            elif what == PADS["delete"]:
                own = 0
                if mode == 1:
                    fill, ink = red, 0xFFFF
            if pressed == (what, index):
                fill = mix({0: t["body"], 6: t["panel"], 12: t["button"]}[own] if fill is None else fill, finger, 4)
            if fill is None:
                continue
            part = out[place]
            for j, i in np.ndindex(part.shape):
                c = int(greys[place][j, i])
                if c >> 11 == c & 31:
                    g = c >> 5 & 63
                    if g < own:
                        part[j, i] = fill if g and what == PADS["loop"] else mix(t["body"], fill, g * 15 // own)
                    else:
                        part[j, i] = mix(fill, ink, (g - own) * 15 // (63 - own))
        return out[self.pads_top:]

    def _hot(self, part, greys, cue, pressed, finger):
        """a hot cue's pad. cue: its RGB, None: it can be called, False: there is none. With a cue: grey, nine rows of its colour at the
        top, the letter four rows lower. greys: what each point is, see empty() in design.py"""
        if cue is False and not pressed:
            return                                                  # as in the picture
        t, touched, high = self.tones, (lambda c: mix(c, finger, 4)) if pressed else lambda c: c, part.shape[0]
        if cue:
            r, g, b = cue
            edge = ground = touched(t["button"])
            colour, ink = touched(opaque(r >> 3 << 11 | g >> 2 << 5 | b >> 3)), t["ink"]
        else:
            edge, ground, ink = touched(t["line"]), touched(t["panel"]), t["orange" if cue is None else "dim"]
        for j, i in np.ndindex(part.shape):
            bar = cue and j < 9
            code = int(greys[j - 4 if cue and 9 <= j < high - 5 else j, i]) >> 5 & 63
            if code % 2:                                            # the frame, or what is between it and the ground around it
                part[j, i] = mix(t["body"], colour if bar else edge, code * 15 // 17)
            else:
                part[j, i] = t["body"] if not code else colour if bar else mix(ground, ink, (code - 6) * 15 // 18)

    def waveform(self, w, tall=190):
        """the big waveform's box for this state of the player (see wave_state in test_wave.py). tall: 72 over the pads"""
        b, at = self.b, self.look
        v = struct.unpack_from("<20H", b, at)
        band, beat, bar, looped, step = v[:8], v[8], v[9], v[10], v[14 + w["zoom"]]
        stored, cue, *memory = struct.unpack_from("<11H", b, at + 64)
        shapes = np.frombuffer(b, np.uint8, 1690, at + 92).reshape(10, 13, 13)
        small, mid = tall < 190, tall // 2
        out = np.zeros((tall, 800), np.uint16)
        left = (w["pos"] << 8) // step - PLAYHEAD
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
                col[slice(34, 39) if small else slice(77, 87)] = ticks[x]
            body = self.body(w, w["data"][i:e], mid, (lambda h: h * 114 >> 8) if small else (lambda h: h))
            if not body.any() and self.faint(w, i, e):          # a white line
                body[:1] = 0xFFFF if w["kind"] in (RGB, BLUE) else band[7]
            col = np.where(body, body, col)
            out[:mid, x], out[mid:, x] = col[::-1], col
        for i in np.nonzero(w["marks"][:, 0] & ~np.uint32(0x18))[0]:
            letter, colour, point, cued = mark(w["marks"][i], memory, w["points"].get(int(i), 0))
            x = (int(i) << 8) // step - left - 6
            if point is not None and letter is None:
                stamp(out, shapes[8], x, 1 if small else 6, point)
            elif point is not None:
                edged(out, tip(shapes[8]), x, 9 if small else 14, point, 1)
            if letter is not None:
                stamp(out, shapes[letter], x, 1 if small else 6, colour)
            if cued:
                stamp(out, shapes[9], x, tall - 8, cue)
        out[:, PLAYHEAD - 2:PLAYHEAD + 2] = [0, w["head"], w["head"], 0]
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
            letter, colour, point, cued = mark(w["marks"][i], memory, w["points"].get(int(i), 0))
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


def mark(entry, memory, own):
    """an entry of the firmware's table: hot cue or None, its colour, colour of a memory point or None, cue point? own: the number of that
    colour in the list of memory points. The table does not have it while the player stands there, nor for one under a hot cue"""
    flags, kind, colour = map(int, entry)
    letter = [k for k, f in enumerate((0x20, 0x40, 0x80, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000)) if flags & f and kind & 3]
    rgb = [colour >> s & 255 for s in (24, 16, 8)]
    return (letter[-1] if letter else None,
            opaque(rgb[0] >> 3 << 11 | rgb[1] >> 2 << 5 | rgb[2] >> 3) if colour & 255 == 9 else 0x07E0 if kind & 1 else 0xFB80,
            memory[own if flags & 2 or kind & 3 else colour if colour < 9 else 0] if flags & 3 else None,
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
