"""The top of the screen: cover, key, and what belongs to a track once another one was played. With a stick made for it."""
import ctypes
import os
import shutil
import struct
import subprocess
import time

import coverstick
import numpy as np
import pytest
from conftest import BPM100, LENMS, MODEW, ROOT, TITLE
from layout import EYE, LAMPS
from make_test_tracks import TRACKS
from PIL import Image
from test_screen import NAV, clock, lamp, shows

PACKED, TRACKNO, SYNC, GRID, PLAYBPM = 0x0D737C88, 0x0E3413C4, 0x0D5AE918, 0x0E34143C, 0x0E3413CC
COVERS, NEXT, COUNT = 0x157F905C, 0x7818, 512               # the firmware's store of decoded covers
AUTO, NOTE, WHEEL = 0, 1, 2
ALBUM = ("Glass Harbour", "Midnight Drive")
COVER = slice(6, 47), slice(62, 102)

# the wheel DJs use: hour, minor (A), major (B)
CAMELOT = [(1, "Ab", "B"), (2, "Eb", "F#"), (3, "Bb", "Db"), (4, "F", "Ab"), (5, "C", "Eb"), (6, "G", "Bb"), (7, "D", "F"),
           (8, "A", "C"), (9, "E", "G"), (10, "B", "D"), (11, "F#", "A"), (12, "Db", "E")]
KEYS = [(f"{h}A", minor + "m") for h, minor, _ in CAMELOT] + [(f"{h}B", major) for h, _, major in CAMELOT]


# ------------------------------------------------------------------ the key, on this computer

@pytest.fixture(scope="module")
def written(tmp_path_factory):
    """written(text, how, by=0): deck/key.c, compiled for this computer"""
    if not shutil.which("cc"):
        pytest.skip("no C compiler here")
    out = str(tmp_path_factory.mktemp("key") / "key.so")
    src = os.path.join(os.environ.get("DECK_SRC", os.path.join(ROOT, "deck")), "key.c")
    code = "typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;\n#define MASTER 1u\n#define R32(a) ((a) == TRACKID)\n" \
           f'#include "{src}"\nlong run(const u16 *t, char *o, u32 how, int by) {{ (void)shifted; return key_text(t, o, how, by) - o; }}\n' \
           "int match(const u16 *t, const u16 *playing, int theirs) { tone_t k; key_read(playing, &k); loaded.major = k.major; loaded.minor = k.minor; return goes_with((u32)theirs, t); }\n"
    subprocess.run(["cc", "-x", "c", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-o", out, "-"], input=code, text=True, check=True)
    lib = ctypes.CDLL(out)

    def go(text, how, by=0):
        t, o = (ctypes.c_uint16 * 40)(*text.encode("utf-16-le")[::2]), ctypes.create_string_buffer(b"\xEE" * 40)
        raw = text.encode("utf-16-le")
        for i in range(len(raw) // 2):
            t[i] = raw[2 * i] | raw[2 * i + 1] << 8
        n = lib.run(t, o, how, by)
        assert o.raw[n:] == b"\xEE" * (len(o.raw) - n - 1) + b"\0", "wrote past its end"
        return o.raw[:n].decode()

    def match(text, playing, theirs=0):
        """does this key go with that of the loaded track? theirs: what the firmware says"""
        return lib.match(*(ctypes.create_string_buffer(s.encode("utf-16-le") + bytes(24)) for s in (text, playing)), theirs)
    go.match = match
    return go


def test_which_keys_go_together(written):
    """the same, one hour further or back on the wheel, the other letter: however the two are written"""
    ways = [(int(w[:-1]), w[-1], (w, n, f"{int(w[:-1]):02d}{w[-1]}")) for w, n in KEYS]
    for hour, letter, mine in ways:
        for other, side, its in ways:
            want = hour == other or (letter == side and (hour - other) % 12 in (1, 11))
            assert {written.match(a, b, theirs) for a in mine for b in its for theirs in (0, 1)} == {int(want)}, (mine, its)
    assert [written.match(a, b, theirs) for a, b in (("8A", ""), ("", "8A"), ("?", "8A")) for theirs in (0, 1)] == [0, 1] * 3      # nothing to go by: what the firmware says


@pytest.mark.parametrize("wheel,note", KEYS)
def test_every_key_both_ways(written, wheel, note):
    for text in (wheel, note):
        assert (written(text, AUTO), written(text, NOTE), written(text, WHEEL)) == (text, note, wheel)


@pytest.mark.parametrize("text,note,wheel", [
    ("C#m", "Dbm", "12A"), ("G#m", "Abm", "1A"), ("Gb", "F#", "2B"), ("A\u266dm", "Abm", "1A"), ("F\u266fm", "F#m", "11A"),
    ("Cb", "B", "1B"), ("B#", "C", "8B"), ("08A", "Am", "8A"), ("8a", "Am", "8A"), ("C min", "Cm", "5A"), ("D maj", "D", "10B"),
    ("Amin", "Am", "8A"), ("Amaj", "A", "11B"), ("AM", "A", "11B"), ("bb", "Bb", "6B")])
def test_other_ways_to_write_a_key(written, text, note, wheel):
    assert (written(text, NOTE), written(text, WHEEL)) == (note, wheel)


@pytest.mark.parametrize("text", ["", "13A", "0A", "00A", "8C", "8AB", "8", "H", "?", "Off", "All", "Energy 7", "Dub", "Ambient", "Am7", "123456789012"])
def test_what_is_no_key_stays(written, text):
    for how in (AUTO, NOTE, WHEEL):
        assert written(text, how) == text[:11]


@pytest.mark.parametrize("by", [-12, -5, -1, 1, 2, 11, 12])
def test_a_key_that_is_moved(written, by):
    """with how far it is from its own"""
    notes = "C Db D Eb E F F# G Ab A Bb B".split()
    wheel = {n: w for w, n in KEYS}
    for own in notes:
        for minor in ("", "m"):
            new = notes[(notes.index(own) + by) % 12] + minor
            assert written(own + minor, AUTO, by) == written(own + minor, NOTE, by) == f"{new} {by:+}"
            assert written(wheel[own + minor], AUTO, by) == written(own + minor, WHEEL, by) == f"{wheel[new]} {by:+}"
    assert written("", AUTO, by) == f"{by:+}" and written("Dub", AUTO, by) == f"Dub {by:+}"


# ------------------------------------------------------------------ on the deck

@pytest.fixture(scope="module")
def deck2(player, tmp_path_factory):
    """the player with the stick that has keys and covers"""
    image = str(tmp_path_factory.mktemp("stick") / "cover.img")
    coverstick.make(image)
    player.change_stick(image)
    yield player
    os.remove(image)                                        # 256 MB


@pytest.fixture
def covers(deck2):
    if "sh7724.jpu-tables" not in deck2.monitor("info mtree"):
        pytest.skip("this emulator does not decode covers (see tools/emulator-covers.patch)")
    return deck2


def track(title):
    return next(t for t in TRACKS if t[0] == title)


def to(player, title):
    for _ in range(3):
        if player.title() == title:
            return time.sleep(.5)
        player.next_track()
    pytest.fail(f"never came to {title}")


def rgb(a):
    a = np.asarray(a, int)
    return np.stack([(a >> 11) * 255 / 31, (a >> 5 & 63) * 255 / 63, (a & 31) * 255 / 31], -1)


def has_cover(seen, title, size=(40, 41), part=(0, 2, 110, 114.75)):
    """like the drawing: the firmware's picture of it went through a JPEG file and is 110 x 117, of which ours has this part"""
    small = coverstick.cover(coverstick.COVER[title], 240).resize((110, 117), Image.BOX).resize(size, Image.BOX, part)
    off = np.abs(rgb(seen) - np.asarray(small, int))
    return off.mean() < 8 and np.median(off) < 6


def no_cover(screen, layout):
    return np.array_equal(screen[COVER], layout.background[COVER])


def set_key(player, how):
    """as the page of settings does: in the last byte of the firmware's packed settings, which it has twice"""
    for a in (PACKED + 7, PACKED + 47):
        player.d.write(a, bytes([20 + how]))


def test_key_as_on_the_stick_and_in_both_notations(deck2, layout):
    ways = {"Glass Harbour": ("8A", "Am", "8A"), "Midnight Drive": ("F#m", "F#m", "11A")}
    try:
        for title in ALBUM:
            to(deck2, title)
            for how in (AUTO, NOTE, WHEEL):
                set_key(deck2, how)
                deck2.wait(lambda: shows(deck2.screen(), layout, "key", ways[title][how]), f"{title} {ways[title][how]}", 4)
                assert lamp(deck2.screen(), layout, "with key")
    finally:
        set_key(deck2, AUTO)


def test_titles_with_accents_and_signs_and_a_long_one(deck2, layout):
    """an accent is a shape of its own, drawn over the plain letter"""
    title = deck2.title()
    bare, dressed = (layout.text("title", s)[1] for s in ("ECOUTE", "\u00c9COUTE"))
    top = layout.fields[1][0]["y"] - 16 - layout.fields[1][0]["box"][1]            # where capitals begin
    assert (bare[top:] == dressed[top:]).mean() > .99 and (bare[:top] != dressed[:top]).any()
    for text in ("\u00c9l\u00e9phant \u00c7a \u00c9t\u00e9 O\u00f9 \u00c0\u00ff \u017d", "\u00c5ngl\u00e5s \u2605 \u00d8re \u00c6sir \u2665 na\u00efve", "\u00e9" * 60,
                 "Above The Cloud (Original Mix) feat. Somebody Else And More"):
        raw = (text + "\0\0").encode("utf-16-le")           # the firmware writes its own again for every picture
        words = {TITLE + i: struct.unpack_from("<I", raw, i)[0] for i in range(0, len(raw) - 3, 4)}
        assert deck2.hold(words, lambda s: shows(s, layout, "title", text)), text
    deck2.wait(lambda: shows(deck2.screen(), layout, "title", title), title, 4)


def test_covers_change_with_the_track(covers, layout):
    for _ in range(2):
        for title in ALBUM:
            to(covers, title)
            covers.wait(lambda: has_cover(covers.screen()[COVER], title), f"the cover of {title}", 5)
    other = {ALBUM[0]: ALBUM[1], ALBUM[1]: ALBUM[0]}[covers.title()]
    assert not has_cover(covers.screen()[COVER], other)            # or the comparison says nothing


def test_the_eye_hides_the_cover_too(covers, layout):
    for title in ALBUM:                                     # of the next track as well
        to(covers, title)
        covers.wait(lambda: has_cover(covers.screen()[COVER], title), "the cover", 5)
        covers.touch(*EYE, 150)
        covers.wait(lambda: no_cover(covers.screen(), layout) and shows(covers.screen(), layout, "title", ""), "nothing", 3)
        to(covers, next(t for t in ALBUM if t != title))
        time.sleep(1.5)
        assert no_cover(covers.screen(), layout)
        covers.touch(*EYE, 150)
        covers.wait(lambda: has_cover(covers.screen()[COVER], covers.title()), "the cover again", 5)


def test_cover_is_asked_for_when_the_firmware_has_not_got_it(covers):
    here = covers.title()
    to(covers, next(t for t in ALBUM if t != here))
    g = covers.d.Gdb()
    try:
        for i in range(COUNT):
            if struct.unpack("<I", g.read(COVERS + NEXT * i, 4))[0]:
                g.write(COVERS + NEXT * i, bytes(28))
    finally:
        g.close()
    to(covers, here)
    covers.wait(lambda: has_cover(covers.screen()[COVER], here), "the cover", 5)
    assert covers.alive()


@pytest.mark.parametrize("name", NAV)
def test_header_is_the_same_after_another_screen(covers, layout, name):
    """the firmware's own header, which we read, says something else meanwhile"""
    there, back, mode = NAV[name]
    title = covers.title()
    covers.wait(lambda: has_cover(covers.screen()[COVER], title), "the cover", 5)
    covers.touch(*there)
    covers.wait(lambda: covers.u32(MODEW) == mode, name)
    time.sleep(1)
    covers.touch(*back)
    covers.wait(lambda: covers.u32(MODEW) == 1, "the player again")
    for what, there in (("title", title), ("key", coverstick.KEY[title])):
        covers.wait(lambda: shows(covers.screen(), layout, what, there), f"the {what} again", 1)
    assert has_cover(covers.screen()[COVER], title)


def test_a_track_played_before_has_its_own_length_and_tempo(deck2, layout):
    """the firmware keeps the last tracks in memory. One of its records then goes on about the other one"""
    seen = set()
    for key in ("0x12:0x02", "0x12:0x01", "0x12:0x02"):
        title = deck2.next_track(key)
        bpm = track(title)[4]
        deck2.wait(lambda: deck2.u16(BPM100) == bpm * 100 and shows(deck2.screen(), layout, "playbpm", str(bpm)), "its tempo", 6)
        s, length = deck2.screen(), clock(track(title)[7] * 4 * 60000 // bpm + 1000)
        assert shows(s, layout, "bpm", str(bpm)) and shows(s, layout, "length", clock(deck2.u32(LENMS)))
        assert abs(deck2.u32(LENMS) / 1000 - track(title)[7] * 4 * 60 / bpm - 1) < 1.5, length
        seen.add(title)
    assert seen == set(ALBUM)


def test_grid_and_zoom(deck2, layout):
    """what the rotary selector does: held, it changes"""
    for want in (True, False):
        deck2.d.key("0x11:0x01:1500")
        time.sleep(1.8)
        deck2.wait(lambda: lamp(deck2.screen(), layout, "grid") == want, f"GRID lit={want}", 4)
        assert (deck2.u32(GRID) == 1) == want


@pytest.mark.parametrize("part", [.3, -.3, 1, 0])
def test_the_tempo_slider(deck2, layout, part):
    """in the +-10 % range"""
    deck2.slider(part)
    time.sleep(.5)
    v = deck2.percent()
    assert abs(v - 1000 * part) <= 20
    text = f"{v / 100:+.2f}" if v else "0.00"
    deck2.wait(lambda: shows(deck2.screen(), layout, "tempo", text) and shows(deck2.screen(), layout, "slider", "TEMPO"), text, 4)
    bpm = deck2.u32(PLAYBPM)
    assert abs(bpm - deck2.u16(BPM100) * (1 + v / 10000) / 10) <= 1
    assert shows(deck2.screen(), layout, "playbpm", str(bpm // 10)) and shows(deck2.screen(), layout, "playbpm10", f".{bpm % 10}")


def test_sync_is_lit_however_it_is_on(deck2, layout):
    x, y, w, h, on = layout.lamps[LAMPS["sync"]]
    for v in (1, 6, 7):                                     # 6 and 7: following another player
        assert deck2.hold({SYNC: v}, lambda s: np.array_equal(s[y:y + h, x:x + w], on)), v
    assert deck2.hold({SYNC: 0}, lambda s: not lamp(s, layout, "sync"))


def test_track_numbers(deck2, layout):
    for number, text in ((7, "07"), (99, "99"), (123, "123"), (0xBBBBBBBB, "--")):
        assert deck2.hold({TRACKNO: number}, lambda s: shows(s, layout, "track", text)), number
