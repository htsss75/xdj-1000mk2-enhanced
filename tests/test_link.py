"""Two linked players: tracks from the other one's stick (LINK). The other one is an unmodified player, with a stick made for this."""
import os
import shutil
import signal
import socket
import struct
import tempfile
import time

import coverstick
import numpy as np
import pytest
from conftest import LENMS, MODEW, STICK, TRACK, Deck, analyses
from layout import BANDS, BLUE, LINK, ORANGE, RGB, SPLIT
from test_analysis import HEAP_FREE
from test_screen import lamp, shows
from test_wave import analysis, assert_drawn, assert_no_flash, choose, pause, play

USB = 26, 26
MASTER, SYNC, FOLLOWS = 0x0E341408, 0x0D5AE918, 0x0D5AEA88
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
    shutil.copyfile(STICK, out)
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

    def __init__(self, module, built=None):
        self.d, self.counters = module, None
        if built:
            import tryui
            self.counters = tryui.install(built, module)

    def choose(self, line):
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
        self.touch(*source)
        self.wait(lambda: self.u32(MODEW) == 2 and self.title() in ("USB", TRACKS) and self.chosen(), "a list", 12)
        time.sleep(.5)
        if self.title() == "USB":                           # later on it opens where it was left
            self.choose(2)
            self.press(lambda: self.title() == TRACKS, "tracks")
        self.choose(TITLES.index(title))
        self.press(lambda: self.u32(MODEW) == 1, "track")
        self.wait(lambda: self.title() == title and 0 < self.u32(LENMS) < 6000000 and self.u32(TRACK), title, 12)
        time.sleep(.5)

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
            return shows(s, layout, "tempo", text(real)) and shows(s, layout, "slider", *(["TEMPO"] if slider is None else ["SLIDER " + text(slider), 0, ORANGE]))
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
    two.key("0x13:0x04")
    two.wait(lambda: two.u32(MODEW) == 2 and two.title() == "USB" and two.chosen(), "a list", 10)
    two.choose(2)
    two.press(lambda: two.title() == TRACKS, "tracks")
    two.choose(0)
    two.press(lambda: two.u32(MODEW) == 1, "track")
    one.slider(0)
    two.slider(.2)
    play(one)
    until(lambda: two.touch(748, 353), lambda: one.u32(MASTER) == 2, "master")
    until(lambda: one.touch(709, 368), lambda: one.u32(FOLLOWS) == 1, "SYNC")
    real = two.percent()                                    # the same track on both
    assert abs(real - 200) <= 20
    says(real, 0)
    assert lamp(one.screen(), layout, "sync") and not lamp(one.screen(), layout, "master")
    one.slider(.5)
    time.sleep(.5)
    assert abs(one.percent() - 500) <= 20
    says(real, one.percent())
    until(lambda: one.touch(709, 368), lambda: not one.bytes(SYNC, 1)[0], "SYNC off")
    says(real, one.percent())
    for part in np.arange(.5, .1, -.02):
        one.slider(part)
    assert not one.u32(FOLLOWS)
    one.slider(-.15)
    time.sleep(.5)
    says(one.percent(), None)
    two.slider(0)
    one.slider(0)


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


def test_the_other_player_loses_its_stick(linked):
    linked.load(LINK)
    linked.other.d.unplug()
    time.sleep(3)
    assert linked.alive()
    linked.load(USB)
    assert linked.title() == TITLES[0] and linked.alive()
