"""Two linked players: tracks from the other one's stick (LINK). The other one is an unmodified player, with a stick made for this."""
import os
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import time

import coverstick
import numpy as np
import pytest
from conftest import LENMS, MODEW, POSMS, ROOT, STICK, TRACK, Deck, analyses
from layout import BANDS, BLUE, INFO, KEY, KEY_DOWN, KEY_SYNC, LIGHT, LINK, MENU, ORANGE, PLAYHEAD, RGB, SPLIT, near, written
from test_analysis import HEAP_FREE
from make_test_tracks import TRACKS as ALL
from test_counters import MASTERCOUNT, OTHER, WHITE, count
from test_header import COVER, PLAYBPM, has_cover
from test_keyshift import key_sync
from test_menu import around, is_open
from test_page import PAGE
from test_screen import lamp, shows
from test_wave import WAVEPOS, analysis, assert_drawn, assert_no_flash, choose, entries, hues, pause, play

USB = 26, 26
MASTER, SYNC, FOLLOWS = 0x0E341408, 0x0D5AE918, 0x0D5AEA88
SAID = 0x0C7B6F04                           # what the players say about themselves, 0x124 bytes each; 0x2C: the track, 0 = none
LONG = 4                                    # Midnight Drive is so many times as long there: 12 minutes
TRACKS = "\u3010TRACK\u3011"
TITLES = ("Glass Harbour", "Midnight Drive", "Night Bus", "Slow Burner With A Rather Long Title")


def parts(d):
    """the sections of an analysis file: [tag, head, entries]"""
    at, out = struct.unpack_from(">I", d, 4)[0], []
    while at < len(d):
        head, size = struct.unpack_from(">2I", d, at + 4)
        out.append([d[at:at + 4], d[at:at + head], d[at + head:at + size]])
        at += size
    return out


def joined(d, new):
    body = b""
    for _, head, entries in new:
        head = bytearray(head)
        struct.pack_into(">I", head, 8, len(head) + len(entries))
        body += bytes(head) + entries
    start = bytearray(d[:struct.unpack_from(">I", d, 4)[0]])
    struct.pack_into(">I", start, 8, len(start) + len(body))
    return bytes(start) + body


def backwards(d):
    """its waveforms the other way round: not to be mistaken for the one on our own stick"""
    new = parts(d)
    for p in new:
        if p[0] in (b"PWV3", b"PWV5", b"PWV6", b"PWV7"):
            p[2] = np.frombuffer(p[2], np.uint8).reshape(-1, {b"PWV3": 1, b"PWV5": 2}.get(p[0], 3))[::-1].tobytes()
    return joined(d, new)


def longer(d, times):
    new = parts(d)
    for p in new:
        if p[0] in (b"PWV3", b"PWV5", b"PWV7"):
            head = bytearray(p[1])
            struct.pack_into(">I", head, 16, struct.unpack_from(">I", head, 16)[0] * times)
            p[1:] = bytes(head), p[2] * times
    return joined(d, new)


def without(d, *tags):
    return joined(d, [p for p in parts(d) if p[0] not in tags])


@pytest.fixture(scope="module")
def other(tmp_path_factory):
    """(image, analysis files) of the other player's stick"""
    from pyfatfs.PyFatFS import PyFatFS
    out = str(tmp_path_factory.mktemp("link") / "other.img")
    coverstick.make(out)                    # with keys and covers
    fs = PyFatFS(out, offset=63 * 512)
    pdb = "/PIONEER/rekordbox/export.pdb"
    d = bytearray(fs.readbytes(pdb))
    text = coverstick.strings(d)

    def put(path, data):
        fs.remove(path)                     # written over, pyfatfs loses it
        fs.writebytes(path, data)

    def change(folder, extension, how):
        path = f"{folder}/ANLZ0000.{extension}"
        put(path, how(fs.readbytes(path)))
    for row in list(coverstick.rows(d, coverstick.TRACKS)):
        title, folder = text(row, 17), text(row, 14).rsplit("/", 1)[0]
        if title == TITLES[0]:
            for extension in ("EXT", "2EX"):
                change(folder, extension, backwards)
        elif title == TITLES[1]:
            for at, size in ((row + 0x10, "<I"), (row + 0x54, "<H")):       # size of the file, seconds
                struct.pack_into(size, d, at, struct.unpack_from(size, d, at)[0] * LONG)
            for extension in ("EXT", "2EX"):
                change(folder, extension, lambda b: longer(b, LONG))
            song = fs.readbytes(text(row, 20))
            put(text(row, 20), song + song[10 + sum((song[6 + i] & 127) << 7 * (3 - i) for i in range(4)):] * (LONG - 1))
        elif title == TITLES[2]:
            fs.remove(folder + "/ANLZ0000.2EX")
        else:
            fs.remove(folder + "/ANLZ0000.2EX")
            change(folder, "EXT", lambda b: without(b, b"PWV4", b"PWV5"))
    put(pdb, bytes(d))
    fs.close()
    files, own = analyses(out), analyses(STICK)
    for folder in files:
        files[folder].setdefault("2EX", own[folder]["2EX"])
    return out, files


class Linked(Deck):
    """one of a pair that runs"""
    patience = 1                            # two at a time play in bursts

    def __init__(self, module, built=None):
        self.d, self.counters, self.built, self.names = module, None, built, None
        if built:
            import tryui
            if LIGHT:
                self.theme(1)
            self.counters = tryui.install(built, module)

    def to_line(self, line):
        """turn the selector until this line is lit. While a list fills, turns are lost"""
        for _ in range(25):
            at = self.chosen()
            if at == [line] and (time.sleep(.5) or self.chosen() == [line]):
                return
            if at:
                turn = 1 if at[0] < line else 255
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(f"0x0e:{turn}:0:rot".encode(), ("127.0.0.1", self.d.KEYPORT))
            time.sleep(.6)
        pytest.fail(f"line {line} is not chosen, {self.title()!r}")

    def press(self, done, name):
        for _ in range(4):
            self.key("0x11:0x01")
            t = time.time()
            while time.time() - t < 3:
                if done():
                    return time.sleep(.6)
                time.sleep(.1)
        pytest.fail(f"no {name}: {self.title()!r}")

    def load(self, source, title=TITLES[0]):
        """this track, from the list of all tracks on the other player's stick or on our own"""
        self.menu(source) if source is LINK else self.touch(*source)
        self.wait(lambda: self.u32(MODEW) == 2 and self.title() in ("USB", TRACKS) and self.chosen(), "a list", 12)
        time.sleep(.5)
        if self.title() == "USB":                           # later on it opens where it was left
            self.to_line(3)
            self.press(lambda: self.title() == TRACKS, "tracks")
        self.to_line(TITLES.index(title) + 1)
        self.press(lambda: self.u32(MODEW) == 1, "track")
        self.wait(lambda: self.title() == title and 0 < self.u32(LENMS) < 6000000 and self.u32(TRACK), title, 12)
        time.sleep(.5)

    def load_there(self, title, again=True):
        """the same on the unmodified player, from its own stick. again=False: unless it is there already"""
        if not again and self.title() == title:
            return
        for _ in range(3):                                  # it plays at a quarter of its speed at times, and misses a key
            self.key("0x13:0x04")
            t = time.time()
            while time.time() - t < 5 and self.u32(MODEW) != 2:
                time.sleep(.1)
            if self.u32(MODEW) == 2:
                break
        self.wait(lambda: self.u32(MODEW) == 2 and self.title() in ("USB", TRACKS) and self.chosen(), "a list", 10)
        if self.title() == "USB":
            self.to_line(3)
            self.press(lambda: self.title() == TRACKS, "tracks")
        self.to_line(TITLES.index(title) + 1)
        self.press(lambda: self.u32(MODEW) == 1, "track")
        self.wait(lambda: self.title() == title and 0 < self.u32(LENMS) < 6000000, title, 12)

    def from_other(self, layout, yes):
        """does the corner say whose stick it is?"""
        s = self.screen()
        return shows(s, layout, "source", "2" if yes else "1") and lamp(s, layout, "over link") == yes and shows(s, layout, "player", "1")


@pytest.fixture(scope="module")
def linked(built, other):
    """player 1 with our code. Player 2, unmodified, has the special stick"""
    from pair import Pair
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    pair = Pair(tempfile.mkdtemp(prefix="pair-", dir=os.environ["DECK_RUN"]))
    try:
        two = Linked(pair.players[1])
        two.d.unplug()
        one = Linked(pair.players[0], built)
        one.wait(lambda: one.count("full paints"), "our screen", 10)
        time.sleep(1.5)
        two.d.plug(other[0])
        time.sleep(4)
        one.other = two
        yield one
    finally:
        pair.stop()


def assert_track(player, layout, files, title, kind=BANDS):
    assert player.title() == title
    pause(player)
    assert_drawn(player, layout, files, kind, 10)


def test_link_info_before_anything_is_loaded(linked, layout):
    if linked.u32(SAID + 0x124 * 2 + 0x2C):
        pytest.skip("the other player has a track already, and no way to lose it")
    linked.touch(*INFO, ms=1100)
    linked.wait(lambda: link_info(linked, layout, number=2, title=None, artist=None, key=None, bpm=None, plays=False, sync=False,
                                  master=linked.u32(MASTER) == 2), "a card without a track", 5)
    linked.touch(27, 26)
    linked.wait(lambda: not linked.u32(linked.u32(PAGE)), "the playing screen", 3)
    assert linked.alive()


def test_bands_of_a_track_on_the_other_player(linked, layout, stick, other):
    """the same track is on both sticks, as long, with other bands"""
    assert analysis(stick, TITLES[0])["2EX"] != analysis(other[1], TITLES[0])["2EX"]
    for source, files in ((LINK, other[1]), (USB, stick), (LINK, other[1])):
        linked.load(source)
        assert_track(linked, layout, files, TITLES[0])
        linked.wait(lambda: linked.from_other(layout, source is LINK), "whose stick it is", 3)


def test_a_long_track(linked, layout, other):
    linked.load(LINK, TITLES[1])
    assert linked.u32(LENMS) > 11 * 60000
    assert_track(linked, layout, other[1], TITLES[1])
    assert linked.from_other(layout, True)


def test_without_3_bands_there_the_colours_are_used(linked, layout, other):
    linked.load(LINK, TITLES[2])
    assert_track(linked, layout, other[1], TITLES[2], SPLIT)


def test_with_neither_it_is_blue(linked, layout, other):
    linked.load(LINK, TITLES[3])
    assert_track(linked, layout, other[1], TITLES[3], BLUE)
    choose(linked, layout, 1)
    assert_track(linked, layout, other[1], TITLES[3], BLUE)
    choose(linked, layout, 0)


def test_a_cover_no_list_has_shown(linked):
    """the firmware only gets those for its lists"""
    linked.load(LINK, TITLES[3])
    for i in range(16):                                     # whatever the lists of tests before this one have shown
        linked.d.write(0x157F905C + 0x7818 * i, bytes(4))
    assert linked.next_track() == TITLES[0]
    linked.wait(lambda: has_cover(linked.screen()[COVER], TITLES[0]), "its cover", 8)


@pytest.mark.parametrize("value, kind", [(1, RGB), (2, BLUE)], ids=["rgb", "blue"])
def test_other_looks_of_a_track_on_the_other_player(linked, layout, stick, other, value, kind):
    """loaded in this look, then in the others without loading it again, and one of our own"""
    linked.load(USB)
    choose(linked, layout, value)
    linked.load(LINK)
    assert_track(linked, layout, other[1], TITLES[0], kind)
    for v, k in ((0, BANDS), (3 - value, BLUE if kind == RGB else RGB), (value, kind)):
        choose(linked, layout, v)
        assert_track(linked, layout, other[1], TITLES[0], k)
    linked.load(USB)
    assert_track(linked, layout, stick, TITLES[0], kind)
    choose(linked, layout, 0)


def test_the_slider_while_another_player_gives_the_tempo(linked, layout):
    """our tempo is then the real one, and above it stands where the slider is, until the slider has come to that tempo"""
    one, two = linked, linked.other

    def text(v):
        return f"{v / 100:+.2f}" if v else "0.00"

    def says(real, slider):
        """above it only the name with slider None"""
        def right():
            s = one.screen()
            return shows(s, layout, "tempo", text(real)) and shows(s, layout, "slider", *(["TEMPO"] if slider is None else ["SLIDER " + text(slider), 0, layout.tones["orange"]]))
        one.wait(right, f"{text(real)}, slider {slider}", 5)

    def until(press, done, name):
        for _ in range(4):
            press()
            t = time.time()
            while time.time() - t < 2:
                if done():
                    return
                time.sleep(.1)
        pytest.fail(f"no {name}")
    one.load(USB)
    two.load_there(TITLES[0])
    one.slider(0)
    two.slider(.2)
    play(one)
    until(lambda: two.touch(748, 353), lambda: one.u32(MASTER) == 2, "master")
    until(lambda: one.touch(701, 362), lambda: one.u32(FOLLOWS) == 1, "SYNC")
    real = two.percent()                                    # the same track on both
    assert abs(real - 200) <= 20
    says(real, 0)
    assert lamp(one.screen(), layout, "sync") and not lamp(one.screen(), layout, "master")
    one.slider(.5)
    time.sleep(.5)
    assert abs(one.percent() - 500) <= 20
    says(real, one.percent())
    until(lambda: one.touch(701, 362), lambda: not one.bytes(SYNC, 1)[0], "SYNC off")
    says(real, one.percent())
    for part in np.arange(.5, .1, -.02):
        one.slider(part)
    assert not one.u32(FOLLOWS)
    one.slider(-.15)
    time.sleep(.5)
    says(one.percent(), None)
    two.slider(0)
    one.slider(0)


def other_state(two, layout, files, kind=BANDS, zoom=2):
    """for layout.strip(): where the other player is, and its track"""
    f = analysis(files, two.title())
    beats = entries(f["DAT"], b"PQTZ", 8)
    return dict(kind=kind, zoom=zoom, pos=two.u32(POSMS) * 3 // 20, beats=[(int.from_bytes(b[4:].tobytes(), "big"), int(b[1])) for b in beats],
                data=entries(f["2EX"], b"PWV7", 3) if kind == BANDS else entries(f["EXT"], *((b"PWV3", 1) if kind == BLUE else (b"PWV5", 2))),
                hue=np.zeros((0, 2), np.uint8) if kind in (BANDS, BLUE) else hues(f),         # not asked for then
                gain=entries(f["2EX"], b"PWVC", 2).astype(int) @ [256, 1])


def places(one, layout, state, more):
    """where the strip above our waveform is drawn right for: columns away from the state's place"""
    x0, y0, x1, y1 = layout.mate
    got, want = one.screen()[y0:y1, x0:x1], layout.strip(state, more)
    free = np.r_[0:PLAYHEAD - 2 - x0, PLAYHEAD + 2 - x0:x1 - x0]              # but for the playhead
    return [k - more for k in range(2 * more + 1) if np.array_equal(got[:, free], want[:, k:k + x1 - x0][:, free])]


def stopped_at(two, x):
    """stop the other player, and put it elsewhere"""
    pause(two)
    was = two.u32(POSMS)
    for _ in range(4):
        two.touch(x, 440)
        time.sleep(1)
        if two.u32(POSMS) != was:
            return
    pytest.fail("the needle search does nothing")


def test_the_other_players_waveform(linked, layout, other):
    """its track is one we have played from there before: it has read the files already (see link_first in link.c)"""
    one, two = linked, linked.other
    one.load(LINK)
    one.load(USB, TITLES[1])
    two.load_there(TITLES[0])
    step = struct.unpack_from("<H", layout.b, layout.look + 32)[0] / 256 * 20 / 3       # ms per column
    for x, (value, kind) in zip((250, 330, 400, 480), ((0, BANDS), (1, RGB), (2, BLUE), (0, BANDS))):
        choose(one, layout, value)
        stopped_at(two, x)
        state = other_state(two, layout, other[1], kind)
        before = [ms for ms, _ in state["beats"] if ms <= two.u32(POSMS) + 1][-2:]          # it says in which beat it is, no more
        def right():
            return any(abs(two.u32(POSMS) + k * step - ms) < 2 * step for k in places(one, layout, state, 100) for ms in before)
        one.wait(right, f"its waveform, look {value}", 6)
    s = one.screen()
    assert lamp(s, layout, "master is 2" if one.u32(MASTER) == 2 else "shows 2")       # orange as the tempo master, which a test before may have made it
    pause(one)                                              # the menu under the three lines goes over it
    time.sleep(1)
    s = one.screen()
    one.touch(*MENU, 150)
    one.wait(lambda: is_open(one, layout), "the menu", 3)
    assert around(one, layout, s)
    one.touch(*MENU, 150)
    one.wait(lambda: not (one.screen() != s).any(), "no menu", 3)


def test_a_mixer_counts_for_a_player(linked, layout):
    """"Bars P2" is longer than "Bars": its waveform begins after it. The test before has left it there, and both stopped"""
    x0, y0, _, y1 = layout.mate
    s = linked.screen()
    assert s[y0:y1, x0:x0 + 12].any()
    assert linked.hold({MASTER: 5, OTHER: 2, MASTERCOUNT: 77}, lambda t: count(t, layout, 77, WHITE, "master", " P2") and
                       np.array_equal(t[y0:y1, x0 + 12:], s[y0:y1, x0 + 12:]))
    linked.wait(lambda: np.array_equal(linked.screen()[y0:y1, x0:], s[y0:y1, x0:]), "all of it again", 4)


def test_the_other_player_plays(linked, layout, other):
    """its waveform runs along where it is. Two of them here run at a third of the speed, and not the same: between two beats
    of the slower one it can be ahead, and each beat puts it right"""
    one, two = linked, linked.other
    if not one.u32(TRACK):
        one.load(USB)                                       # without a track of our own there is none
    two.load_there(TITLES[0], again=False)
    play(two)
    step, away, t = struct.unpack_from("<H", layout.b, layout.look + 32)[0] / 256 * 20 / 3, [], time.time()

    def right():
        last = sorted(np.abs(away[-15:]))
        return len(last) == 15 and last[2] < 60 and last[-1] < 60000 / 134
    while time.time() - t < 40 and not right():             # how slow the emulator is shows after some beats
        time.sleep(.3)
        a = two.u32(POSMS)
        state = other_state(two, layout, other[1])
        found = places(one, layout, state, 60)
        assert len(found) == 1, found                       # and always drawn right
        away.append(found[0] * step - (two.u32(POSMS) - a) / 2)
    print([round(v) for v in away])
    assert right()


def says(one, what, press, again=5):
    """press something on player 2 until its status says this. again: s until the next try, longer than the button is held"""
    for _ in range(4):
        press()
        t = time.time()
        while time.time() - t < again:
            if one.bytes(SAID + 0x124 * 2 + 0x78, 1)[0] == what:
                return True
            time.sleep(.1)
    return False


def follows(one, two, built, seconds):
    """ms from where the other player is to where ours has it, again and again"""
    names = subprocess.run([os.path.join(ROOT, "work", "sh-tools", "bin", "sh-elf-nm"), os.path.join(built, "ui.elf")],
                           capture_output=True, text=True, check=True).stdout
    pos = int(next(n for n in names.splitlines() if n.endswith(" _mate")).split()[0], 16)
    off, t = [], time.time()
    while time.time() - t < seconds:
        a, ours, b = two.u32(POSMS), one.u32(pos), two.u32(POSMS)
        off.append(ours - (a + b) // 2)
        time.sleep(.02)
    return np.array(off)


def test_how_far_apart_the_beats_are(linked, layout):
    """the same track on both, so the same tempo"""
    one, two = linked, linked.other
    two.load_there(TITLES[0], again=False)
    one.load(USB)
    play(one)
    play(two)
    one.wait(lambda: one.u32(POSMS) > 4000, "some beats", 40)
    beat, away = 60000 / 134, []

    def written():
        s = one.screen()
        for v in sorted(range(-240, 241), key=abs):
            if shows(s, layout, "apart", f"{abs(v)} ms" + (" LATE" if v > 0 else " EARLY" if v else ""), 0, 0x07E0 if abs(v) < 6 else None):
                return v
        return None
    for _ in range(12):
        time.sleep(.3)
        real, v = two.u32(POSMS) - one.u32(POSMS), written()
        assert v is not None
        away.append((v - real + beat / 2) % beat - beat / 2)
    print([round(v) for v in away])
    assert abs(np.median(away)) < 60
    pause(two)
    one.wait(lambda: shows(one.screen(), layout, "apart", ""), "nothing while the other one stands still", 5)
    pause(one)


def test_types_of_phase_meter(linked, layout, other):
    one, two = linked, linked.other
    if one.title() != TITLES[0]:
        one.load(USB)
    two.load_there(TITLES[0], again=False)
    x0, y0, x1, y1 = layout.mate
    choose(one, layout, 2, "phase")
    stopped_at(two, 300)
    state, free = other_state(two, layout, other[1]), np.r_[0:PLAYHEAD - 2 - x0, PLAYHEAD + 2 - x0:x1 - x0]
    ours = dict(pos=one.u32(WAVEPOS), beats=state["beats"])
    states = [state | {"pos": ms * 3 // 20} for ms, _ in state["beats"] if ms <= two.u32(POSMS) + 1][-2:]
    one.wait(lambda: any(np.array_equal(one.screen()[y0:y1, x0:x1][:, free], layout.lines(s, ours)[:, free]) for s in states), "the lines", 15)
    choose(one, layout, 1, "phase")
    dark = layout.background[y0:y1, x0:x1]

    def boxes():                                            # nothing but the original's boxes, whichever is lit, and no playhead
        s = one.screen()
        for name in [f"master beat {i}" for i in (1, 2, 3, 4)] + [f"beat {i}" for i in (1, 2, 3, 4)] + [f"beat {i}, master" for i in (2, 3, 4)]:
            place, lit, _ = layout.lamp(name)
            if np.array_equal(s[place], lit):
                s = s.copy()
                s[place] = layout.background[place]
        return np.array_equal(s[y0:y1, x0:x1], dark)
    one.wait(boxes, "the boxes", 4)
    choose(one, layout, 0, "phase")


def link_info(one, layout, **want):
    """the page is up and right; returns whether the cover is there"""
    got = one.screen()[:layout.rows]
    got[1, 1] = layout.info[1, 1]
    place = layout.card_cover(0)
    art, right = got[place].copy(), layout.link_info([want] if want else [])
    got[place] = right[place]
    return near(got, right) and (not want or (has_cover(art, want["title"], (54, 58), (0, 0, 108, 116)) if want["title"] in coverstick.COVER
                                              else np.array_equal(art, layout.info[place])))


def test_link_info(linked, layout):
    """INFO held: a card with what the other player has loaded, and what it does"""
    one, two = linked, linked.other

    def card(what, seconds=12, **now):
        def right():
            bpm = two.u32(PLAYBPM)                              # the slider wanders a little
            return any(link_info(one, layout, **known | dict(number=2, plays=False, sync=False, master=one.u32(MASTER) == 2, bpm=b) | now)
                       for b in (bpm, bpm - 1, bpm + 1))
        one.wait(right, what, seconds)
    two.slider(0)
    for title in (TITLES[1], TITLES[2], TITLES[0]):             # one of them has no cover
        two.load_there(title)
        play(two)                                               # it starts by itself, but not at once
        pause(two)
        if not one.u32(one.u32(PAGE)):
            one.touch(*INFO, ms=1100)
        one.wait(lambda: one.u32(one.u32(PAGE)) == 2, "the page", 3)
        assert one.u32(MODEW) == 1
        track = next(t for t in ALL if t[0] == title)
        known = dict(title=title, artist=written(coverstick.ARTIST.get(track[1], track[1])), key=coverstick.KEY[title])
        card(title, bpm=track[4] * 10)
    play(two)
    card("that it plays", plays=True)
    two.slider(.5)
    time.sleep(.5)
    assert abs(two.u32(PLAYBPM) - 1340) > 40
    card("its tempo", plays=True)
    two.slider(0)
    one.touch(757, 361)                                         # MASTER, here and there
    card("that it is not the master", plays=True, master=False)
    two.touch(748, 353)
    card("that it is the master", plays=True, master=True)
    for on in (True, False):
        two.touch(675, 353)
        card(f"SYNC {on}", plays=True, sync=on)
    one.touch(27, 26)
    one.wait(lambda: not one.u32(one.u32(PAGE)), "the playing screen", 3)


def test_link_info_gives_its_memory_back(linked):
    """each track the other player loads is asked about once while the page is up"""
    one, two = linked, linked.other
    pause(one)
    one.touch(*INFO, ms=1100)
    one.wait(lambda: one.u32(one.u32(PAGE)) == 2, "the page", 3)

    def settled():
        seen = []
        one.wait(lambda: seen.append(one.u32(HEAP_FREE)) or len(seen) > 8 and len(set(seen[-8:])) == 1, "a quiet heap", 15)
        return seen[-1]
    free = []
    for i in range(8):
        two.key("0x12:0x02")                                    # the next track
        time.sleep(2)
        free.append(settled())
    one.touch(27, 26)
    print(free)
    assert all(abs(a - b) < 40000 for a, b in zip(free[:4], free[4:])), free


def test_no_other_waveform_flashes_up_first(linked, layout):
    linked.load(LINK)
    pause(linked)
    assert_no_flash(linked, layout, 5)
    assert linked.title() == TITLES[1]


def test_tracks_over_link_give_their_memory_back(linked):
    linked.load(LINK, TITLES[3])

    def settled():
        seen = []
        linked.wait(lambda: seen.append(linked.u32(HEAP_FREE)) or len(seen) > 8 and len(set(seen[-8:])) == 1, "a quiet heap", 15)
        return seen[-1]
    free = []
    for i in range(12):                                     # three times round. The long one's costs 330,000, the others' 80,000
        assert linked.next_track() == TITLES[i % 4]
        free.append(settled())
    print(free)
    assert all(abs(a - b) < 40000 for a, b in zip(free[4:8], free[8:])), free       # the first time what the player keeps fills up


def test_key_sync(linked, layout):
    """the smallest shift that makes our key go with the other player's: the same signature, or a fifth away with the same mode"""
    one, two = linked, linked.other

    def row(sync, n, key):
        def right():
            s = one.screen()
            return key_sync(s, layout, sync) and shows(s, layout, "shift", f"{n:+}" if n else "0", colour=ORANGE if n else None) \
                and shows(s, layout, "key", f"{key} {n:+}" if n else key, colour=layout.tones["orange"] if n else None)
        one.wait(right, f"KEY SYNC {sync}, {key} {n:+}", 5)
    two.load_there(TITLES[0])                                   # 8A: Am
    one.load(LINK, TITLES[2])                                   # 12B: E
    pause(one)
    one.touch(*KEY, 120)
    row("off", 0, "12B")
    one.touch(*KEY_SYNC, 120)
    row("on", -4, "8B")                                         # C, not Am: a major key stays one
    one.touch(*KEY_SYNC, 120)
    row("off", 0, "12B")
    one.touch(*KEY_SYNC, 120)
    row("on", -4, "8B")
    one.touch(*KEY_DOWN, 120)                                   # by hand from here
    row("off", -5, "1B")
    one.touch(*KEY_SYNC, 120)
    row("on", -4, "8B")
    two.load_there(TITLES[1])                                   # F#m: they do not go together any more
    row("off", -4, "8B")
    one.touch(*KEY_SYNC, 120)
    row("on", 5, "11B")                                         # E to A
    one.load(LINK, TITLES[0])
    pause(one)
    row("off", 0, "8A")
    one.touch(*KEY_SYNC, 120)
    row("on", 2, "10A")                                         # Am to Bm, the neighbour of F#m, not down three
    one.touch(*KEY, 120)
    one.wait(lambda: not lamp(one.screen(), layout, "keys"), "the row closed", 3)


def test_track_filter_goes_by_the_master(linked, layout):
    """our own stick's list, by the BPM and the key of the other player, and of the track it has next"""
    from test_filter import MASTER as AS_MASTER, BUTTON, ON, number, on_page, relatives, wanted
    one, two = linked, linked.other
    one.load(USB, TITLES[1])
    two.load_there(TITLES[0], again=False)
    two.slider(0)
    play(two)

    def master():
        if one.u32(MASTER) != 2:
            two.touch(748, 353)
            time.sleep(1.5)
        return one.u32(MASTER) == 2
    one.wait(master, "master", 10)
    one.touch(*USB)
    one.wait(lambda: one.u32(MODEW) == 2 and one.title() == TRACKS and one.chosen(), "the tracks", 12)
    time.sleep(1)
    try:
        one.touch(*BUTTON, 1200)
        one.wait(lambda: on_page(one), "the page", 6)
        time.sleep(4)                                       # it has to hear first what the stick has kept
        one.touch(*layout.filter_parts[AS_MASTER], 150)
        one.wait(lambda: (wanted(one)["bpm"], wanted(one)["key"]) == (134, number("8A")), "134 BPM, 8A", 8)
        two.load_there(TITLES[3])
        play(two)
        one.wait(master, "master", 10)
        one.wait(lambda: (wanted(one)["bpm"], wanted(one)["key"]) == (122, number("5B")), "122 BPM, 5B", 12)
        assert wanted(one)["by"] == {"bpm", "key", "master"}
        time.sleep(1)
        y, x, want = layout.filter_page(True, one.u32(0x0DA77DE8), 122, "5B", relatives(number("5B")), wanted(one)["spread"], by={"bpm", "key"}, master=True)
        one.wait(lambda: near(one.screen()[y, x], want), "the page with them", 5)
    finally:
        if on_page(one):                                    # off again, for the tests that come after this one
            one.touch(*layout.filter_parts[AS_MASTER], 150)
            time.sleep(1.5)
            one.touch(*layout.filter_parts[ON], 150)
            one.wait(lambda: one.u32(0x0DA77DE8) == len(TITLES), "all tracks", 8)
            one.touch(27, 26)
            time.sleep(1.5)
        one.touch(110, 26)
        one.wait(lambda: one.u32(MODEW) == 1, "the playing screen", 6)
    assert one.alive()


# these two late: after them the sound processor of the emulated player 2 lags behind for some time
def test_the_other_player_in_a_loop(linked, built):
    """back to its start at once, not a beat later: the packets of the beats say 1 to 4 all the same, in the loop or behind it"""
    one, two = linked, linked.other
    if not one.u32(TRACK):
        one.load(USB)
    two.load_there(TITLES[0], again=False)
    stopped_at(two, 250)
    play(two)
    time.sleep(5)                                           # so soon after a jump it takes no loop, two of them play that slowly here
    try:
        assert says(one, 4, lambda: two.d.key("0x10:0x10:2500")), "it is in no loop"     # LOOP IN, held: 4 beats
        time.sleep(3)                                       # once around
        off = follows(one, two, built, 25)
    finally:
        two.key("0x10:0x04")
    print(len(off), np.median(off), np.flatnonzero(abs(off) > 300), off[abs(off) > 300])
    assert abs(np.median(off)) < 60
    assert np.mean(abs(off) > 300) < .008                   # the moment of the jump itself


def test_the_other_player_while_cue_is_held(linked, built):
    """it says it does not play then, and does"""
    one, two = linked, linked.other
    two.load_there(TITLES[0], again=False)
    play(two)
    time.sleep(3)
    pause(two)
    assert says(one, 6, lambda: two.key("0x10:0x02")), "it has no cue point here"
    one.wait(lambda: abs(follows(one, two, built, .1)).max() < 10, "the cue point, on a beat", 3)
    cue = two.u32(POSMS)
    assert says(one, 7, lambda: two.d.key("0x10:0x02:15000"), again=17), "it does not play"
    one.wait(lambda: two.u32(POSMS) > cue + 3.2 * 60000 / 134, "three beats, to see how slow the emulator is", 10)
    off = follows(one, two, built, 3)
    print(len(off), np.median(off), off.min(), off.max())
    one.wait(lambda: one.bytes(SAID + 0x124 * 2 + 0x78, 1)[0] == 6, "the button let go", 18)
    assert abs(np.median(off)) < 60 and abs(off).max() < 60000 / 134


def test_the_other_player_loses_its_stick(linked, other):
    linked.load(LINK)
    linked.other.d.unplug()
    time.sleep(3)
    assert linked.alive()
    linked.load(USB)
    assert linked.title() == TITLES[0] and linked.alive()
    linked.other.d.plug(other[0])                           # for a test that comes after this one
    time.sleep(4)
