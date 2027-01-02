#!/usr/bin/env python3
"""Draw our CDJ-1500X style screens, playing and browsing, and their pages, and pack them for the deck.

  design.py OUT.bin [--png PICTURE.png]     the others: PICTURE-page.png, -cards, -loops, -jumps, -jumps2, -lists, -filter, -menu, -lists-menu

Positions, colours and letter shapes are measured on pictures of the real
1500X. Its screen is 800x499 at our width and ours is 800x480, so everything
from the info row down is 19 px higher and the waveform is that much shorter.

Fonts, all free and in fonts/: TeX Gyre Heros (labels, digits), Cabin (titles)
and DejaVu Sans (stars, hearts, arrows). Of some 450 free ones these two are the
nearest to AlphaTheta's own pictures of the 1500X, letter by letter. The
display's pixels are wider than high, so letters and small pictures are drawn
that much narrower: see WIDE.

File, little endian (read by ui.c):
  u32 magic 'DK01', size; the playing screen and that of the lists, each: u32 picture, fields, count, lamps, count, buttons, count;
  s16 overview box x0 y0 x1 y1
  u32 fonts, count; s16 waveform box x0 y0 x1 y1
  u32 waveform look, page of settings; s16 the other player's box x0 y0 x1 y1
  u32 page about the other players, its cards; the three pages of pads, with loops and twice with jumps; the tones; the letters
  beyond ASCII; the lists; the page TRACK FILTER, its values and lamps; the menu, s16 its box; the other two pages of settings;
  the second font's heads for 128..255
  All that has colours has them twice: for the dark theme, then for the light one.
  picture: u32 its colours, row[480] (from the picture's start), rows of {u8 run, u8 number of the colour}; u16 colours[2][256]
  tones  : what the code paints with by itself, see tones()
  field  : u8 source, font, align (0 left 1 centre 2 right), pad; s16 x, baseline,
           box x0 y0 x1 y1 (x even); u16 colour, colour behind it. All of them for one theme, then all for the other
  font   : u32 glyphs, kerning or 0 (from the file's start), then the 96 glyph heads
           {u16 bits (/4 bytes), u8 w, h, s8 dx, dy, u16 advance in 1/64 px, for letters beyond ASCII with ADDED or ONCE}; 4-bit alpha
  lamp   : u16 which, x, y, w, h, n; u32 lit picture (from the file's start): u16 colours[2][n], {u8 pixels, u8 colour}, row after
           row, w*h pixels. The unlit look is part of the picture.
  button : s16 touch area x0 y0 x1 y1, box x0 y0 x1 y1, x, y; u16 wide; u8 kind, byte,
           mask, pad[3]. Kind 1: the firmware's own button is at x, y ("byte": the page of ours that opens when it is held); 2: a key, this
           bit of the panel's report; 3: the box stands for x .. x + wide at y; 4: sets
           setting "byte" to the value "mask"; 5: "mask" 1 opens the page of settings, 2 that about the other players, 0 closes it,
           3 opens the pads with loops, 4 and 5 those with jumps, 7 the last one of these, 6 those that were up last, or closes them; 6: hides the title, or shows it;
           7: another key ("mask": see shift.c); 8: a pad ("byte", "mask": what it is and which, see pads.c;
           "wide": of a loop, the firmware's number for its length); 9: a part of a list ("byte": which, "mask": more about it, see LINES);
           10: TRACK FILTER ("byte": what, see F_FUNNEL, "mask": which, or 0 minus, 1 plus); 11: the menu under the three lines
           ("byte": 0 what opens and closes it, or one of its lines, see MENU)
  look   : u16 colour[8] (bit 0 low, 1 mid, 2 high: which bands reach this row),
           beat, bar, background in a loop, overview low mid high, step[5] (entries
           of 1/150 s per column, Q8, for the 5 zoom levels), QUANTIZE when on; overview rows per
           value (low, mid, high; Q8) for .2EX data and for PWV4; rows per value of the
           big waveform (Q8) for PWV5's low, mid, high, for .2EX data; the most rows it
           may have, the playhead's column;
           u16 background in a stored loop, cue point, memory point x 9 (rekordbox's
           colour numbers), pad; u8 marker shapes 13 x 13 x 10 (A..H, memory point,
           cue point): high half how much of the colour, low half how much black
  page   : u32 picture, buttons (from the file's start); u16 rows, choices, buttons, first row;
           u16 lit look[4][64]: the colour for each grey of a button, by its green in the dark theme (0 on
           black, 1 on a panel, 2 and 3 those of the light theme); choice: u8 setting, value, lit for higher values too, on a
           panel; u16 x, y, w, h. It takes the place of these rows of the screen.
  letters: u16 count, count of pairs; u32 pairs (from the file's start), then the first font's heads for 128..255, u8 the ASCII letter in
           another font for each of these; {u16 letter, u16 its number, 0 = nothing} in order; pairs {u16 accent, u8 letter, u8 number of both}
  lists  : see LISTS and pack_lists(), one after the other for the two themes
  filter : u16 fields, lamps; u32 where they are (from the file's start)
  cards  : s16 the first one's y, height, its cover's x, y; u16 from one to the next, fields (the last: what is
           said when there is none), lamps, pad; u32 fields, lamps (from the file's start), those of the first card
"""
import collections
import contextlib
import itertools
import math
import os
import struct
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont, features

import marks

HERE = os.path.dirname(os.path.abspath(__file__))
CABIN, HEROS, HEROS_BOLD = (os.path.join(HERE, "fonts", f) for f in ("Cabin-VF.ttf", "texgyreheros-regular.otf", "texgyreheros-bold.otf"))
NUMBERS = "0123456789+-:%."
# the file, and how much each edge of a stroke is moved outwards, of the size: it has neither a light one nor one between regular and bold
FACE = {"title": (CABIN, 0), "light": (HEROS, -0.0075), "regular": (HEROS, 0), "counter": (HEROS, 0), "medium": (HEROS, 0.014), "bold": (HEROS_BOLD, 0)}
CAPITAL = 0.729                                 # Heros' capitals, of the size
WIDE = {"title": 0.96 / marks.PIXEL}            # letters are drawn so wide, so that they look on the display as they do on the 1500X's: it has Cabin a little narrower,
HEROS_WIDE = 1.02 / marks.PIXEL                 # and these a little wider
SHARP = 8                                       # letters are drawn so much larger and scaled down: at these sizes those drawn directly are bent to the pixels, each in its own way, and so are the gaps
W, H = 800, 480
SIDES, ENDS = 8, 6                              # nothing but grounds and waveforms is nearer to the display's edges: the player's frame is right there.
                                                # But for the bars at the top, which go up to it like the 1500X's


class Tone(tuple):
    """a colour that is another one in the light theme. Plain ones are the same in both"""
    def __new__(cls, dark, light=None):
        t = super().__new__(cls, dark)
        # greys: the other way round, letters not quite black. The display has 32 that are neither green nor pink
        t.light = light or (round(round((255 - 0.93 * sum(dark) / 3) * 31 / 255) * 255 / 31),) * 3
        return t


BLACK, ON = (0, 0, 0), (255, 255, 255)          # under the waveforms, and letters on something coloured
# the light theme is the 1500X's own, from AlphaTheta's pictures of both: bars are white there, and buttons beige
BODY, PANEL, BUTTON = Tone(BLACK), Tone((24, 24, 24), ON), Tone((50, 50, 50), (212, 195, 171))
SLAB = Tone((24, 24, 24))                       # what lies on BODY without a frame: cards, rows of TRACK FILTER, pads
RULE = Tone(BLACK, (206, 206, 206))             # between two bars
WHITE, GREY, DIM = Tone(ON), Tone((150, 150, 150)), Tone((96, 96, 96))
SOFT = Tone((190, 190, 190))
EDGE, LINE_GREY = Tone((120, 120, 120)), Tone((70, 70, 70))
NOCOVER, NOTHING = Tone((58, 58, 58)), Tone((160, 160, 160))                # where a cover would be, and the note on it
FRAME = Tone((225, 225, 225))                   # around the tempo range, and switches
FLAT = Tone((34, 34, 34), (232, 223, 210))                       # a button that does nothing now
USB, BLUE, ORANGE, SKY = (34, 42, 124), (57, 112, 232), (247, 134, 41), (75, 151, 216)
REDFILL, REDEDGE, ORANGERED = (142, 49, 23), (212, 71, 40), (232, 84, 52)
RED, AMBER = (240, 56, 48), (190, 88, 14)
RANGE_GREEN, RANGE_RED, RANGE_WIDE = Tone((96, 232, 56), (0, 140, 20)), Tone((255, 88, 56), (212, 40, 12)), (240, 96, 60)
RANGE_GREY = Tone((184, 184, 184), (104, 104, 104))
ORANGE_INK = Tone(ORANGE, (205, 88, 0))         # letters

SOURCES = {"title": 1, "remain": 2, "ms": 3, "length": 4, "bpm": 5, "bpm10": 6, "tempo": 7,
           "player": 9, "track": 10, "playbpm": 11, "playbpm10": 12, "loop": 13,
           "bars": 14, "masterbars": 15, "barslabel": 16, "masterlabel": 17, "key": 18, "source": 19, "beatvalue": 20, "slider": 21, "apart": 22, "shift": 23,
           "its number": 40, "its title": 41, "its artist": 42, "its bpm": 43, "its bpm10": 44, "its key": 45, "nobody": 46,     # on a card
           "filter bpm": 50, "filter range": 51, "filter key": 52, "filter keys": 53, "filter count": 54}
ONLY_NUMBERS = "remain", "ms", "length", "bpm", "bpm10", "tempo", "player", "track", "playbpm", "playbpm10", "bars", "masterbars", "source", "its number", "its bpm", "its bpm10", "filter bpm"
WORDS = "title", "its title", "its artist"      # letters that reach further down than numbers
# the 3-band waveform, from pictures of a 1500X: bands lie over each other and mix
BANDS = [BLACK, (0, 85, 225), (252, 160, 8), (178, 102, 10), WHITE, (215, 222, 252), (252, 238, 205), (246, 234, 216)]
BEAT, BAR, LOOPED, STORED = (110, 110, 110), (205, 20, 24), (58, 34, 4), (40, 40, 40)
# memory points: none, pink, red, orange, yellow, green, aqua, blue, purple
MEMORY = [(255, 0, 0), (255, 0, 160), (255, 0, 0), (255, 140, 0), (255, 235, 0), (0, 230, 0), (0, 210, 255), (30, 80, 255), (150, 50, 255)]
# Scales measured on AlphaTheta's own 2560 x 1600 pictures of the 1500X screen (1280 x 800), against the .2EX files of
# 300 tracks: the big waveform has one column per entry and one row per value (there), all bands alike, each times the
# track's own gain for it; the overview stacks 0.49 low + 0.32 mid + 0.25 high (beat-link's numbers, and they fit)
STEP = (6.4, 3.2, 1.6, 0.8, 0.4)                # entries per column, widest view first; 1.6 is one per column there
WAVE_ROWS, WAVE_HEIGHT = 0.578, 75                # rows per value, rows at most above and under the middle line
WAVE = 113, 303                                 # its rows
PLAYHEAD = 216                                  # its right one of two columns: a good quarter of the music that is seen is over, about as on the 1500X
OVER_ROWS = 0.83                                # 46 rows are free for the bands
OVER = [OVER_ROWS * w for w in (0.49, 0.32, 0.25)]
# without a .2EX file: PWV4's values against PWV6's and PWV5's against PWV7's, on the same tracks
OVER_COLOUR = [w * v for w, v in zip(OVER, (0.36, 0.42, 0.47))]
WAVE_COLOUR = [WAVE_ROWS * v for v in (3.15, 4.4, 2.25)]

LAMPS = {"quantize": 1, "slip": 2, "sync": 3, "mt": 4, "autocue": 5, "looping": 6, "master": 7, "autohot": 8, "autohot on": 9,
         **{f"master is {w}": 10 + i for i, w in enumerate((1, 2, 3, 4, "mixer", "rekordbox"))}, **{f"master beat {i + 1}": 16 + i for i in range(4)},
         **{f"beat {i + 1}": 20 + i for i in range(4)}, **{f"beat {i + 2}, master": 24 + i for i in range(3)},
         "plays": 40, "stands": 41, "is master": 42, "is synced": 43,                       # on a card
         "grid": 27, "with key": 28, "over link": 29, "time played": 30, "title hidden": 31, **{f"shows {i}": 31 + i for i in (1, 2, 3, 4)},
         "keys": 36, "key sync none": 37, "key sync off": 38, "key sync on": 39, "pads": 44, "choosing": 45, "tagged": 46, "browsing": 47, "tag list": 48, "info": 49, "filter off": 50, "filter on": 51,
         "by bpm": 52, "by key": 53, "by rating": 54, "by colour": 55, "follows": 56, "filtering": 57, **{f"{i} stars": 57 + i for i in range(1, 6)}, **{f"colour {i}": 62 + i for i in range(1, 9)}, "range 6": 71, "range 10": 72, "range 16": 73, "range wide": 74, "single": 75}
SETTINGS = {"time": 1, "autocue": 2, "key": 3, "lock": 4, "hotload": 5, "hotcolour": 6, "quantize": 7, "slipflash": 8, "light": 9, "wave": 10, "phase": 11, "vinyl": 12, "times": 13, "artists": 14, "theme": 15,
            "playmode": 16, "cuelevel": 17, "onair": 18, "player": 19, "midi": 20, "digital": 21, "power": 22, "saver": 23, "tab": 24, "utility": 25}
OTHER = 255         # as a value: the other one of two


def rows_high(face, size):
    """the size next to this one at which capitals are a whole number of rows high"""
    capital = 0.7 if face == "title" else CAPITAL
    return round(size * capital) / capital


def font(face, size):
    """as it is in the file: neither narrower nor thinner"""
    f = ImageFont.truetype(FACE[face][0], size)
    if face == "title":
        f.set_variation_by_axes([480, 100])
    return f


def stroke(face, size):
    """(the size at which its capitals are as high as they should be once the strokes are thicker or thinner, by how many pixels they are)"""
    more = FACE[face][1] * size
    return size - 2 * more / CAPITAL, more


def length(face, size, s, own=None):
    """from the start of its first letter to that of the one after it, px"""
    real, more = stroke(face, size)
    return ((own or font(face, real * SHARP)).getlength(s) / SHARP + 2 * more * len(s)) * WIDE.get(face, HEROS_WIDE)


def reach(face, size, s, own=None):
    """what is seen of it, from its start and its baseline: x0, y0, x1, y1, px"""
    real, more = stroke(face, size)
    x0, y0, x1, y1 = (v / SHARP for v in (own or font(face, real * SHARP)).getbbox(s, anchor="ls"))
    k = WIDE.get(face, HEROS_WIDE)
    return x0 * k, y0 - 2 * more, (x1 + 2 * more) * k, y1


def ink(w, h, face, size, letters, own=None):
    """how much of each of w x h pixels is covered. letters: (x, baseline, letter), px. own: another font for them, SHARP times as large"""
    real, more = stroke(face, size)
    z = SHARP if own or not more else 2 * SHARP                 # the edge is moved by whole points of the large picture
    across, by, f = z / WIDE.get(face, HEROS_WIDE), round(more * z), own or font(face, real * z)
    beside = abs(by) + 1
    m = Image.new("L", (round(w * across) + 2 * beside, h * z + 2 * beside), 0)
    d = ImageDraw.Draw(m)
    for x, y, c in letters:
        d.text((round(x * across) + by + beside, round(y * z) - by + beside), c, font=f, fill=255, anchor="ls")
    if by:
        n, mix = abs(by), ImageChops.lighter if by > 0 else ImageChops.darker
        steps = {(round(n * math.cos(a * math.pi / 4 / n)), round(n * math.sin(a * math.pi / 4 / n))) for a in range(8 * n)}
        was = m
        for x, y in steps:
            m = mix(m, ImageChops.offset(was, x, y))
    return m.crop((beside, beside, m.width - beside, m.height - beside)).resize((w, h), Image.BOX)


class Screen:
    SS = 4                                      # shapes are drawn 4x and scaled down

    def __init__(self, ground=BLACK):
        """img: the dark theme, day: the light one. Both are drawn at once. night: what is drawn now is dark in both"""
        self.night, self.dx, self.dy = False, 0, 0
        self.img, self.day = (Image.new("RGB", (W, H), c) for c in self.both(ground))
        self.fields, self.fonts, self.lamps, self.hits, self.choices = [], [], [], [], []

    def both(self, c):
        return tuple(c), c.light if isinstance(c, Tone) and not self.night else tuple(c)

    @contextlib.contextmanager
    def inside(self, dx, dy):
        """all that is drawn or touched in here is moved by so much. Where a finger counts up to the display's edge it goes on to do so"""
        was = self.dx, self.dy
        self.dx, self.dy = was[0] + dx, was[1] + dy
        yield
        self.dx, self.dy = was

    def moved(self, box, area=False):
        x0, y0, x1, y1 = box
        if area:
            return x0 and x0 + self.dx, y0 and y0 + self.dy, x1 if x1 == W else x1 + self.dx, y1 if y1 == H else y1 + self.dy
        return x0 + self.dx, y0 + self.dy, x1 + self.dx, y1 + self.dy

    def put(self, col, at, mask):
        self.paste(col, (at[0] + self.dx, at[1] + self.dy), mask)

    def paste(self, col, at, mask):
        dark, light = self.both(col)
        self.img.paste(dark, at, mask)
        self.day.paste(light, at, mask.point(lambda v: 0 if v < 10 else 255 if v > 245 else v))     # scaling down leaves a trace beside each edge: on white it is seen

    def box(self, x0, y0, x1, y1, fill=None, edge=None, rad=0, width=1):
        """x1, y1 are the last pixels inside, like the measured numbers"""
        s = self.SS
        x0, y0, x1, y1 = self.moved((x0, y0, x1, y1))
        w, h = x1 - x0 + 1, y1 - y0 + 1
        m = Image.new("L", (w * s, h * s), 0)
        d = ImageDraw.Draw(m)
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), rad * s, fill=255)
        if edge:
            self.paste(edge, (x0, y0), m.resize((w, h), Image.LANCZOS))
            i = width * s
            m = Image.new("L", (w * s, h * s), 0)
            ImageDraw.Draw(m).rounded_rectangle((i, i, w * s - 1 - i, h * s - 1 - i),
                                                max(rad - width, 0) * s, fill=255)
        if fill or edge:
            self.paste(fill or PANEL, (x0, y0), m.resize((w, h), Image.LANCZOS))

    def poly(self, points, fill):
        s = self.SS
        m = Image.new("L", (W * s, H * s), 0)
        ImageDraw.Draw(m).polygon([((x + self.dx) * s, (y + self.dy) * s) for x, y in points], fill=255)
        self.paste(fill, (0, 0), m.resize((W, H), Image.LANCZOS))

    def text(self, x, y, s, face, size, col=WHITE, align=0, track=0.0):
        """y = baseline; track = extra space between letters, px. Capitals are a whole number of rows high"""
        y, size = round(y), rows_high(face, size)
        x -= (length(face, size, s) + track * (len(s) - 1)) * align / 2
        left, up = int(x) - 2, int(size) + 2
        w = int(length(face, size, s) + track * len(s)) + 6
        letters = [(x - left + track * i + length(face, size, s[:i + 1]) - length(face, size, c), up, c) for i, c in enumerate(s)]
        self.put(col, (left, y - up), ink(w, up + int(size / 2) + 2, face, size, letters))

    def button(self, x0, y0, x1, y1, lines, size=10, fill=BUTTON, edge=None, col=WHITE, track=0.6, rad=3, lead=12):
        self.box(x0, y0, x1, y1, fill, edge, rad, 2 if edge else 1)
        if col is WHITE and not isinstance(fill, Tone):
            col = ON
        cap = round(size * CAPITAL)
        y = (y0 + y1 + 1 + cap) / 2 - lead * (len(lines) - 1) / 2
        for ln in lines:
            self.text((x0 + x1 + 1) / 2, y, ln, "bold", size, col, 1, track)
            y += lead

    def touch(self, box, spot=None, key=None, strip=None, choice=None, page=None, eye=False, shift=0, pad=None, lines=None, filters=None, menu=None, hold=0, grow=4, area=None):
        """box (last pixels inside) answers like the firmware's button at spot, or like a key; or it sets
        choice = (setting, value), or opens a page of ours (page = 1..7, see PADS) or closes it (0), or hides the title (eye), or changes the key (shift:
        what, see shift.c). pad = (what, which, for a loop: LOOPSIZE): one of the pads. lines = (what, which): a part of a list,
        see LINES. filters = (what, which): a part of TRACK FILTER, see F_FUNNEL. menu: a part of that one, see MENU. hold: with spot, the page that opens when it is held. area: where a finger counts,
        if not grow pixels around the box"""
        area = area and self.moved(area, True)
        box = self.moved(box)
        x0, y0, x1, y1 = box[0], box[1], box[2] + 1, box[3] + 1
        area = area or (max(x0 - grow, 0), max(y0 - grow, 0), min(x1 + grow, W), min(y1 + grow, H))
        kind = 11 if menu is not None else 10 if filters else 9 if lines else 8 if pad else 1 if spot else 2 if key else 3 if strip else 4 if choice else 6 if eye else 7 if shift else 5
        key = key or choice or pad or lines or filters or (menu or hold, page or shift)
        x, y, wide = strip or (*(spot or (0, 0)), 0)
        if pad:
            *key, wide = pad if len(pad) == 3 else (*pad, 0)
        self.hits.append((*area, x0, y0, x1, y1, x, y, wide, kind, *key))

    def lamp(self, which, box, off, on):
        """off() and on() draw the two looks inside box (x0, y0, x1, y1)"""
        keep = self.img.copy(), self.day.copy()
        on()
        x0, y0, x1, y1 = self.moved(box)
        self.lamps.append((LAMPS[which], x0, y0, *(i.crop((x0, y0, x1 + 1, y1 + 1)) for i in (self.img, self.day))))
        self.img, self.day = keep
        off()

    def live(self, source, x, y, box, face, size, col=WHITE, align=0, track=0):
        """box: where the text may be, cut down to the rows letters can reach"""
        x0, y0, x1, y1 = self.moved(box)
        x, y = x + self.dx, y + self.dy
        up, down = reach(face, rows_high(face, size), "A\u00c0bgjpqy|_" if source in WORDS else NUMBERS)[1::2]
        box = (x0 & ~1, max(y0, y + math.floor(up) - 1), x1 + 1 & ~1, min(y1, y + math.ceil(down) + 1))
        key = (face, size, track)
        if key not in self.fonts:
            self.fonts.append(key)
        self.fields.append((SOURCES[source], self.fonts.index(key), align, x, y, box, self.both(col)))

    def switch(self, x, y, name, setting, options, under=BODY, wide=60, high=42):
        """one row of buttons of which one is lit: options = (text, value) or (text, value, colours of a small picture)...,
        under the name"""
        n = len(options)
        self.text(x + 1, y, name, "regular", 11, SOFT)
        top = y + 8
        self.box(x, top, x + (wide + 1) * n - 2, top + high - 1, BUTTON, None, 4)
        for i, (text, value, *stripes) in enumerate(options):
            x0 = x + (wide + 1) * i
            if i:
                self.box(x0 - 1, top, x0 - 1, top + high - 1, under)
            if stripes:
                left, n, full = x0 + 12, len(stripes[0]), 34
                self.box(left - 1, top + high // 2 - 13, left + full, top + high // 2 - 4, BLACK)
                for k, colour in enumerate(stripes[0]):         # never as much red as blue: greys change when it is lit
                    self.box(left + k * full // n, top + high // 2 - 12, left + (k + 1) * full // n - 1, top + high // 2 - 5, colour)
                self.text(x0 + wide / 2, top + high // 2 + 12, text, "regular", 10, WHITE, 1, 0.5)
            else:
                self.text(x0 + wide / 2, top + (high + 8) / 2, text, "regular", 11.5, WHITE, 1, 0 if len(text) > 8 else 0.7)
            self.choice(setting, value, x0, top, wide, high, under, area=(x0 - (x0 > 0), top - 20, x0 + wide, top + high + 17))

    def choice(self, setting, value, x, y, w, h, under=BODY, upto=False, area=None):
        self.choices.append((SETTINGS[setting], value, upto, under != BODY, x + self.dx, y + self.dy, w, h))
        self.touch((x, y, x + w - 1, y + h - 1), choice=(SETTINGS[setting], value), area=area)


# The three lines at the top right open a menu that hangs under them, as on the 1500X: they turn into a cross in a square as high as
# the bar, and it is one piece with the lines below. Sizes from a photo of one, but for the lines: 10 mm high here, for a finger.
SQUARE = 744, 1, 796, 52                        # last pixels inside, its frame included; the row under it is the menu's
DROP = 561, 53, 796, 265
MENU = "UTILITY", "LINK", "REKORDBOX", "LOAD PREVIOUS TRACK"        # what a finger touches of it: 1 to 4, see menu.c; 0 the square
RIM = Tone((184, 184, 184))


def menu_icon(s, area):
    s.touch(SQUARE, menu=0, area=area)
    for y in (16, 26, 36):
        s.box(758, y, 782, y + 1, SOFT)


def gear(s, x, y, col=WHITE):
    """an outline with eight teeth, and a ring in it, their middle at x, y"""
    k, n = 8, 24
    m = Image.new("L", (n * k, n * k), 0)
    d = ImageDraw.Draw(m)
    dot = lambda r, fill: d.ellipse([(n / 2 - r) * k, (n / 2 - r) * k, (n / 2 + r) * k, (n / 2 + r) * k], fill=fill)
    for less, fill in ((0, 255), (1.5, 0)):
        for i in range(8):
            c, e = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
            d.polygon([((n / 2 + p * c - q * e) * k, (n / 2 + p * e + q * c) * k)
                       for p, q in ((less - 3, -5), (less - 2.1, less - 9.6), (2.1 - less, less - 9.6), (3 - less, -5))], fill=fill)
        dot(7.2 - less, fill)
    dot(3.6, 255)
    dot(2.1, 0)
    s.put(col, (x - n // 2, y - n // 2), marks.narrow(m).resize((n, n), Image.BOX))


def sign(s, x, y, draw, col=WHITE):
    """a picture of marks.py as large as the gear, its middle at x, y"""
    n = 26 if draw is marks.rekordbox else 24
    s.put(col, (x - n // 2, y - n // 2), marks.drawn(draw, n))


def build_menu():
    """only what is inside SQUARE and DROP is ever seen of it"""
    p = Screen(BODY)
    x0, y0, x1, y1 = SQUARE
    p.box(x0, y0, x1, DROP[1], RIM)
    p.box(x0 + 1, y0 + 1, x1 - 1, y1, BUTTON)
    x, y, r, thick = (x0 + x1 + 1) / 2, (y0 + DROP[1] + 1) / 2, 11.5, .75
    for a in (1, -1):
        p.poly([(x + e * r + f * thick, y + a * (e * r - f * thick)) for e, f in ((-1, -1), (-1, 1), (1, 1), (1, -1))], WHITE)
    p.touch(SQUARE, menu=0, area=(x0 - 4, 0, W, DROP[1]))
    x0, y0, x1, y1 = DROP
    p.box(*DROP, RIM)
    high = (y1 - y0) // len(MENU)
    for i, name in enumerate(MENU):
        top = y0 + 1 + i * high
        p.box(x0 + 1, top, x1 - 1, top + high - 2, BUTTON)
        middle = top + (high - 1) // 2
        if name == "UTILITY":
            gear(p, x0 + 24, middle)
        else:
            sign(p, x0 + 24, middle, {"LINK": marks.decks, "REKORDBOX": marks.rekordbox, "LOAD PREVIOUS TRACK": marks.before}[name])
        p.text(x0 + 47, middle + 5, name, "medium", 14.5, WHITE, 0, 0.25)
        p.touch((x0 + 1, top, x1 - 1, top + high - 2), menu=i + 1, area=(x0, top - (i > 0), W, top + high - 1 + 4 * (i == len(MENU) - 1)))
    return p


def note(s, x, y, col=WHITE, high=14):
    """quaver, x = left edge, y = bottom; as high as letters whose capitals are"""
    d = 4
    im = Image.new("L", (12 * d * 2, 16 * d * 2), 0)
    p = ImageDraw.Draw(im)
    k = d * 2
    p.ellipse((0, 10.5 * k, 5 * k, 14.5 * k), fill=255)
    p.rectangle((3.8 * k, 1 * k, 5 * k, 12.5 * k), fill=255)
    p.polygon([(4.2 * k, 1 * k), (9.4 * k, 5.2 * k), (8.4 * k, 9 * k), (7.6 * k, 9 * k), (7.6 * k, 6 * k), (4.2 * k, 4.4 * k)], fill=255)
    w, h = round(12 * high / 14), round(16 * high / 14)
    s.put(col, (x, y - h + 1), im.resize((w, h), Image.LANCZOS))


def tick(s, x, y, col=WHITE, high=14):
    """in the note's place"""
    k = high / 14
    s.poly([(x + dx * k, y - 15 * k + dy * k) for dx, dy in ((0, 9), (2, 7), (4.6, 9.9), (10.4, 3), (12.2, 4.8), (4.7, 13.7))], col)


def eye(s, x, y, open_):
    """17 x 9 as on the 1500X, its middle at x, y: the title is seen, or it is not (then with a line across it, 21 x 13)"""
    k, w, h = 8, 21, 13
    m = Image.new("L", (w * k, h * k), 0)
    d = ImageDraw.Draw(m)
    dot = lambda cx, cy, r, col: d.ellipse([v * k for v in (w / 2 + cx - r, h / 2 + cy - r, w / 2 + cx + r, h / 2 + cy + r)], fill=col)
    end, lid, side = 2.4, 2.1, 6.1                              # two flat arcs that meet at the sides, drawn with a round pen: no sharp corners
    r = (side ** 2 + lid ** 2) / 2 / lid
    for i in range(-61, 62):
        for up in (-1, 1):
            dot(i / 10, up * (math.sqrt(r * r - i * i / 100) - r + lid), end, 255)
    dot(0, 0, 3, 0)
    dot(0, 0, 1.7, 255)
    if not open_:
        d.line([v * k for v in (3.6, h - .4, w - 2.4, 0.4)], fill=0, width=round(3.4 * k))
        d.line([v * k for v in (3, h - 1, w - 3, 1)], fill=255, width=round(1.5 * k))
    s.put(WHITE if open_ else ORANGE, (x - w // 2, y - h // 2), m.resize((w, h), Image.LANCZOS))


def corner(s):
    """top left: the stick the track is on. Opens the list of the one that is in this player"""
    s.box(0, 0, W - 1, 52, PANEL)
    s.night = True
    s.box(0, 0, 53, 52, USB)
    s.box(0, 0, 13, 13, BLACK)
    s.live("source", 7, 11, (1, 1, 13, 13), "bold", 12, WHITE, 1)               # the player whose stick it is
    # as on the 1500X, but for its sign for ejecting: a finger here opens the list, and it is a key of the player that ejects
    def sixteen():
        """steps from the ground to white are enough: a screen has 256 colours"""
        for im in (s.img, s.day):
            part = im.crop((14, 11, 44, 47))
            at = part.getchannel("G").point(lambda g: round((g - USB[1]) * 15 / (255 - USB[1])) * 17 if g > USB[1] else 0)
            im.paste(Image.composite(Image.new("RGB", part.size, ON), Image.new("RGB", part.size, USB), at), (14, 11))
    def stick():
        s.put(WHITE, (17, 13), marks.drawn(marks.stick, 20))
        s.text(27, 43, "USB", "regular", 10, WHITE, 1, 0.3)
        sixteen()
    def others():
        sign(s, 27, 24, marks.decks)
        s.text(27, 43, "LINK", "regular", 10, WHITE, 1, 0.3)
        sixteen()
    s.lamp("over link", (14, 11, 43, 46), stick, others)
    s.night = False
    s.touch((0, 0, 53, 52), (51, 262), grow=0)


def tempo_range(s, box):
    """+-6 has a green edge, +-10 a red one, +-16 a grey one, WIDE is all red, as on Pioneer's later players"""
    def looks(name, col, fill=BUTTON, ink=None):
        return lambda: s.button(*box, [name], 13, fill=fill, edge=col, col=ink or col, track=0.2)
    s.lamp("range 6", box, lambda: s.button(*box, [], fill=BUTTON), looks("\u00b16", RANGE_GREEN))
    s.lamp("range 10", box, lambda: None, looks("\u00b110", RANGE_RED))
    s.lamp("range 16", box, lambda: None, looks("\u00b116", RANGE_GREY))
    s.lamp("range wide", box, lambda: None, looks("WIDE", RANGE_WIDE, RANGE_WIDE, (24, 10, 6)))


def build():
    s = Screen()
    s.fonts = [LETTERS, TITLE]
    # ---- top bar
    corner(s)
    s.box(62, 6, 101, 46, NOCOVER)                              # for a track without a cover: cover.c draws it here
    note(s, 77, 34, NOTHING)
    # where the title and what is under it stand beside the cover is measured on a picture of the 1500X; that ends with the cover
    s.lamp("tagged", (110, 8, 125, 25), lambda: note(s, 111, 24, high=14), lambda: tick(s, 111, 24, high=14))       # it is in the tag list
    s.live("title", 129, 25, (126, 2, 516, 34), *TITLE[:2], track=TITLE[2])
    s.live("length", 119, 47, (118, 34, 164, 52), "regular", 15)
    s.box(168, 38, 168, 44, EDGE)
    s.live("bpm", 206, 47, (172, 34, 206, 52), "regular", 15, align=2)
    s.live("bpm10", 206, 47, (206, 34, 230, 52), "regular", 15)
    s.lamp("with key", (232, 38, 233, 44), lambda: None, lambda: s.box(232, 38, 232, 44, EDGE))
    s.live("key", 246, 47, (244, 34, 330, 52), "regular", 15)
    s.lamp("title hidden", (488, 33, 509, 46), lambda: eye(s, 498, 39, True), lambda: eye(s, 498, 39, False))
    s.touch((488, 33, 509, 46), eye=True, area=(452, 14, 517, 57))
    x, w = 519, 72                                              # what is not needed while one plays is in the menu, or on the lists' screen
    for name, at in (("BROWSE", (165, 37)), ("INFO", (433, 37)), ("PERFORM", None)):
        area = x - 2, 0, x + w + 1, 57
        if name == "PERFORM":                                   # a page of ours, see build_pads()
            s.touch((x, 6, x + w - 1, 46), page=PERFORM, area=area)
            s.lamp("pads", (x, 6, x + w - 1, 46), lambda: s.button(x, 6, x + w - 1, 46, [name], 10.5, track=0.3),
                   lambda: s.button(x, 6, x + w - 1, 46, [name], 10.5, fill=BLUE, track=0.3))
        else:
            s.touch((x, 6, x + w - 1, 46), at, area=area, hold=2 if name == "INFO" else 0)
            s.button(x, 6, x + w - 1, 46, [name], 10.5, track=0.3)
        x += w + 3
    menu_icon(s, (743, 0, W, 57))
    # ---- phase row. From here to the info row it is dark in both themes, as what the waveforms are drawn on
    s.night = True
    with s.inside(SIDES, 0):
        def call(looping):                                          # in a loop the same two buttons halve and double it
            s.text(43.5, 65, "LOOP" if looping else "CALL", "bold", 9, ORANGE if looping else GREY, 1, 0.6)
            for x, d, size in ((6, -1, "1/2X"), (45, 1, "2X")):
                s.box(x, 70, x + 35, 104, BUTTON, ORANGE if looping else None, 5)
                c = x + 18
                if looping:
                    s.text(c, 91, size, "bold", 12, WHITE, 1, 0.2)
                else:
                    s.poly([(c - 5 * d, 80), (c - 5 * d, 94), (c + 6 * d, 87)], WHITE)
        s.touch((6, 70, 41, 104), (675, 264), area=(0, 57, 44, 112))
        s.touch((45, 70, 80, 104), (748, 264), area=(44, 57, 91, 112))
        s.lamp("looping", (6, 56, 80, 104), lambda: call(False), lambda: call(True))
    def leader(who):                                            # which player, or what, is the tempo master
        s.box(100, 63, 114, 77, ORANGE, None, 1)
        if who == "mixer":                                      # three faders
            for x, y in ((103, 71), (107, 66), (111, 69)):
                s.box(x, 65, x, 75, BLACK)
                s.box(x - 1, y, x + 1, y + 1, BLACK)
        else:
            s.text(107.5, 75, "R" if who == "rekordbox" else str(who), "bold", 13, BLACK, 1)
    for who in (1, 2, 3, 4, "mixer", "rekordbox"):
        s.lamp(f"master is {who}", (100, 63, 114, 77), lambda: None, lambda: leader(who))
    def seen(who):                                              # whose waveform it is, when that is not the master
        s.box(100, 63, 114, 77, BLACK, EDGE, 1)
        s.text(107.5, 75, str(who), "bold", 13, WHITE, 1)
    for who in (1, 2, 3, 4):
        s.lamp(f"shows {who}", (100, 63, 114, 77), lambda: None, lambda: seen(who))
    for y, name, label, col in ((77, "masterbars", "masterlabel", ORANGE), (99, "bars", "barslabel", SKY)):
        s.live(name, 119, y, (118, y - 15, 156, y + 2), "counter", 18, col)
        s.live(label, 158, y, (158, y - 15, 194, y + 2), "regular", 9.8, col)
    for i in range(4):                                          # the beats of the bar: the master's, ours
        x = PLAYHEAD + 101 * i
        for y, dim in ((63, (104, 56, 18)), (85, (28, 60, 92))):
            s.box(x, y, x + 96, y + 14, (8, 10, 10), dim, 2)
        edge = RED if not i else ORANGE
        s.lamp(f"master beat {i + 1}", (x, 63, x + 96, 77), lambda: None, lambda: s.box(x, 63, x + 96, 77, (24, 24, 24), edge, 2, 2))
        s.lamp(f"beat {i + 1}", (x, 85, x + 96, 99), lambda: None,
               lambda: s.box(x, 85, x + 96, 99, *(((176, 16, 16), RED) if not i else (BLUE, SKY)), 2, 2))
        if i:
            s.lamp(f"beat {i + 1}, master", (x, 85, x + 96, 99), lambda: None, lambda: s.box(x, 85, x + 96, 99, AMBER, ORANGE, 2, 2))
    # ---- waveform. The playhead's ends, above and under it
    s.box(PLAYHEAD - 1, WAVE[0] - 3, PLAYHEAD, WAVE[1] + 2, WHITE)
    with s.inside(-SIDES, -ENDS):
        def turns(grid):                                            # what the rotary selector does when it is turned
            s.box(723, 316, 793, 330, BLACK)
            for name, x, w, on in (("ZOOM", 723, 33, not grid), ("GRID", 761, 30, grid)):
                if on:
                    s.box(x, 316, x + w - 1, 330, BLACK, BLUE)
                s.text(x + w / 2, 327, name, "medium", 9, SKY if on else DIM, 1, 0.5)
    with s.inside(0, -ENDS):
        s.live("apart", PLAYHEAD - 1, 327, (PLAYHEAD - 2, 314, PLAYHEAD + 120, 332), "regular", 11, WHITE, 0, 0.3)       # our beat after the other player's
    with s.inside(-SIDES, -ENDS):
        s.lamp("grid", (723, 316, 793, 330), lambda: turns(False), lambda: turns(True))
    with s.inside(SIDES, -ENDS):
        # another key: only there after a finger on the key. The buttons are flat, a finger may land well above them
        def steps():
            for x, plus in ((73, False), (155, True)):
                s.box(x, 313, x + 35, 334, BUTTON, None, 3)
                s.box(x + 12, 323, x + 23, 324, WHITE)
                if plus:
                    s.box(x + 17, 318, x + 18, 329, WHITE)
        s.lamp("keys", (73, 313, 190, 334), lambda: None, steps)
        s.live("shift", 132, 329, (110, 315, 154, 333), "regular", 14, WHITE, 1)
        for name, look in (("none", dict(fill=FLAT, col=DIM)), ("off", {}), ("on", dict(fill=BLUE))):
            s.lamp(f"key sync {name}", (6, 313, 69, 334), lambda: None, lambda: s.button(6, 313, 69, 334, ["KEY SYNC"], 9.5, track=0.2, **look))
    s.touch((244, 34, 329, 50), shift=1, area=(228, 14, 400, 57))
    with s.inside(SIDES, -ENDS):
        for what, x0, x1, left, right in ((4, 6, 69, 0, 71), (2, 73, 108, 71, 113), (5, 110, 153, 113, 152), (3, 155, 190, 152, 214)):
            s.touch((x0, 313, x1, 334), shift=what, area=(left, 284, right, 337))
        # ---- info row
        s.night = False
    s.box(0, ROWS, W - 1, H - 1, PANEL)
    with s.inside(SIDES, -ENDS):
        s.box(6, 344, 53, 391, PANEL, EDGE)
        s.text(30, 359, "PLAYER", "regular", 9.5, WHITE, 1, 0.5)
        s.live("player", 30, 383, (10, 363, 50, 388), "regular", 24, WHITE, 1)
        s.lamp("single", (70, 350, 120, 361), lambda: s.text(95, 359, "TRACK", "regular", 9.5, WHITE, 1, 0.5), lambda: s.text(95, 359, "SINGLE", "regular", 9.5, WHITE, 1, 0.5))
        s.live("track", 95, 381, (72, 364, 118, 384), "regular", 20, WHITE, 1, 1)
        def sign(y, text, col):
            s.box(145, y, 217, y + 16, PANEL, col, 2)
            s.text(181.5, y + 12, text, "regular", 9.8, col, 1, 0.3)
        s.lamp("autohot", (145, 349, 217, 365), lambda: None, lambda: sign(349, "A.HOT CUE", WHITE))
        s.lamp("autohot on", (145, 349, 217, 365), lambda: None, lambda: sign(349, "A.HOT CUE", RED))
        s.lamp("autocue", (145, 370, 217, 386), lambda: None, lambda: sign(370, "A.CUE", WHITE))
    with s.inside(0, -ENDS):
        def clock(played):
            for name, x, on in (("REMAIN", 250, not played), ("/", 293, False), ("TIME", 300, played)):
                s.text(x, 352, name, "regular", 9.5, WHITE if on else DIM, 0, 0.4)
        s.lamp("time played", (249, 343, 331, 354), lambda: clock(False), lambda: clock(True))
        s.live("remain", 247, 390, (244, 357, 348, 396), "light", 42, WHITE)
        s.live("ms", 350, 390, (348, 357, 398, 396), "regular", 19, WHITE)
        s.touch((244, 343, 398, 391), choice=(SETTINGS["time"], OTHER), area=(228, 337, 403, 396))
    with s.inside(-SIDES, -ENDS):
        s.box(411, 344, 603, 391, PANEL, EDGE, 3)
        s.live("slider", 417, 356, (416, 345, 491, 359), "regular", 9.5, WHITE, 0, 0.5)    # or the word TEMPO
        s.live("tempo", 479, 382, (414, 363, 480, 386), "light", 20, WHITE, 2)
        s.text(481, 382, "%", "light", 10)
        tempo_range(s, (492, 353, 543, 382))
        s.touch((492, 353, 543, 382), key=(0x14, 0x02), area=(411, 337, 546, 396))      # a finger on the tempo itself as well
        s.touch((548, 353, 598, 382), key=(0x14, 0x04), area=(546, 341, 607, 396))
        s.lamp("mt", (548, 353, 598, 382), lambda: s.button(548, 353, 598, 382, ["MT"], 13),
               lambda: s.button(548, 353, 598, 382, ["MT"], 13, fill=REDFILL, edge=REDEDGE))
        s.box(609, 344, 795, 391, PANEL, EDGE, 3)
        s.text(615, 356, "BPM", "regular", 9.5, WHITE, 0, 0.5)
        s.live("playbpm", 662, 384, (612, 361, 663, 389), "light", 28, WHITE, 2)
        s.live("playbpm10", 663, 384, (663, 361, 682, 389), "light", 18, WHITE)
        s.touch((684, 353, 734, 382), (675, 353), area=(678, 341, 737, 396))
        s.lamp("sync", (684, 353, 734, 382), lambda: s.button(684, 353, 734, 382, ["SYNC"], 11),
               lambda: s.button(684, 353, 734, 382, ["SYNC"], 11, fill=BLUE))
        s.touch((739, 353, 790, 382), (748, 353), area=(737, 341, W, 396))
        s.lamp("master", (739, 353, 790, 382), lambda: s.button(739, 353, 790, 382, ["MASTER"], 10, track=0.1),
               lambda: s.button(739, 353, 790, 382, ["MASTER"], 10, fill=AMBER, edge=ORANGE, track=0.1))
    with s.inside(SIDES, -ENDS):
        # ---- bottom left. The two buttons are small: a finger may land well above and under them
        def quantize(col):
            s.box(3, 399, 54, 418, PANEL, col, 3)
            s.text(9, 413, "Q", "bold", 11, col)
        s.lamp("quantize", (3, 399, 54, 418), lambda: quantize(EDGE), lambda: quantize(ORANGERED))
        s.live("beatvalue", 37, 413, (22, 401, 52, 417), "regular", 13, EDGE, 1)         # ORANGERED when it is on
        s.touch((3, 399, 54, 418), key=(0x13, 0x01), area=(0, 393, 62, 437))
        # while it is chosen with TAG TRACK and the rotary selector it has a frame, like a pad
        s.lamp("choosing", (3, 421, 54, 453), lambda: s.text(29, 430, "BEAT LOOP", "regular", 8, GREY, 1, 0.2),
               lambda: (s.box(3, 421, 54, 453, PANEL, ORANGE, 4, 2), s.text(29, 431, "BEAT LOOP", "regular", 7.5, WHITE, 1, 0.1)))
        s.live("loop", 29, 449, (8, 433, 50, 451), "regular", 18, ORANGE_INK, 1)        # grey when no loop is running
        s.lamp("slip", (3, 456, 54, 475), lambda: s.button(3, 456, 54, 475, ["SLIP"], 11),
               lambda: s.button(3, 456, 54, 475, ["SLIP"], 11, fill=BLUE))
        s.touch((3, 456, 54, 475), (51, 427), area=(0, 437, 62, H))
    # ---- the whole track. Its last columns on the right are out of reach of the original's needle search
    s.box(68, 393, W - 1, H - 1, BLACK)
    s.wave, s.over = (0, WAVE[0], W, WAVE[1]), (76, 394, 784, 474)
    s.mate = 184, 57, 800, 105                                  # another player's waveform, over the beats of the bar. It begins right after "Bars", see lane_copy()
    s.touch((76, 398, 777, 468), strip=(116, 440, 500), area=(70, 390, W, H))
    return s


# BROWSE and TAG LIST: seven lines, as many as the firmware's list has, 7.5 mm high. The strip under them is as high as the overview
LETTERS = "title", 20, 0.5                        # the font of titles in lists, the first: it has more than ASCII, see marks.py
TITLE = "title", 23, 0.5                          # that of the loaded track, the second: it has the same letters
LISTS = dict(y=120, high=39, x=72, end=776,     # the lines: first row, how high, columns
             art=72, icon=116, text=142, base=26,                       # in a line: cover (38 x 38), small picture, text, baseline
             bpm=604, bpm_end=676, key=688, key_text=700,               # the lines left of the BPM and of the key, where one ends and the other starts
             wide=520, wide_text=532,                                   # the same for another second column,
             less=396, less_text=408,                                   # and when BPM and key come after it: there, or left of the time, if that is wanted
             time=530, time_end=594,
             bar=781, bar_wide=6,                                       # where in the list it is
             head=96, head_high=24, head_base=17,                       # the names of the columns
             title=80, title_base=81, title_end=791, crumb_base=68, under_base=89,      # the list's name; or two lines, the category above it
             cats=68, sort=440, cats_x=8,                                         # the left column: where it ends and starts
             mark=29)                                                             # the small pictures of a line stand on this row of it
CATS = [96 + 298 * k // 7 for k in range(8)]   # its seven places
HEADS, LABELS, SMALL, LARGE, BIG = ("regular", 14, 0), ("bold", 8.6, 0.1), ("marks", 20, 0), ("marks", 24, 0), ("note", 64, 0)      # the last one: only that, where INFO has no cover
ODD, EVEN, LIT, CHOSEN, HAIR = Tone((33, 33, 33), (230, 230, 230)), BODY, BLUE, Tone((99, 99, 99), (230, 219, 206)), Tone((72, 72, 72), (206, 206, 206))
BAND, NAMES = Tone((49, 49, 49), (214, 214, 214)), Tone((150, 150, 150), (98, 98, 98))          # the row of the columns' names, and these
CASE, CASES = Tone((33, 33, 33), (247, 247, 247)), Tone(BLACK, (222, 222, 222))                 # a category in the left column, and between two
GREEN, PLAYED, SORTED = Tone((72, 232, 72), (0, 132, 36)), Tone((99, 186, 99), (72, 150, 84)), Tone((84, 148, 255), (32, 92, 216))     # the loaded track, one that was played, the column a list is sorted by
ROW, CATEGORIES, SCROLL, ORDER = 1, 2, 3, 4      # what a finger touches of a list
FUNNEL = 714                                    # from this column on is TRACK FILTER's button, beside the list's name
F_FUNNEL, F_ON, F_CHECK, F_BPM, F_RANGE, F_KEY, F_RATING, F_COLOUR, F_MASTER = range(1, 10)      # and what of it a finger touches


def build_lists(s):
    """the screen of the lists. s: the playing screen, for its fonts. Lines, columns' names and categories are painted by lists.c"""
    p, g = Screen(BODY), LISTS
    p.fonts = s.fonts
    corner(p)
    p.fonts += [f for f in (HEADS, LABELS, SMALL, LARGE, BIG) if f not in p.fonts]
    w = 222
    def top(x, name, lit, spot):
        look = lambda on: lambda: (p.button(x, 6, x + w - 1, 46, [name], 10.5, fill=BLUE if on else BUTTON, track=0.3) if not on else
                                   (p.box(x, 6, x + w - 1, 46, BLUE, None, 3), p.text(x + w / 2, 27, name, "bold", 10.5, ON, 1, 0.3),
                                    p.box(x + 76, 32, x + w - 77, 43, (46, 82, 142), None, 2), p.text(x + w / 2, 41, "WAVEFORM", "medium", 8, ON, 1, 0.3)))
        p.lamp(lit, (x, 6, x + w - 1, 46), look(False), look(True))
        p.touch((x, 6, x + w - 1, 46), spot, area=(x - 2, 0, x + w + 1, 57))
    top(62, "BROWSE", "browsing", (165, 37))
    top(287, "TAG LIST", "tag list", (299, 37))
    p.box(512, 6, 512, 46, LINE_GREY)
    info = lambda on: lambda: p.button(516, 6, 733, 46, ["INFO"], 10.5, fill=BLUE if on else BUTTON, track=0.3)
    p.lamp("info", (516, 6, 733, 46), info(False), info(True))
    p.touch((516, 6, 733, 46), (433, 37), area=(513, 0, 738, 57), hold=2)
    menu_icon(p, (738, 0, W, 57))
    # ---- the list's name, and back
    p.box(0, 53, W - 1, 95, RULE)
    p.box(0, 54, W - 1, 94, PANEL)                              # its buttons begin and end where the columns under them do
    p.box(8, 58, 67, 90, BUTTON, None, 14)
    p.box(32, 58, 67, 90, BUTTON, None, 3)
    p.put(WHITE, (30, 61), marks.icon(32 + marks.ICONS.index(marks.back), 18))
    p.text(39, 87, "BACK", "bold", 8.5, WHITE, 1, 0.4)
    p.touch((8, 58, 67, 90), key=(0x13, 0x04), area=(0, 57, 74, 96))
    def funnel(on):                                             # as on the 1500X. A touch: on or off; held: the page
        p.box(720, 58, 791, 90, BLUE if on else BUTTON, None, 3)
        p.put(ON if on else WHITE, (747, 60), marks.drawn(marks.funnel, 18))
        p.text(755.5, 87, "\u2013 EDIT", "bold", 8.5, ON if on else WHITE, 1, 0.3)
    for on in (False, True):
        p.lamp("filter on" if on else "filter off", (FUNNEL, 54, W - 1, 94), lambda: None, lambda: funnel(on))
    p.touch((720, 58, 791, 90), filters=(F_FUNNEL, 0), area=(FUNNEL - 8, 54, W, 96))
    p.box(g["x"], g["head"], W - SIDES - 1, g["y"] - 1, BAND)
    p.touch((g["cats_x"], CATS[0], g["cats"], CATS[7] - 1), lines=(CATEGORIES, 0), area=(0, CATS[0], g["x"], CATS[7]))
    p.touch((g["x"], g["head"], 199, g["y"] - 1), lines=(ORDER, 0x83), area=(g["x"], g["head"] - 12, 260, g["y"]))      # "Track": by their names. Not a row further down: there is the first line
    for x, end, what in ((g["bpm"], g["key"], 0x85), (g["key"], W, 0x8B)):       # the names of the two columns: the list by them, see lists.c
        p.touch((x + 2, g["head"], min(end, W - SIDES) - 1, g["y"] - 1), lines=(ORDER, what), area=(x - 6 * (end < W), g["head"] - 12, end, g["y"] + 8))
    p.touch((g["bar"], g["y"], W - SIDES - 1, CATS[7] - 1), lines=(SCROLL, 0), area=(g["end"] - 14, g["y"] - 8, W, CATS[7]))
    p.touch((g["x"], g["y"], g["end"], CATS[7] - 1), lines=(ROW, 0), area=(g["x"], g["head"], g["end"] - 14, CATS[7]))
    # ---- the player, in one row
    p.box(196, 394, 603, H - 1, BLACK)                          # under the overview, as wide as it is copied
    with p.inside(SIDES, -ENDS):
        p.box(5, 409, 50, 454, BODY, EDGE)
        p.text(28.5, 421, "PLAYER", "regular", 9, WHITE, 1, 0.3)
        p.live("player", 28, 446, (10, 426, 47, 451), "regular", 24, WHITE, 1)
        def clock(played):
            for name, x, on in (("REMAIN", 62, not played), ("/", 105, False), ("TIME", 112, played)):
                p.text(x, 419, name, "regular", 9.5, WHITE if on else DIM, 0, 0.4)
        p.lamp("time played", (61, 410, 143, 421), lambda: clock(False), lambda: clock(True))
        p.live("remain", 59, 456, (56, 424, 174, 462), "light", 42, WHITE)
        p.touch((56, 409, 174, 461), choice=(SETTINGS["time"], OTHER), area=(52, 400, 196, H))
    with p.inside(2, -ENDS):                                    # it ends before that black
        p.lamp("quantize", (178, 432, 191, 446), lambda: p.text(185, 445, "Q", "bold", 13, LINE_GREY, 1), lambda: p.text(185, 445, "Q", "bold", 13, ORANGERED, 1))
    p.over = 204, 394, 596, 474
    p.touch((204, 398, 591, 468), strip=(116, 440, 500), area=(202, 394, 600, H))
    with p.inside(-SIDES, -ENDS):
        tempo_range(p, (613, 408, 657, 428))                  # the overview is copied up to 604
        p.lamp("mt", (662, 409, 690, 427), lambda: p.text(676, 424, "MT", "bold", 13, LINE_GREY, 1), lambda: p.text(676, 424, "MT", "bold", 13, ORANGERED, 1))
        p.live("tempo", 682, 454, (612, 434, 683, 458), "light", 20, WHITE, 2)
        p.text(684, 454, "%", "light", 10)
        p.box(700, 409, 794, 458, BODY, EDGE, 3)
        def leads(on):
            p.text(706, 421, "BPM", "regular", 9.5, WHITE, 0, 0.5)
            if on:
                p.text(788, 421, "MASTER", "bold", 9, ORANGE_INK, 2, 0.2)
        p.lamp("master", (736, 411, 790, 422), lambda: leads(False), lambda: leads(True))
        p.live("playbpm", 760, 452, (704, 426, 761, 456), "light", 28, WHITE, 2)
        p.live("playbpm10", 761, 452, (760, 426, 784, 456), "light", 18, WHITE)
    return p


def pack_lists(fonts, at):
    """at: where it will be in the file. For the dark theme, then for the light one: s16: LISTS, CATS; u8 number of a font: letters, columns' names,
    labels, small and large pictures, a big note, pad[2]; u16 colours: odd and even lines, the lit one, category that is open, letters, green ones, grey ones, lines
    between columns, panel, bar, softer letters, played tracks, the column it is sorted by, no cover and the note there, between two boxes, on the lit line: letters, green,
    played, grey ones, the row of the columns' names, these, a category, between two; u16 count; u32 where: {u8 number, letter of the pictures' fonts, category, pad, char name[16], label[12]}, in order"""
    g = struct.pack(f"<{len(LISTS)}h8h", *LISTS.values(), *CATS)
    f = bytes(map(fonts.index, (LETTERS, HEADS, LABELS, SMALL, LARGE, BIG))) + bytes(2)
    tones = (ODD, EVEN, LIT, CHOSEN, WHITE, GREEN, GREY, HAIR, PANEL, Tone((110, 110, 110)), SOFT, PLAYED, SORTED, Tone((41, 41, 41)), Tone((123, 123, 123)), BODY,
             ON, tuple(GREEN), tuple(PLAYED), tuple(GREY), BAND, NAMES, CASE, CASES)
    half = len(g + f) + 2 * len(tones) + 8
    assert half % 4 == 0 and len(tones) % 2 == 0                # lists_t would have a hole
    out = b"".join(g + f + struct.pack(f"<{len(tones)}H2HI", *(c565(t.light if day and isinstance(t, Tone) else t) for t in tones), len(marks.MARKS), 0, at + 2 * half) for day in (0, 1))
    for n, (draw, name, *cat) in sorted(marks.MARKS.items()):
        out += struct.pack("<4B16s12s", n, 32 + marks.ICONS.index(draw) if draw else 32 + len(marks.ICONS), len(cat), 0, name.encode(), cat[0].encode() if cat else b"")
    return out


ADDED, ONCE = 0x8000, 0x4000        # with a letter's width: these shapes are only what it has more than the plain one, which is drawn as well; there is one shape, for whole pixels


def added(face, size, ch, track, at, own):
    """like glyph(), but of a letter with an accent only that, if the rest is the plain letter, and of a sign one shape: a third of the bytes.
    Two of the 15 greys more or less at the edge of a stroke are the same to the eye"""
    head, whole = glyph(face, size, ch, track, at, own)
    if ch in marks.SIGNS:
        return head[:6] + struct.pack("<H", struct.unpack_from("<H", head, 6)[0] | ONCE), whole[:len(whole) // 4]
    plain, shade = chr(marks.plain(ch)), lambda im: im.point([(v * 15 + 127) // 255 for v in range(256)])
    a, b = reach(face, size, ch, own), reach(face, size, plain)
    x0, y0, x1, y1 = (math.floor(min(a[0], b[0])), math.floor(min(a[1], b[1])), math.ceil(max(a[2], b[2]) + 3 / 4), math.ceil(max(a[3], b[3])))
    pairs = [[shade(ink(x1 - x0, y1 - y0, face, size, [(q / 4 - x0, -y0, c)], f)) for c, f in ((ch, own), (plain, None))] for q in range(4)]
    if any(ImageChops.subtract(less, more).getextrema()[1] > 2 for more, less in pairs):      # the plain one has something this one has not
        return head, whole
    boxes = [v for v in (ImageChops.subtract(more, less, 1, -1).getbbox() for more, less in pairs) if v]
    left, top, right, low = min(v[0] for v in boxes), min(v[1] for v in boxes), max(v[2] for v in boxes), max(v[3] for v in boxes)
    shapes = b"".join(packed(more.crop((left, top, right, low)).tobytes()) for more, _ in pairs)
    if len(shapes) >= len(whole):
        return head, whole
    return struct.pack("<HBBbbH", at // 4, right - left, low - top, x0 + left, y0 + top, struct.unpack_from("<H", head, 6)[0] | ADDED), shapes


def more_letters(face, size, track, base):
    """(heads, shapes) of the letters beyond ASCII. base: how many bytes of shapes this font has already"""
    size, heads, bits = rows_high(face, size), b"", b""
    own = font(face, size * SHARP)
    for ch in marks.MORE:
        head, b = added(face, size, ch, track, base + len(bits), marks.letter_font(ch, size * SHARP, own))
        heads, bits = heads + head, bits + b
    return heads + bytes(8 * (128 - len(marks.MORE))), bits


def pack_letters(heads, at):
    """the letters beyond ASCII. heads: of those of the first font"""
    n = 128 - len(marks.MORE)
    table, pairs = marks.table(), marks.pairs()
    out = heads + bytes(map(marks.plain, marks.MORE)) + b"?" * n + b"".join(struct.pack("<2H", *t) for t in table)
    return struct.pack("<2HI", len(table), len(pairs), at + 8 + len(out)) + out + b"".join(struct.pack("<H2B", *t) for t in pairs)


RAINBOW = [(231, 30, 30), (243, 112, 33), (222, 222, 50), (108, 186, 69), (40, 167, 74), (72, 184, 170), (30, 98, 173), (30, 45, 110),
           (60, 36, 120), (160, 64, 120)]
ROWS = 331                                      # of the page of settings: down to the info row


def head(p, name):
    """a page's title, and what closes it"""
    p.box(0, 0, W - 1, 53, RULE)
    p.box(0, 0, W - 1, 52, PANEL)
    p.box(14, 13, 40, 39, NOCOVER, None, 13)
    for d in (-1, 1):
        p.poly([(27.5 + e * 6 * d + f * .7, 26.5 + e * 6 - f * .7 * d) for e, f in ((-1, -1), (-1, 1), (1, 1), (1, -1))], WHITE)
    p.touch((0, 0, 53, 52), page=0, area=(0, 0, 54, 53))
    p.text(57, 33, name, "medium", 19, WHITE)


CARD_TOP, CARD_HIGH, CARD_PITCH, CARDS = 59, 87, 91, 3
CARD_ART = 86, 73


def build_cards(s):
    """the page about the other players: three cards that look alike. s: the screen, for its fonts"""
    p = Screen(BODY)
    p.fonts = s.fonts
    head(p, "LINK INFO")
    template = p.fields, p.lamps
    for i in range(CARDS):
        y = CARD_TOP + i * CARD_PITCH
        if i:                                                   # only the first one's values and lamps are kept
            p.fields, p.lamps = [], []
        p.box(14, y, 785, y + CARD_HIGH - 1, SLAB, None, 4)
        with p.inside(SIDES, -1):
            p.box(16, y + 20, 63, y + 67, SLAB, EDGE)
            p.text(40, y + 35, "PLAYER", "regular", 9.5, WHITE, 1, 0.5)
            p.live("its number", 40, y + 59, (20, y + 39, 60, y + 64), "regular", 24, WHITE, 1)
        x, t = CARD_ART[0], CARD_ART[1] + i * CARD_PITCH
        p.box(x, t, x + 53, t + 57, NOCOVER)
        note(p, x + 21, t + 37, NOTHING)
        with p.inside(SIDES, -1):
            p.live("its title", 146, y + 38, (144, y + 14, 498, y + 45), *LETTERS[:2], track=LETTERS[2])
            p.live("its artist", 146, y + 65, (144, y + 48, 500, y + 71), "regular", 14, SOFT)
        with p.inside(0, -1):
            def state(plays):
                if plays:
                    p.poly([(516, y + 32), (516, y + 56), (536, y + 44)], Tone((40, 200, 70), (0, 150, 50)))
                else:
                    p.box(518, y + 34, 523, y + 53, GREY)
                    p.box(529, y + 34, 534, y + 53, GREY)
            p.lamp("plays", (514, y + 30, 537, y + 58), lambda: None, lambda: state(True))
            p.lamp("stands", (514, y + 30, 537, y + 58), lambda: None, lambda: state(False))
            p.text(566, y + 26, "BPM", "regular", 9.5, WHITE, 0, 0.5)
            p.live("its bpm", 614, y + 62, (562, y + 34, 615, y + 68), "light", 28, WHITE, 2)
            p.live("its bpm10", 615, y + 62, (614, y + 34, 634, y + 68), "light", 18, WHITE)
            p.text(656, y + 26, "KEY", "regular", 9.5, WHITE, 0, 0.5)
            p.live("its key", 656, y + 62, (654, y + 42, 708, y + 68), "regular", 18)
        with p.inside(-SIDES, -1):
            for name, text, at, fill, edge in (("is master", "MASTER", y + 13, AMBER, ORANGE), ("is synced", "SYNC", y + 46, BLUE, None)):
                p.lamp(name, (718, at, 781, at + 28), lambda: p.button(718, at, 781, at + 28, [text], 10.5, fill=FLAT, col=DIM, track=0.3),
                       lambda: p.button(718, at, 781, at + 28, [text], 10.5, fill=fill, edge=edge, track=0.3))
    p.fields, p.lamps = template
    empty = Screen(BODY)                                        # what is behind that text: no card
    empty.fonts = s.fonts
    empty.live("nobody", 400, 190, (200, 170, 600, 200), "regular", 18, GREY, 1)
    p.nobody = empty.fields[0]
    return p


TABS = "PLAY", "DISPLAY", "PLAYER"
TABS_X, TAB_WIDE = 426, 122
PAGE_X, PAGE_END, PAGE_GAP = 16, 784, 16        # what is on it, and between two settings
PAGE_ROWS, PAGE_HIGH = (76, 164, 252), 52       # its three rows: where their names stand, how high a button is


def build_page(tab):
    """the player's settings. tab: see TABS"""
    p = Screen(BODY)
    head(p, "SHORTCUT")
    p.box(TABS_X, 7, TABS_X + 3 * TAB_WIDE + 1, 47, FRAME, None, 4)
    for i, name in enumerate(TABS):
        x, on = TABS_X + 2 + TAB_WIDE * i, i == tab
        p.box(x, 9, x + TAB_WIDE - 3, 45, FRAME if on else BODY)
        p.text(x + TAB_WIDE / 2 - 1, 32, name, "bold", 13, BODY if on else WHITE, 1, 0.3)
        p.touch((x, 9, x + TAB_WIDE - 3, 45), choice=(SETTINGS["tab"], i), area=(x - 2, 0, x + TAB_WIDE - 2 if i < 2 else W, 55))

    def row(n, *parts):
        """a full row of settings: (name, setting, options, how wide its buttons are, by those of the others)"""
        y, cells = PAGE_ROWS[n], sum(len(o) * k for _, _, o, k in parts)
        one, x = (PAGE_END - PAGE_X - PAGE_GAP * (len(parts) - 1)) / cells, PAGE_X
        for name, setting, options, k in parts:
            wide = int(one * k) - 1
            p.switch(int(x), y, name, setting, options, wide=wide, high=PAGE_HIGH)
            x += one * k * len(options) + PAGE_GAP

    def numbered(*names):
        return [(n, i) for i, n in enumerate(names)]
    onoff = numbered("OFF", "ON")
    if tab == 0:
        row(0, ("Play Mode  (while paused)", "playmode", numbered("CONTINUE", "SINGLE"), 1), ("Time Mode", "time", (("REMAIN", 1), ("TIME", 0)), .9),
            ("Load Lock", "lock", onoff, .8), ("Vinyl Release", "vinyl", numbered("KNOB", "INSTANT"), .9))
        row(1, ("Auto Cue", "autocue", onoff, 1), ("Auto Cue Level", "cuelevel", numbered(*(f"\u2013{v}" for v in range(78, 35, -6)), "MEMORY"), 1))
        row(2, ("Quantize Beat Value", "quantize", (("1/8", 3), ("1/4", 2), ("1/2", 1), ("1", 0)), .8), ("Hot Cue Auto Load", "hotload", (("OFF", 0), ("rekordbox", 2), ("ON", 1)), 1))
    elif tab == 1:
        row(0, ("Waveform Color", "wave", (("BLUE", 2, [(43, 102, 178)]), ("RGB", 1, RAINBOW), ("3BAND", 0, [ON, (247, 157, 29), (30, 110, 180)])), 1),
            ("Phase Meter", "phase", numbered("WAVE", "TYPE 1", "TYPE 2"), 1), ("Key", "key", numbered("AUTO", "Am", "8A"), .9))
        row(1, ("Artist in Lists", "artists", onoff, 1), ("Time in Lists", "times", onoff, 1), ("Hot Cue Color", "hotcolour", onoff, 1),
            ("Slip Flashing", "slipflash", onoff, 1), ("On Air Display", "onair", onoff, 1))
        row(2, ("LCD Brightness", "light", [(str(i), i) for i in range(1, 6)], .9), ("Screen Saver", "saver", onoff, 1), ("Theme", "theme", numbered("DARK", "LIGHT"), 1))
    else:
        row(0, ("Player No.  (with nothing loaded)", "player", numbered("AUTO", "1", "2", "3", "4"), .9), ("Digital Out", "digital", numbered("16bit", "24bit"), 1),
            ("Power Management", "power", numbered("NEVER", "20min"), 1))
        row(1, ("MIDI Channel", "midi", [(str(i + 1), i) for i in range(16)], 1))
        y = PAGE_ROWS[2] + 8
        p.box(PAGE_X, y, PAGE_END - 1, y + PAGE_HIGH - 1, BUTTON, None, 4)
        gear(p, PAGE_X + 26, y + 26)
        p.text(PAGE_X + 50, y + 31, "UTILITY", "medium", 14, WHITE, 0, 0.3)
        p.text(PAGE_X + 136, y + 30, "Language, History Name, Link Status, Duplication, Touch Display Calibration, Version", "regular", 11.5, SOFT)
        p.poly([(PAGE_END - 26, y + 18), (PAGE_END - 26, y + 34), (PAGE_END - 16, y + 26)], WHITE)
        p.touch((PAGE_X, y, PAGE_END - 1, y + PAGE_HIGH - 1), choice=(SETTINGS["utility"], 1), area=(0, y - 10, W, ROWS))
    return p


# The player's screen is small, 0.19 mm a pixel, and its own buttons on PERFORM are 12 mm high at the least. So: two rows of
# pads of 14 x 12.5 mm, the second one for loops or for jumps, and no gap where a finger does nothing
PADS_TOP = 194                                  # from this row down, under a waveform that ends 3 rows above it
PAD_X, PAD_WIDE, PAD_HIGH, PAD_GAP = 81, 73, 66, 5
# loops: beats, the number of the firmware's key for it, and its number for a loop so long
SIZES = ("1/4", 3, 8), ("1/2", 5, 10), ("1", 7, 12), ("2", 8, 13), ("4", 10, 14), ("8", 12, 15), ("16", 15, 16), ("32", 16, 17)
JUMPS = (1, 2, 4, 8), (4, 8, 16, 32)            # beats, on two pages. The firmware's table goes on to 64, but it jumps only where it
                                                # has read the music already: 29 s ahead while it plays, 16 s while it is stopped
HOT, LOOP, JUMP, HOTPLAY, HOTDELETE, ASDRAWN = 1, 2, 3, 4, 5, 6                    # what a pad is, see pads.c
PADS, PERFORM, LASTJUMPS = 3, 6, 7              # pages: 3 with loops, 4 and 5 with jumps; 6 opens the one that was up last, or closes it; 7 the last one with jumps


def empty(img, x0, y0):                         # (of the dark theme: in the light one it is as it is drawn)
    """an empty hot cue's pad says by its greys (six bits of them) what each point is, so that pads.c can give it other colours: odd
    ones up to 17 the frame and its round corners, even ones from 6 to 24 the ground and the letter. No eye sees the difference"""
    for y, x in itertools.product(range(PAD_HIGH), range(PAD_WIDE)):
        v = img.getpixel((x0 + x, y0 + y))[1] * 63 / 255
        i, j = min(x, PAD_WIDE - 1 - x), min(y, PAD_HIGH - 1 - y)
        if min(i, j) >= 5:
            g = 6 + 2 * min(9, max(0, round((v - 6) / 2)))
        elif max(i, j) < 5 and (4.5 - i) ** 2 + (4.5 - j) ** 2 > 16:        # outside the middle of the frame's bend
            g = 0 if v < .5 else min(17, 1 + 2 * round((v - 1) / 2))
        else:
            g = 17 if v > 11.5 else 6
        red = round((g + 1) // 2 * 255 / 31)
        img.putpixel((x0 + x, y0 + y), (red, round(g * 255 / 63), red))


def build_pads(jumps):
    """PERFORM: hot cues, and loops (0) or jumps (1, 2: their two pages) under the waveform. Everything above and below stays"""
    p = Screen(BODY)
    low = PADS_TOP + PAD_HIGH + PAD_GAP
    middle = low - PAD_GAP // 2
    right = PAD_X + 8 * (PAD_WIDE + PAD_GAP)
    area = lambda x0, x1, y: (x0, PADS_TOP if y < low else middle, x1, middle if y < low else ROWS)

    def pad(i, y, what, index, draw, number=0):
        x = PAD_X + (PAD_WIDE + PAD_GAP) * i
        if what == LOOP:                                        # as on the 1500X: an orange frame
            p.box(x, y, x + PAD_WIDE - 1, y + PAD_HIGH - 1, SLAB, ORANGE, 5, 2)
        elif what == HOT:                                       # an empty one: pads.c draws those with a cue
            p.box(x, y, x + PAD_WIDE - 1, y + PAD_HIGH - 1, SLAB, LINE_GREY, 5, 2)
        else:
            p.box(x, y, x + PAD_WIDE - 1, y + PAD_HIGH - 1, BUTTON, None, 5)
        draw(x + PAD_WIDE / 2, y)
        p.touch((x, y, x + PAD_WIDE - 1, y + PAD_HIGH - 1), (748, 190), pad=(what, index, number), area=area(x - PAD_GAP // 2, x + PAD_WIDE + PAD_GAP - PAD_GAP // 2, y))

    def word(s, size, col=WHITE):
        return lambda c, y: p.text(c, y + (PAD_HIGH + round(size * CAPITAL)) / 2, s, "medium", size, col, 1)

    for i, name in enumerate("ABCDEFGH"):
        pad(i, PADS_TOP, HOT, i + 1, word(name, 31, DIM))
        empty(p.img, PAD_X + (PAD_WIDE + PAD_GAP) * i, PADS_TOP)
    for i, (name, key, number) in enumerate(SIZES if not jumps else ()):
        pad(i, low, LOOP, key, word(name, 24), number)
    for i, beats in enumerate(JUMPS[jumps - 1] if jumps else ()):   # as on the 1500X: back and forward in one frame
        x, w = PAD_X + 2 * (PAD_WIDE + PAD_GAP) * i, 2 * PAD_WIDE + PAD_GAP
        c, end = x + w // 2, low + PAD_HIGH - 1
        p.box(x, low, x + w - 1, end, BUTTON, FRAME, 5, 2)
        p.box(c - 1, low, c, end, FRAME)
        p.poly([(c - 27, low), (c + 27, low), (c + 19, low + 14), (c - 19, low + 14)], FRAME)
        for d in (-1, 1):
            for near in (4, 11):
                p.poly([(c + d * near, low + 3), (c + d * near, low + 11), (c + d * (near + 6), low + 7)], BODY)
            left, right_ = (x + 2, c - 2) if d < 0 else (c + 1, x + w - 3)
            p.text(c + d * w / 4, low + (PAD_HIGH + round(24 * CAPITAL)) / 2 + 4, str(beats), "medium", 24, WHITE, 1)
            p.touch((left, low + 2, right_, end - 2), (748, 190), pad=(JUMP, 2 * beats.bit_length() - 2 + (d > 0)),
                    area=area(x - PAD_GAP // 2 if d < 0 else c, c if d < 0 else x + w + PAD_GAP - PAD_GAP // 2, low))
    x = PAD_X - PAD_GAP - 1
    # two switches like the 1500X's, a white frame and the side that is on filled: what the hot cues do, what is under them.
    # A touch anywhere on one turns it. The upper one is drawn with neither on, pads.c fills it
    half = PAD_HIGH // 2
    for y, names, on in ((PADS_TOP, ("HOT CUE", "DELETE"), None), (low, ("LOOP", "JUMP"), jumps > 0)):
        p.box(14, y, x, y + PAD_HIGH - 1, FRAME, None, 4)
        for i, name in enumerate(names):
            top, end = y + (half if i else 2), y + (PAD_HIGH - 3 if i else half - 1)
            p.box(16, top, x - 2, end, FRAME if i == on else BODY)
            call = name == "DELETE"
            p.text((15 + x) / 2, (top + end + 9) / 2 - 4 * call, name, "bold", 10.5 if y < low else 12, BODY if i == on else WHITE, 1, 0.2)
            if call:                                            # what it does when it is held, as on the original
                p.text((15 + x) / 2, top + 26, "\u2013 CALL", "regular", 8.5, SOFT, 1, 0.2)
    p.touch((16, PADS_TOP + 2, x - 2, PADS_TOP + half - 1), (748, 190), pad=(HOTPLAY, 0), area=(0, 0, 0, 0))
    p.touch((16, PADS_TOP + half, x - 2, PADS_TOP + PAD_HIGH - 3), (748, 190), pad=(HOTDELETE, 1), area=area(0, x + 4, PADS_TOP))
    p.touch((14, low, x, low + PAD_HIGH - 1), page=PADS if jumps else LASTJUMPS, area=area(0, x + 4, low))
    if jumps:                                                   # their other page
        p.box(right + 4, low, 785, low + PAD_HIGH - 1, FRAME, None, 4)
        for i in (0, 1):
            x0 = right + 6 + 32 * i
            p.box(x0, low + 2, x0 + 31, low + PAD_HIGH - 3, FRAME if i == jumps - 1 else BODY)
            p.text(x0 + 16, low + (PAD_HIGH + round(20 * CAPITAL)) / 2, str(i + 1), "medium", 20, BODY if i == jumps - 1 else WHITE, 1)
        p.touch((right + 4, low, 785, low + PAD_HIGH - 1), page=PADS + 3 - jumps, area=area(right - PAD_GAP // 2, W, low))
    for y, name, spot in ((PADS_TOP, "MEMORY", (748, 190)), (low, "DELETE", (675, 190)))[:1 if jumps else 2]:
        p.box(right + 4, y, 785, y + PAD_HIGH - 1, BUTTON, None, 5)
        p.text((right + 790) / 2, y + 24, "CUE / LOOP", "regular", 9, SOFT, 1, 0.2)
        p.text((right + 790) / 2, y + 43, name, "bold", 11, WHITE, 1, 0.3)
        p.touch((right + 4, y, 785, y + PAD_HIGH - 1), spot, pad=(ASDRAWN, int(y == low)), area=area(right - PAD_GAP // 2, W, y))
    return p


FILTER_ROWS = 394                               # its page is only seen over a list: down to the strip under that
FILTER_TOP, FILTER_HIGH, FILTER_PITCH = 58, 78, 84


def build_filter(s):
    """TRACK FILTER: what the list is to have only. A row for each condition, 15 mm high, a finger anywhere left of its values turns it on or off"""
    p = Screen(BODY)
    p.fonts = s.fonts
    head(p, "TRACK FILTER")
    p.live("filter count", 622, 33, (440, 14, 624, 40), "regular", 18, SOFT, 2)
    def switch(on):
        p.box(640, 6, 793, 46, FRAME, None, 4)
        for i, name in enumerate(("OFF", "ON")):
            x = 642 + 75 * i
            fill = None if i != on else BLUE if on else FRAME
            p.box(x, 8, x + 74, 44, fill or BODY)
            p.text(x + 37.5, 31, name, "bold", 13, BODY if fill == FRAME else ON if fill else WHITE, 1, 0.3)
    p.lamp("filtering", (640, 6, 793, 46), lambda: switch(0), lambda: switch(1))
    p.touch((640, 6, 793, 46), filters=(F_ON, 0), area=(620, 0, W, 55))

    def sign(x, y, w, what, plus, left, right):                 # minus or plus
        p.box(x, y + 10, x + w - 1, y + FILTER_HIGH - 11, BUTTON, None, 5)
        c, m = x + w // 2, y + FILTER_HIGH // 2
        p.box(c - 9, m - 1, c + 8, m, WHITE)
        if plus:
            p.box(c - 1, m - 9, c, m + 8, WHITE)
        p.touch((x, y + 10, x + w - 1, y + FILTER_HIGH - 11), filters=(what, plus), area=(left, y - 2, right, y + FILTER_PITCH - 2))

    for i, (name, lamp, bit) in enumerate((("BPM", "by bpm", 16), ("KEY", "by key", 8), ("RATING", "by rating", 4), ("COLOR", "by colour", 2))):
        y = FILTER_TOP + FILTER_PITCH * i
        p.box(14, y, 785 if i > 1 else 630, y + FILTER_HIGH - 1, SLAB, None, 4)
        def check(on):
            p.box(24, y + 23, 55, y + 54, BLUE if on else BODY, None if on else EDGE, 4)
            if on:
                p.poly([(24 + a, y + 23 + b) for a, b in ((6, 16), (9.5, 12.5), (13.5, 16.5), (22.5, 7.5), (26, 11), (13.5, 23.5))], ON)
        p.lamp(lamp, (24, y + 23, 55, y + 54), lambda: check(False), lambda: check(True))
        p.text(66, y + 45, name, "medium", 16, WHITE, 0, 0.2)
        p.touch((14, y, 142, y + FILTER_HIGH - 1), filters=(F_CHECK, bit), area=(0, y - 2, 145, y + FILTER_PITCH - 2))
        if i == 0:
            sign(150, y, 72, F_BPM, 0, 145, 226)
            p.live("filter bpm", 267, y + 49, (226, y + 23, 308, y + 57), "light", 28, WHITE, 1)
            sign(312, y, 72, F_BPM, 1, 308, 388)
            sign(396, y, 68, F_RANGE, 0, 390, 468)
            p.live("filter range", 510, y + 46, (468, y + 27, 552, y + 55), "regular", 18, WHITE, 1)
            sign(556, y, 68, F_RANGE, 1, 552, 632)
        elif i == 1:
            sign(150, y, 72, F_KEY, 0, 145, 226)
            p.live("filter key", 267, y + 48, (226, y + 23, 308, y + 57), "regular", 24, WHITE, 1)
            sign(312, y, 72, F_KEY, 1, 308, 388)
            p.text(398, y + 31, "AND THOSE THAT GO WITH IT", "regular", 10, GREY, 0, 0.3)
            p.live("filter keys", 398, y + 59, (396, y + 37, 628, y + 67), "regular", 18, SOFT)
        elif i == 2:
            for n in range(1, 6):
                x = 150 + 126 * (n - 1)
                p.box(x, y + 10, x + 120, y + FILTER_HIGH - 11, BUTTON, None, 5)
                def star(col):
                    p.put(col, (x + 42, y + 20), marks.drawn(marks.star, 36))
                p.lamp(f"{n} stars", (x + 42, y + 20, x + 77, y + 55), lambda: star(DIM), lambda: star(Tone((255, 205, 40), (222, 142, 0))))
                p.touch((x, y + 10, x + 120, y + FILTER_HIGH - 11), filters=(F_RATING, n), area=(x - 3 - 2 * (n == 1), y - 2, x + 124 if n < 5 else W, y + FILTER_PITCH - 2))
        else:
            for n, col in enumerate(MEMORY[1:], 1):
                x = 150 + 79 * (n - 1)
                def tile(on):
                    dark = Tone((v * 2 // 5 for v in col), tuple(round(v * .3 + 178) for v in col))
                    p.box(x, y + 10, x + 72, y + FILTER_HIGH - 11, col if on else dark, WHITE if on else None, 5, 3)
                    if on:
                        p.poly([(x + 20 + a, y + 23 + b) for a, b in ((4, 16.5), (8, 12.5), (13.5, 17.5), (25, 6), (29, 10), (13.5, 25.5))], ON if n in (1, 2, 7, 8) else BLACK)
                p.lamp(f"colour {n}", (x, y + 10, x + 72, y + FILTER_HIGH - 11), lambda: tile(False), lambda: tile(True))
                p.touch((x, y + 10, x + 72, y + FILTER_HIGH - 11), filters=(F_COLOUR, 1 << n - 1), area=(x - 3 - 2 * (n == 1), y - 2, x + 76 if n < 8 else W, FILTER_ROWS))
    y, end = FILTER_TOP, FILTER_TOP + FILTER_PITCH + FILTER_HIGH - 1
    def master(on):                                             # BPM and key as the tempo master has them, from now on
        p.box(636, y, 785, end, AMBER if on else BUTTON, ORANGE if on else None, 5, 2)
        p.text(711, y + 70, "MASTER", "bold", 17, ON if on else WHITE, 1, 0.4)
        p.text(711, y + 90, "PLAYER", "bold", 17, ON if on else WHITE, 1, 0.4)
        p.text(711, y + 112, "BPM AND KEY", "regular", 10, ON if on else SOFT, 1, 0.3)
    p.lamp("follows", (636, y, 785, end), lambda: master(False), lambda: master(True))
    p.touch((636, y, 785, end), filters=(F_MASTER, 0), area=(633, 55, W, end + 4))
    return p


def lit_look(day):
    """a button is grey: what is under it, its fill, its letters, and what is between them. Lit, its fill is blue. By the greys of the dark theme, for both"""
    out = []
    for under in (BODY, PANEL):
        for g in range(64):
            v, low = g * 255 / 63, under[0]
            beside = under.light if day else tuple(under)
            a, b, t = (beside, BLUE, (v - low) / (BUTTON[0] - low)) if v <= BUTTON[0] else (BLUE, ON, (v - BUTTON[0]) / (255 - BUTTON[0]))
            if v < low - 2:                                     # darker than what is under it: a black edge, it stays
                a, b, t = BLACK, BLUE if day else (low,) * 3, v / low
            t = min(max(t, 0), 1)
            if abs(v - BUTTON[0]) < 2.1:                        # the fill itself, as 6 bits have it
                t, a = 0, BLUE
            out.append(c565([round(x + (y - x) * t) for x, y in zip(a, b)]))
    return out


def page_head(p, pic, hits, top=0, high=ROWS):
    """pic, hits: where they will be in the file; top: the first row it covers, high: the one after its last"""
    return struct.pack("<2I4H256H", pic, hits, high, len(p.choices), len(p.hits), top, *lit_look(0), *lit_look(1))


def pack_page(p, at, high=ROWS):
    """at: where it will be in the file"""
    size = 16 + 512 + 12 * len(p.choices)
    pic = picture(p, high)
    return page_head(p, at + size, at + size + len(pic), 0, high) + b"".join(struct.pack("<4B4H", *c) for c in p.choices) + pic + pack_hits(p)


def pack_hits(p):
    return b"".join(struct.pack("<10hH3B3x", *h) for h in p.hits)


def pack_pads(pages, at):
    """pages that are half the same: as one picture, for rows that look alike to be there once. And where each is"""
    n = len(pages)
    tall = Screen()
    tall.img, tall.day = (Image.new("RGB", (W, n * ROWS)) for _ in "12")
    for i, p in enumerate(pages):
        tall.img.paste(p.img, (0, i * ROWS))
        tall.day.paste(p.day, (0, i * ROWS))
    pic = picture(tall, n * ROWS)
    colours, *rows = struct.unpack_from(f"<{1 + n * ROWS}I", pic)
    more, each = 4 * (n - 1), 4 * (1 + ROWS)                    # each page has a table of its own, and all of it is that much further on
    tables = b"".join(struct.pack(f"<{1 + ROWS}I", *(v + more - each * i for v in (colours, *rows[i * ROWS:(i + 1) * ROWS]))) for i in range(n))
    pic = tables + pic[4 * (1 + n * ROWS):]
    hits, size = [pack_hits(p) for p in pages], 16 + 512
    at_hits = [at + n * size + sum(map(len, hits[:i])) for i in range(n + 1)]
    heads = b"".join(page_head(p, at_hits[n] + each * i, at_hits[i], PADS_TOP) for i, p in enumerate(pages))
    return heads + b"".join(hits) + pic, [at + size * i for i in range(n)]


def c565(c):
    return (c[0] * 31 + 127) // 255 << 11 | (c[1] * 63 + 127) // 255 << 5 | (c[2] * 31 + 127) // 255


def colour_numbers(img, day, most=256):
    """{(dark, light): its number}, no more than most, and the two lists. What there is too much of, the light theme gets a colour next to it"""
    count = collections.Counter(zip(map(c565, img.get_flattened_data()), map(c565, day.get_flattened_data())))
    split = lambda c: (c >> 11, c >> 6 & 31, c & 31)
    apart = lambda a, b: sum((x - y) ** 2 for x, y in zip(split(a), split(b)))
    use = {c: c for c in count}
    def same(c):
        while use[c] != c:
            c = use[c]
        return c
    kept = sorted(count)
    if len(kept) > most:
        pairs = sorted((apart(a[1], b[1]), a, b) for _, g in itertools.groupby(kept, lambda c: c[0]) for a, b in itertools.combinations(list(g), 2))
        left = len(kept)
        for far, a, b in pairs:
            a, b = same(a), same(b)
            if left == most:
                break
            if a != b:
                a, b = sorted((a, b), key=lambda c: -count[c])
                use[b] = a
                left -= 1
        assert left <= most and far <= 12, f"{left} colours, the last ones {far} apart"
    kept = sorted(c for c in kept if same(c) == c)
    number = {c: i for i, c in enumerate(kept)}
    return {c: number[same(c)] for c in count}, [c[0] for c in kept], [c[1] for c in kept]


def picture(p, high=H):
    """both themes in one: u32 where its colours are, u32[high] where each row is, all from its own start; rows of {u8 so many, u8 colour};
    u16 colours[2][256]"""
    for i in (p.img, p.day):                                    # the firmware blackens this one in one of the display's two pictures, every time: so it is black in both
        i.putpixel((1, 1), BLACK)
    number, dark, light = colour_numbers(p.img.crop((0, 0, W, high)), p.day.crop((0, 0, W, high)))
    px, day, rows, runs, seen = p.img.load(), p.day.load(), [], b"", {}
    for y in range(high):
        row = b""
        for c, g in itertools.groupby(number[c565(px[x, y]), c565(day[x, y])] for x in range(W)):
            n = len(list(g))
            while n:
                row += struct.pack("<BB", min(n, 254), c)
                n -= min(n, 254)
        if row not in seen:                     # many rows look alike
            seen[row] = 4 * (1 + high) + len(runs)
            runs += row
        rows.append(seen[row])
    runs += bytes(-len(runs) % 4)               # what comes after it has 32-bit words
    return (struct.pack(f"<{1 + high}I", 4 * (1 + high) + len(runs), *rows) + runs +
            struct.pack("<512H", *dark, *[0] * (256 - len(dark)), *light, *[0] * (256 - len(light))))


def coverage(im):
    """4 bits a pixel, a whole number of 32-bit words"""
    return packed([(v * 15 + 127) // 255 for v in im.tobytes()])


def packed(a):
    """values 0..15, two in a byte"""
    a = list(a)
    a += [0] * (len(a) & 1)
    b = bytes(a[i] | a[i + 1] << 4 for i in range(0, len(a), 2))
    return b + bytes(-len(b) % 4)


def glyph(face, size, ch, track, at, own=None):
    """(head, shapes) of a letter in a font for words: four times, each a quarter of a pixel further right. own: see ink(). at: how many bytes of shapes are before it"""
    x0, y0, x1, y1 = reach(face, size, ch, own)
    x0, y0, x1, y1 = math.floor(x0), math.floor(y0), math.ceil(x1 + 3 / 4), math.ceil(y1)
    w, h, b = x1 - x0, y1 - y0, b""
    if ch == " " or w <= 0 or h <= 0:
        w = h = x0 = y0 = 0
    for q in range(4 if w else 0):
        b += coverage(ink(w, h, face, size, [(q / 4 - x0, -y0, ch)], own))
    return struct.pack("<HBBbbH", at // 4, w, h, x0, y0, round((length(face, size, ch, own) + track) * 64)), b


PLAINLY = ["-liga", "-clig", "-dlig"] if features.check("raqm") else None       # f and i stay two letters


def kerning(face, size):
    """how much closer or wider two letters stand than their widths say, see step() in ui.c. Equal rows and columns are there once"""
    f, letters = font(face, 1000), [chr(c) for c in range(32, 127)] + ["\u2026"]
    alone, scale = [f.getlength(c) for c in letters], size * WIDE.get(face, HEROS_WIDE) * 64 / 1000
    rows = [tuple(max(-128, min(127, round((f.getlength(a + b, features=PLAINLY) - alone[i] - alone[j]) * scale))) if face == "title" or not (a + b).isdigit() else 0
                  for j, b in enumerate(letters)) for i, a in enumerate(letters)]
    kinds = sorted(set(rows))
    columns = list(zip(*kinds))
    across = sorted(set(columns))
    out = struct.pack("<I", len(across)) + bytes(map(kinds.index, rows)) + bytes(map(across.index, columns)) + b"".join(struct.pack(f"{len(across)}b", *k) for k in zip(*across))
    return out + bytes(-len(out) % 4)


def pictures(size, count=len(marks.ICONS)):
    """the font of small pictures, or of the first of them: each a square whose lower edge is on the baseline"""
    heads, bits = b"", b""
    for i in range(96):
        if i < count:
            heads += struct.pack("<HBBbbH", len(bits) // 4, size, size, 0, -size, size * 64)
            bits += coverage(marks.icon(32 + i, size))
        else:
            heads += bytes(8)
    return heads, bits


def glyphs(face, size, track, numbers, words):
    """numbers: it never shows anything else; words: what it shows is read, not only looked at: its letters stand where they belong, see glyph()"""
    if face in ("marks", "note"):
        return pictures(size) if face == "marks" else pictures(size, 1)
    heads, bits, size = b"", b"", rows_high(face, size)
    digit = max(length(face, size, c) for c in "0123456789")
    for code in range(32, 128):
        ch = "\u2026" if code == 127 else "\u00b1" if code == 96 else chr(code)      # ` = plus-minus
        if words:
            head, b = glyph(face, size, ch, track, len(bits))
        else:                                                   # whole pixels, and all digits are as wide
            own = length(face, size, ch)
            adv = round((digit if ch.isdigit() else own) + track)
            x0, y0, x1, y1 = reach(face, size, ch)
            shift = (adv - track - own) / 2
            x0, y0, x1, y1 = math.floor(x0 + shift), math.floor(y0), math.ceil(x1 + shift), math.ceil(y1)
            w, h = (0, 0) if ch == " " or numbers and ch not in NUMBERS + "/" else (x1 - x0, y1 - y0)
            b = coverage(ink(w, h, face, size, [(shift - x0, -y0, ch)])) if w else b""
            if face == "counter" and ch == "-":                 # where no number is: a dash for each digit, nearly as wide, as on the 1500X
                adv, h, y0 = round(digit + track), 2, -7
                w, x0 = adv - 2, 1
                b = packed([15] * (w * h))
            head = struct.pack("<HBBbbH", len(bits) // 4, w, h, x0, y0, adv * 64)
        heads, bits = heads + head, bits + b
    return heads, bits


HEAD = 176


def shapes():
    k, out = 8, b""

    def triangle(points):
        im = Image.new("L", (13 * k, 13 * k), 0)
        ImageDraw.Draw(im).polygon([(x * k, y * k) for x, y in points], fill=255)
        return im.resize((13, 13), Image.LANCZOS).tobytes()

    for c in "ABCDEFGH":
        size = 9 / CAPITAL                                      # 9 rows high, 2 free above and under it
        x0, y0, x1, y1 = reach("bold", size, c)                 # what is seen of the letter goes in the middle, not its cell
        out += bytes(0xF0 | (v * 15 + 127) // 255 for v in ink(13, 13, "bold", size, [((13 - x0 - x1) / 2, (13 - y0 - y1) / 2, c)]).tobytes())
    for t in ([(0, 1), (13, 1), (6.5, 11.5)], [(0, 8), (13, 8), (6.5, 0)]):
        out += bytes(((v * 15 + 127) // 255) << 4 for v in triangle(t))
    return out


def look():
    out = [c565(c) for c in BANDS + [BEAT, BAR, LOOPED, BANDS[1], BANDS[2], WHITE]] + [round(256 * v) for v in STEP] + [c565(ORANGERED)]
    marks = [c565(c) for c in [STORED, ORANGE] + MEMORY + [ORANGE, SKY]] + [0]
    return (struct.pack("<20H", *out) + struct.pack("<12H", *(round(256 * w) for w in OVER + OVER_COLOUR + WAVE_COLOUR + [WAVE_ROWS]), WAVE_HEIGHT, PLAYHEAD) +
            struct.pack("<14H", *marks) + shapes() + bytes(2))


def pack_fields(fields, *imgs):
    """imgs: what is behind them in the dark theme, and in the light one. First all for that, then all for this"""
    out = b""
    for day, img in enumerate(imgs):
        for src, fo, al, x, y, box, col in fields:
            behind = {c565(c) for _, c in img.crop(box).getcolors(1 << 16)}
            assert len(behind) == 1, f"value {src}: something is drawn behind it"
            out += struct.pack("<4B6hHH", src, fo, al, 0, x, y, *box, c565(col[day]), behind.pop())
    return out


def pack_lamps(lamps, at):
    """at: where they will be in the file. u16 which, x, y, w, h, n; u32 where its picture is: u16 colours[2][n], {u8 so many, u8 colour}..."""
    at_pics = at + 16 * len(lamps)
    la, pics, seen = b"", b"", {}
    for which, x, y, im, day in lamps:
        number, dark, light = colour_numbers(im, day)
        b = struct.pack(f"<{2 * len(dark)}H", *dark, *light)
        for c, g in itertools.groupby(number[c565(im.getpixel((i, j))), c565(day.getpixel((i, j)))] for j in range(im.height) for i in range(im.width)):
            n = len(list(g))
            while n:
                b += struct.pack("<BB", min(n, 255), c)
                n -= min(n, 255)
        if b not in seen:                       # the beats look alike
            seen[b] = at_pics + len(pics)
            pics += b + bytes(-len(b) % 4)
        la += struct.pack("<6HI", which, x, y, *im.size, len(dark), seen[b])
    return la + pics


def tones():
    """what the code paints by itself, for each theme: behind everything, letters, pads, buttons, frames, dim letters, white frames, orange letters, where nothing is said, pad"""
    return struct.pack("<20H", *(c565(t.light if day else t) for day in (0, 1) for t in
                                 (BODY, WHITE, SLAB, BUTTON, LINE_GREY, DIM, FRAME, ORANGE_INK, Tone((99, 101, 99)), BODY)))


def pack_cards(p, at):
    one, none = pack_fields(p.fields, p.img, p.day), pack_fields([p.nobody], *(Image.new("RGB", (W, H), c) for c in p.both(BODY)))
    half = len(one) // 2, len(none) // 2
    fields = one[:half[0]] + none[:half[1]] + one[half[0]:] + none[half[1]:]
    head = struct.pack("<4h4H2I", CARD_TOP, CARD_HIGH, *CARD_ART, CARD_PITCH, len(p.fields) + 1, len(p.lamps), 0, at + 24, at + 24 + len(fields))
    return head + fields + pack_lamps(p.lamps, at + 24 + len(fields))


def pack_filter(p, at):
    fields = pack_fields(p.fields, p.img, p.day)
    return struct.pack("<2H2I", len(p.fields), len(p.lamps), at + 12, at + 12 + len(fields)) + fields + pack_lamps(p.lamps, at + 12 + len(fields))


def pack(s, p, k, pads, v, t, m):
    """the playing screen, the three pages of settings, that about the other players, those of pads, the lists, TRACK FILTER, the menu"""
    out, places = bytearray(HEAD), []

    def add(part):
        """at the end of the file. Where it is"""
        places.append(len(out))
        out.extend(part)
        assert len(out) % 4 == 0
        return places[-1]

    here = lambda: len(out)
    screens = [struct.pack("<7I4h", add(picture(q)), add(pack_fields(q.fields, q.img, q.day)), len(q.fields), add(pack_lamps(q.lamps, here())), len(q.lamps),
                           add(pack_hits(q)), len(q.hits), *q.over) for q in (s, v)]
    words = {f[1] for f in s.fields + k.fields + [k.nobody] + v.fields + t.fields if f[0] not in map(SOURCES.get, ONLY_NUMBERS)}
    words |= set(map(s.fonts.index, (LETTERS, TITLE, HEADS, LABELS, SMALL, LARGE, BIG)))
    fine = set(map(s.fonts.index, (LETTERS, TITLE, HEADS, LABELS))) | {f[1] for f in s.fields if f[0] in map(SOURCES.get, ("barslabel", "masterlabel", "slider", "apart"))}
    sets = [glyphs(*f, i not in words, i in fine) for i, f in enumerate(s.fonts)]
    beyond = []
    for i, f in enumerate((LETTERS, TITLE)):
        heads, more = more_letters(*f, len(sets[i][1]))
        beyond.append(heads)
        sets[i] = sets[i][0], sets[i][1] + more
    at_letters = add(pack_letters(beyond[0], here()))
    at_titles = add(beyond[1])
    tables = {}                                                 # two fonts of one size that differ only in the space between letters have the same, and the same shapes
    pairs = [tables.get(f) or tables.setdefault(f, add(kerning(*f))) if i in fine else 0 for i, f in enumerate((face, rows_high(face, size)) for face, size, _ in s.fonts)]
    at_bits = here() + len(sets) * (8 + 96 * 8)
    fo, bits, known = b"", b"", {}
    for (heads, b), pair in zip(sets, pairs):
        if b not in known:
            known[b] = at_bits + len(bits)
            bits += b
        fo += struct.pack("<2I", known[b], pair) + heads
    at_fonts = add(fo + bits)
    at_look, (at_page, *at_tabs), at_info, at_cards = add(look()), [add(pack_page(q, here())) for q in p], add(pack_page(k, here())), add(pack_cards(k, here()))
    pages, at_each = pack_pads(pads, here())
    add(pages)
    at_lists = add(pack_lists(s.fonts, here()))
    at_filter, at_filters = add(pack_page(t, here(), FILTER_ROWS)), add(pack_filter(t, here()))
    at_tones, at_menu = add(tones()), add(pack_page(m, here(), DROP[3] + 1))
    out[:HEAD] = struct.pack("<2I36s36s2I4h2I4h11I4h3I", 0x31304B44, len(out), *screens, at_fonts, len(sets), *s.wave, at_look, at_page, *s.mate, at_info, at_cards,
                             *at_each, at_tones, at_letters, at_lists, at_filter, at_filters, at_menu,
                             *DROP[:2], DROP[2] + 1, DROP[3] + 1, *at_tabs, at_titles)
    return bytes(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    scr, settings = build(), [build_page(i) for i in range(len(TABS))]
    others = build_cards(scr)
    pads, lists, conditions, menu = (build_pads(0), build_pads(1), build_pads(2)), build_lists(scr), build_filter(scr), build_menu()
    data = pack(scr, settings, others, pads, lists, conditions, menu)
    with open(a[0], "wb") as out:
        out.write(data)
    if "--png" in a:
        name = a[a.index("--png") + 1]
        scr.img.save(name)
        for i, p in enumerate(settings):
            p.img.save(f"{name[:-4]}-page{i or ''}.png")
        others.img.save(name[:-4] + "-cards.png")
        lists.img.save(name[:-4] + "-lists.png")
        conditions.img.save(name[:-4] + "-filter.png")
        for what, p in ("menu", scr), ("lists-menu", lists):
            whole = p.img.copy()
            for x0, y0, x1, y1 in (SQUARE, DROP):
                whole.paste(menu.img.crop((x0, y0, x1 + 1, y1 + 1)), (x0, y0))
            whole.save(f"{name[:-4]}-{what}.png")
        for what, p in zip(("loops", "jumps", "jumps2"), pads):           # as they are seen: over the rest of the screen
            whole = scr.img.copy()
            whole.paste(p.img.crop((0, PADS_TOP, W, ROWS)), (0, PADS_TOP))
            whole.save(f"{name[:-4]}-{what}.png")
    print(f"{a[0]}: {len(data)} bytes, {len(scr.fields)} live values, {len(scr.fonts)} fonts")
