"""The playing screen: what is on the display, pixel for pixel."""
import time

import numpy as np
import pytest
from conftest import BPM100, LENMS, MODEW, POSMS
from layout import BROWSE, EYE, INFO, SOON
from make_test_tracks import TRACKS

# our button, the one that closes the screen again, the screen
NAV = {"browse": (BROWSE, (178, 32), 2), "info": (INFO, (618, 32), 4)}
GREY = 110 * 31 // 255 << 11 | 110 * 63 // 255 << 5 | 110 * 31 // 255


def shows(screen, layout, source, text, n=0, colour=None):
    (x0, y0, x1, y1), want = layout.text(source, text, n, colour)
    return np.array_equal(screen[y0:y1, x0:x1], want)


def lamp(screen, layout, name):
    place, lit, free = layout.lamp(name)
    got = screen[place]
    if not (got != lit)[free].any():
        return True
    assert not (got != layout.background[place])[free].any(), f"{name}: neither lit nor unlit"
    return False


def clock(ms):
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}"


def test_background_is_ours(player, layout):
    m = layout.still()
    wrong = int((player.screen() != layout.background)[m].sum())
    assert wrong == 0, f"{wrong} of {m.sum()} still pixels differ"


def test_firmware_keeps_running(player):
    assert player.alive()


def test_track_values(player, layout):
    for _ in range(2):
        t = next(t for t in TRACKS if t[0] == player.title())
        bpm, seconds = t[4], t[7] * 4 * 60 / t[4] + 1
        assert abs(player.u32(LENMS) / 1000 - seconds) < 1.5
        s = player.screen()
        assert shows(s, layout, "title", t[0])
        assert shows(s, layout, "length", clock(player.u32(LENMS)))
        assert shows(s, layout, "bpm", str(bpm)) and shows(s, layout, "bpm10", ".0")
        assert player.u16(BPM100) == bpm * 100
        player.next_track()


def test_remaining_time_follows(player, layout):
    a = player.u32(POSMS)
    s = player.screen()
    b = player.u32(POSMS)
    left = {clock(max(0, player.u32(LENMS) - p)) for p in range(a - 200, b + 200, 50)}
    assert any(shows(s, layout, "remain", t, colour=c) for t in left for c in (None, SOON)), left


@pytest.mark.parametrize("name,key", [("quantize", "0x13:0x01"), ("mt", "0x14:0x04")])
def test_lamp_follows_its_key(player, layout, name, key):
    was = lamp(player.screen(), layout, name)
    for want in (not was, was):
        player.key(key)
        player.wait(lambda: lamp(player.screen(), layout, name) == want, f"{name} lit={want}", 4)


def test_tempo_range_goes_round(player, layout):
    """in the colour it has on Pioneer's other players, see design.py"""
    names, seen = ("range 6", "range 10", "range 16", "range wide"), []

    def is_lit(s, name):                                    # one of the four always is
        (y, x), look, free = layout.lamp(name)
        return np.array_equal(s[y, x][free], look[free])
    for _ in range(4):
        s = player.screen()
        seen += [n for n in names if is_lit(s, n)]
        player.key("0x14:0x02")
        player.wait(lambda: not is_lit(player.screen(), seen[-1]), "the next range", 4)
    assert sorted(seen) == sorted(names)


def test_auto_cue_shows_when_it_is_on(player, layout):
    was = lamp(player.screen(), layout, "autocue")
    for want in (not was, was):
        player.d.key("0x13:0x02:2000")                      # TIME MODE, held
        time.sleep(2.6)                                     # and let go again
        player.wait(lambda: lamp(player.screen(), layout, "autocue") == want, f"AUTO CUE shown={want}", 6)


def test_loop_length(player, layout):
    """orange in a loop, grey after it, like the firmware's own"""
    def showing(text, colour=None):
        player.wait(lambda: shows(player.screen(), layout, "loop", text, colour=colour), f"loop {text}", 5)
    def arrows(looping):                                    # the CALL buttons show what they do: 1/2X and 2X in a loop
        player.wait(lambda: lamp(player.screen(), layout, "looping") == looping, f"1/2X and 2X shown={looping}", 5)
    showing("--", GREY)
    arrows(False)
    player.d.key("0x10:0x10:1500")                          # LOOP IN, held: 4 beats
    showing("4")
    arrows(True)
    for half, text in ((1, "2"), (1, "1"), (1, "1/2"), (1, "1/4"), (0, "1/2"), (0, "1"), (0, "2"), (0, "4"), (0, "8")):
        player.touch(32 if half else 71, 93)                # in a loop the CALL buttons halve and double it
        showing(text)
    player.key("0x10:0x04")                                 # EXIT
    player.wait(lambda: any(shows(player.screen(), layout, "loop", t, colour=GREY) for t in ("8", "4")), "a grey length", 5)
    arrows(False)
    player.key("0x13:0x01")                                 # a loop that is no number of beats
    player.key("0x10:0x10")
    time.sleep(1.7)
    player.key("0x10:0x08")
    showing("--")
    player.key("0x10:0x04")
    player.key("0x13:0x01")


@pytest.mark.parametrize("name", NAV)
def test_other_screens_come_and_go(player, layout, name):
    there, back, mode = NAV[name]
    player.touch(*there)
    player.wait(lambda: player.u32(MODEW) == mode, name)
    time.sleep(.6)                                          # the list is a full paint of its own
    paints = player.count("full paints")
    player.touch(*back)
    player.wait(lambda: player.u32(MODEW) == 1 and player.count("full paints") == paints + 1, "the player again")
    player.wait(lambda: not (player.screen() != layout.background)[layout.still()].any(), "a clean repaint", 4)


def test_the_eye_hides_the_title(player, layout):
    """and the cover; the next track's too, until it is touched again"""
    def cover():
        return player.screen()[12:53, 70:110]
    def state(is_hidden):
        s = player.screen()
        return lamp(s, layout, "title hidden") == is_hidden and shows(s, layout, "title", "" if is_hidden else player.title())
    player.wait(lambda: state(False), "the title", 4)
    player.touch(*EYE, 150)
    player.wait(lambda: state(True), "no title", 3)
    assert np.array_equal(cover(), layout.background[12:53, 70:110])
    player.next_track()
    assert state(True) and np.array_equal(cover(), layout.background[12:53, 70:110])
    player.key("0x13:0x04")                                 # BROWSE, and back: all of it is painted again
    player.wait(lambda: player.u32(MODEW) == 2, "the list", 4)
    time.sleep(.6)
    paints = player.count("full paints")
    player.touch(*NAV["browse"][1])
    player.wait(lambda: player.u32(MODEW) == 1 and player.count("full paints") > paints and state(True), "the playing screen, still without a title", 5)
    player.touch(*EYE, 150)
    player.wait(lambda: state(False), "the title", 3)
