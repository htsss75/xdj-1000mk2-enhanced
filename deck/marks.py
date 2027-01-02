"""The small pictures of the lists, and the letters beyond ASCII, for design.py.

A picture is a letter of a font of its own: coverage only, so that it takes any
colour. MARKS says which one stands for the firmware's number of a kind of line
(they are those of rekordbox's network protocol, and some of its own), and what
the kind is called.
"""
import math
import os
import struct
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SYMBOLS = os.path.join(HERE, "fonts", "DejaVuSans.ttf")         # Cabin has no stars and hearts
K = 12                                                  # shapes are drawn so much larger
PIXEL = 117 / 109                                       # a pixel of the player's display is so much wider than high: the firmware makes a square cover 109 x 117


def narrow(im):
    """in the same square, so that it looks as wide on that display as it is here"""
    out = Image.new("L", im.size, 0)
    w = round(im.width / PIXEL)
    out.paste(im.resize((w, im.height), Image.BOX), ((im.width - w) // 2, 0))
    return out


class Pen:
    """draws on a square of 20 units, white on black"""

    def __init__(self, size):
        self.size, self.k = size, size * K / 20
        self.im = Image.new("L", (size * K, size * K), 0)
        self.d = ImageDraw.Draw(self.im)

    def at(self, *v):
        return [c * self.k for c in v]

    def line(self, *points, width=1.6, fill=255):
        p = [tuple(self.at(*q)) for q in points]
        self.d.line(p, fill=fill, width=round(width * self.k), joint="curve")
        for x, y in p:
            r = width * self.k / 2
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def ring(self, x, y, r, width=1.6):
        self.d.ellipse(self.at(x - r, y - r, x + r, y + r), outline=255, width=round(width * self.k))

    def dot(self, x, y, r, fill=255):
        self.d.ellipse(self.at(x - r, y - r, x + r, y + r), fill=fill)

    def shape(self, *points, fill=255):
        self.d.polygon([tuple(self.at(*q)) for q in points], fill=fill)

    def box(self, x0, y0, x1, y1, r=2, width=1.6, fill=None):
        self.d.rounded_rectangle(self.at(x0, y0, x1, y1), r * self.k, outline=255 if fill is None else fill, width=round(width * self.k), fill=fill)

    def text(self, s, x, y, high, font, fill=255):
        """high: of its capitals"""
        f = ImageFont.truetype(font, round(high / .729 * self.k))
        self.d.text(self.at(x, y), s, font=f, fill=fill, anchor="mm")

    def done(self):
        return narrow(self.im).resize((self.size, self.size), Image.BOX)


BOLD = os.path.join(HERE, "fonts", "texgyreheros-bold.otf")


def note(p, x=0):
    p.dot(6.6 + x, 15.2, 2.9)
    p.line((8.7 + x, 15), (8.7 + x, 3.2), width=1.5)
    p.shape((8 + x, 2.6), (13.8 + x, 7), (13.6 + x, 11.4), (12.5 + x, 11.6), (12.3 + x, 8.7), (8 + x, 6.6))


def play(p):
    p.shape((5, 3.4), (5, 16.6), (16.4, 10))


def tick(p):
    p.line((3.6, 10.6), (8, 15), (16.6, 5.4), width=2.4)


def person(p):
    p.ring(10, 6.6, 3.7)
    p.d.arc(p.at(3.2, 11.6, 16.8, 25.6), 200, 340, fill=255, width=round(1.6 * p.k))


def disc(p):
    p.box(2.4, 2.4, 17.6, 17.6)
    p.ring(10, 10, 5.2, 1.4)
    p.dot(10, 10, 1.7)


def sharp(p):
    p.box(2.4, 2.4, 17.6, 17.6)
    p.text("b#", 10, 10.2, 6.6, BOLD)


def lines(p, x=2.6, w=14.8, rows=(5, 10, 15)):
    for y in rows:
        p.dot(x + 1, y, 1.3)
        p.line((x + 4.6, y), (x + w, y), width=1.7)


def playlist(p):
    p.box(2.2, 2.4, 17.8, 17.6)
    lines(p, 4.6, 10.8, (6.4, 10, 13.6))


def history(p):
    p.box(2.2, 2.4, 17.8, 17.6)
    lines(p, 4.6, 10.8, (6.4, 10))
    p.dot(14.6, 14.6, 5.6, 0)
    p.dot(14.6, 14.6, 4.5)
    p.line((14.6, 12.2), (14.6, 14.8), (16.6, 14.8), width=1.2, fill=0)


def folder(p):
    p.line((2.6, 16.2), (2.6, 4.2), (7.6, 4.2), (9.4, 6.4), (17.4, 6.4), (17.4, 16.2), (2.6, 16.2))


def matching(p):
    p.ring(7.2, 7.2, 5)
    p.ring(12.8, 12.8, 5)


def search(p):
    p.ring(8.4, 8.4, 5.4, 1.8)
    p.line((12.6, 12.6), (17, 17), width=2.4)


def star(p):
    p.shape(*[(10 + r * math.sin(i * math.pi / 5), 10.6 - r * math.cos(i * math.pi / 5)) for i, r in enumerate((8.4, 3.5) * 5)])


def calendar(p):
    p.box(2.6, 4, 17.4, 17.4)
    p.line((2.6, 8.2), (17.4, 8.2))
    p.line((6.6, 2.6), (6.6, 5))
    p.line((13.4, 2.6), (13.4, 5))


def clock(p):
    p.ring(10, 10, 7.6)
    p.line((10, 5.6), (10, 10.2), (13.2, 11.8), width=1.5)


def bpm(p):
    p.box(1.4, 4.4, 18.6, 15.6)
    p.text("BPM", 10, 10.1, 4.6, BOLD)


def tag(p):
    p.line((2.8, 9.6), (2.8, 3), (9.6, 3), (17.2, 10.6), (10.6, 17.2), (2.8, 9.6))
    p.dot(6.4, 6.6, 1.5)


def label(p):
    p.ring(10, 10, 7.6)
    p.ring(10, 10, 2.8, 1.4)


def colour(p):
    p.ring(10, 10, 7.6)
    p.d.pieslice(p.at(4.4, 4.4, 15.6, 15.6), 90, 270, fill=255)


def pencil(p):
    p.box(3, 4, 17, 13.6)
    p.shape((6, 13), (6, 17.8), (10.6, 13))


def file(p):
    p.line((4.4, 17.4), (4.4, 2.6), (11.4, 2.6), (15.6, 6.8), (15.6, 17.4), (4.4, 17.4))
    p.line((11, 3), (11, 7.2), (15.2, 7.2), width=1.2)


def usb(p):
    p.box(5.4, 7.4, 14.6, 18, 1.4)
    p.box(7.2, 2.4, 12.8, 7.8, .6)


def stick(p):
    """the same for the top of the screen, as the 1500X has it there: filled, with USB's sign on it"""
    p.box(5.7, .6, 14.3, 7.6, .7, 1.3)
    p.box(4.1, 6.2, 15.9, 19.8, .9, fill=255)
    p.line((10, 17.2), (10, 9.4), width=.8, fill=0)
    p.shape((8.6, 10), (11.4, 10), (10, 7.6), fill=0)
    p.dot(10, 17.3, 1.2, 0)
    p.line((10, 16), (7.5, 14), (7.5, 12.6), width=.8, fill=0)
    p.dot(7.5, 12.4, 1, 0)
    p.line((10, 14.8), (12.5, 12.8), (12.5, 11.6), width=.8, fill=0)
    p.box(11.6, 10.3, 13.4, 12.1, 0, fill=0)


def player(n):
    """a player's number"""
    def draw(p):
        p.box(2.6, 2.6, 17.4, 17.4, 2.4, fill=255)
        p.text(str(n), 10, 10.2, 9.4, BOLD, 0)
    return draw


PLAYERS = [player(n) for n in range(1, 5)]


def cube(p):
    p.line((10, 2), (17, 6), (17, 14), (10, 18), (3, 14), (3, 6), (10, 2))
    p.line((3, 6), (10, 10), (17, 6), width=1.4)
    p.line((10, 10), (10, 18), width=1.4)


FIRMWARE = os.path.join(os.environ.get("ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
LOGO = 0xE5F070, (72, 100), (24, 29, 51, 60)            # the original's button for rekordbox: where its picture is in there, how large, and the logo in it


def logo():
    """rekordbox's, how much of each pixel it covers, 25 x 31 with nothing left and right of it. It does not come with this: it is taken from the firmware one has. None without that"""
    if not os.path.exists(FIRMWARE):
        return None
    at, (w, h), box = LOGO
    with open(FIRMWARE, "rb") as f:
        f.seek(at)
        red = [c >> 11 for c in struct.unpack(f"<{w * h}H", f.read(2 * w * h))]
    im = Image.new("L", (w, h))
    im.putdata([min(max((r - 6) * 255 // 25, 0), 255) for r in red])
    im = im.crop(box)
    assert im.getpixel((13, 13)) == 255 and im.getbbox() == (1, 0, 26, 31), "not the firmware 1.45"
    return im


def rekordbox(p, high=18.5):
    im = logo()
    if not im:
        print("no firmware at", FIRMWARE, "- a cube stands for rekordbox's logo", file=sys.stderr)
        return cube(p)
    h = round(high * p.k)
    im = im.resize((round(h * im.width / im.height), h), Image.BICUBIC)
    p.im.paste(im, ((p.im.width - im.width) // 2, (p.im.height - im.height) // 2))


def bank(p):
    for x in (2.4, 10.8):
        for y in (2.4, 10.8):
            p.box(x, y, x + 6.8, y + 6.8, 1.4, fill=255 if x + y < 5 else None)


def quality(p):
    for i, h in enumerate((4, 8, 12, 15)):
        p.box(2.4 + 4.2 * i, 17.4 - h, 5 + 4.2 * i, 17.4, .4, fill=255)


def up(p):
    p.shape((3, 14.6), (17, 14.6), (10, 4.6))


def arrow(p):
    """beside a column's name, on the line its letters stand on: the list can be sorted by it"""
    p.shape((5.4, 15), (14.6, 15), (10, 6.4))


def back(p):
    p.line((6.6, 3.4), (2.8, 7), (6.6, 10.6), width=1.8)
    p.line((3.2, 7), (12.6, 7), width=1.8)
    p.d.arc(p.at(8.4, 6.1, 17.4, 15.1), 270, 90, fill=255, width=round(1.8 * p.k))
    p.line((12.6, 14.2), (6.4, 14.2), width=1.8)


def funnel(p):
    p.shape((2.6, 2.6), (17.4, 2.6), (11, 10.4), (11, 18), (9, 16.4), (9, 10.4))


def decks(p):
    """two players and the cable between them: LINK"""
    for x in (.8, 11.4):
        p.box(x, 3.4, x + 7.8, 14, 1.2, 1.5)
        p.ring(x + 3.9, 9.6, 2.5, 1.4)
        p.line((x + 2.6, 5.7), (x + 5.2, 5.7), width=.9)
    p.line((4.7, 14), (4.7, 17.4), (15.3, 17.4), (15.3, 14), width=1.5)


def before(p):
    """a clock that goes back: the tracks loaded before"""
    p.d.arc(p.at(3, 2.6, 17.8, 17.4), 205, 150, fill=255, width=round(1.8 * p.k))
    p.shape((.6, 5.2), (1.6, 11.4), (7.4, 8.8))
    p.line((10.6, 5.8), (10.6, 10.4), (13.8, 12.2), width=1.6)


ICONS = [note, play, tick, person, disc, sharp, playlist, history, folder, matching, search, star, calendar, clock, bpm, tag, label, colour,
         pencil, file, usb, *PLAYERS, rekordbox, bank, quality, up, back, arrow]
CATEGORY = 1                                            # a line of the first level of a stick
# number: picture, name of a column of such lines, name in the left column if it is a category
MARKS = {
    0x01: (folder, "Folder"), 0x02: (disc, "Album"), 0x03: (disc, "Disc"), 0x04: (note, "Track"), 0x05: (tag, "Genre"), 0x06: (tag, "Genre"), 0x07: (person, "Artist"),
    0x08: (playlist, "Playlist"), 0x0A: (star, "Rating"), 0x0B: (clock, "Time"), 0x0D: (bpm, "BPM"), 0x0E: (label, "Label"), 0x0F: (sharp, "Key"),
    0x10: (quality, "Bitrate"), 0x11: (calendar, "Year"), 0x23: (pencil, "Comment"), 0x24: (history, "History"), 0x25: (search, "Search"),
    0x28: (person, "Original artist"), 0x29: (person, "Remixer"), 0x2E: (calendar, "Date added"), 0x2F: (note, "Track"), 0x31: (tick, "Track"), 0x34: (sharp, "Key"),
    0x35: (folder, "Folder"), 0x3B: (star, "Rating"), 0x4F: (rekordbox, "rekordbox"), **{0x50 + i: (p, "Player") for i, p in enumerate(PLAYERS)}, 0x54: (usb, "USB"), 0x5A: (play, "Track"), 0x5E: (tick, "Track"),
    # all that stand for a track are in a list at 0x092BBB42 of the firmware: loaded in some way, with hot cues, and in the tag list too, already played, and more of these
    **dict.fromkeys((0x5B, 0x5C, 0x5D), (play, "Track")), **dict.fromkeys((0x0C, 0x60, 0x65, 0x68, 0x6B, 0x6E), (note, "Track")), **dict.fromkeys((0x61, 0x66, 0x69, 0x6C, 0x6F), (tick, "Track")),
    0x63: (None, ""), **{c: (colour, "Color") for c in range(0x13, 0x1C)},
    0x80: (tag, "Genre", "GENRE"), 0x81: (person, "Artist", "ARTIST"), 0x82: (disc, "Album", "ALBUM"), 0x83: (note, "Track", "TRACK"),
    0x84: (playlist, "Playlist", "PLAYLIST"), 0x85: (bpm, "BPM", "BPM"), 0x86: (star, "Rating", "RATING"), 0x87: (calendar, "Year", "YEAR"),
    0x88: (person, "Remixer", "REMIXER"), 0x89: (label, "Label", "LABEL"), 0x8A: (person, "Original artist", "ORIGINAL"), 0x8B: (sharp, "Key", "KEY"),
    0x8C: (calendar, "Date added", "DATE"), 0x8E: (colour, "Color", "COLOR"), 0x90: (folder, "Folder", "FOLDER"), 0x91: (search, "Search", "SEARCH"),
    0x92: (clock, "Time", "TIME"), 0x93: (quality, "Bitrate", "BITRATE"), 0x94: (file, "File name", "FILE"), 0x95: (history, "History", "HISTORY"),
    0x98: (bank, "Bank", "BANK"), 0xAA: (matching, "Matching", "MATCHING"),
    0xF0: (arrow, ""),                                  # ours: the firmware has none so high
}


def drawn(draw, size):
    p = Pen(size)
    draw(p)
    return p.done()


def icon(code, size):
    """letter 32 + n of the font of pictures is ICONS[n]"""
    return drawn(ICONS[code - 32], size)


# ---- letters. Those the lists' font has a shape for, by numbers from 128 on, and what stands for others
LATIN = "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿŒœŠšŽžŸı¡¿°€"
SIGNS = "★☆♥♡●○◐◑■□▲△▼▽▶◀♪♫✓→←↑↓•∞√×÷№"
MORE = LATIN + SIGNS


def letter_font(c, size, own):
    """what draws this letter: own, the lists' font, if it has it"""
    if c in LATIN + "•∞√×÷№":
        return own
    return ImageFont.truetype(SYMBOLS, round(size * {"★": 1.04, "☆": 1.04, "✓": 1}.get(c, .8 if c in "→←↑↓" else .88)))


PLAIN = {"‘": "'", "’": "'", "‚": ",", "‛": "'", "“": '"', "”": '"', "„": '"', "′": "'", "″": '"', "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-",
         "−": "-", "…": "\x7f", "\u00a0": " ", "\u202f": " ", "\u3000": " ", "«": '"', "»": '"', "´": "'", "·": "•", "∙": "•", "‣": "▶", "►": "▶", "▸": "▶", "◄": "◀", "✔": "✓",
         "⭐": "★", "✩": "☆", "✭": "★", "✰": "☆", "❤": "♥", "❥": "♥", "♩": "♪", "♬": "♫", "◯": "○", "⚫": "●", "⚪": "○", "⬤": "●", "◼": "■", "◻": "□", "▪": "■", "▫": "□", "〜": "~", "～": "~",
         "Đ": "D", "đ": "d", "Ħ": "H", "ħ": "h", "Ł": "L", "ł": "l", "Ŀ": "L", "ŀ": "l", "Ŋ": "N", "ŋ": "n", "Ŧ": "T", "ŧ": "t", "©": "c", "®": "r", "²": "2", "³": "3", "¹": "1",
         "♯": "#", "♭": "b", "【": "", "】": "", "\ufffa": "", "\ufffb": "", "\ufeff": "", "\u200b": "", "\ufe0f": "",
         **dict(zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧαινορυАВЕКМНОРСТУХаеорсух", "ABEZHIKMNOPTYXaivopuABEKMHOPCTYXaeopcyx"))}


def table():
    """[(letter, number)], sorted: 0 = nothing is shown, below 128 = as ASCII"""
    out = {c: 128 + i for i, c in enumerate(MORE)}
    for c, v in PLAIN.items():
        out[c] = 0 if not v else out[v] if ord(v) > 127 else ord(v)
    for c in map(chr, range(0x100, 0x250)):                 # letters with an accent that has no shape here
        plain = unicodedata.normalize("NFD", c)[0]
        if c not in out and plain.isascii():
            out[c] = ord(plain)
    for c in range(0xFF01, 0xFF5F):                         # as wide as Japanese ones
        out[chr(c)] = c - 0xFF01 + 33
    return sorted((ord(c), v) for c, v in out.items())


def pairs():
    """[(accent, letter, number of both together)]: a Mac writes some names that way"""
    out = []
    for i, c in enumerate(MORE):
        d = unicodedata.normalize("NFD", c)
        if len(d) == 2 and d[0].isascii():
            out.append((ord(d[1]), ord(d[0]), 128 + i))
    return out


def plain(c):
    """in a font that has no shape for it"""
    alike = {"Æ": "A", "Ð": "D", "Ø": "O", "Þ": "P", "ß": "s", "æ": "a", "ð": "d", "ø": "o", "þ": "p", "Œ": "O", "œ": "o", "ı": "i", "¡": "!", "¿": "?", "€": "E", "×": "x", "•": "-"}
    d = unicodedata.normalize("NFD", c)[0]
    return ord(alike.get(c) or (d if d.isascii() else "*"))
