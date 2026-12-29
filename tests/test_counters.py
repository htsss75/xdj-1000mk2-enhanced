"""Beside the CALL buttons and in the info row: the bar counters, the beats, who is the tempo master, A.HOT CUE."""
import time

import numpy as np
import pytest
from conftest import BPM100, TRACK
from layout import LAMPS, OVER, OVER_WIDTH
from test_screen import shows
from test_wave import CUE, MARKS, MEMORY, WAVEPOS, moves, pause, play

HOTLOAD, PLAYER, BEAT, ISMASTER, MASTER, MASTERBEAT = 0x0E341394, 0x0E3413C0, 0x0E341400, 0x0E341404, 0x0E341408, 0x0E34140C
COUNT, OTHER, MASTERCOUNT, NEEDLED = 0x0E341424, 0x0E341428, 0x0E34142C, 0x0E341430
TEMPO, RANGENO, RANGE, SPEED, FOLLOWS = 0x0E3413C8, 0x0E3413A8, 0x0D5AEA84, 0x0D5AEA80, 0x0D5AEA88
SOON, GREEN, WHITE = 0xE9C6, 0x07E0, 0xFFFF
ALONE = {ISMASTER: 0, MASTER: 0, MASTERBEAT: 0, BEAT: 0, COUNT: -1, MASTERCOUNT: -1, NEEDLED: 0}


def bars(beats):
    """as the firmware writes it: a full bar is beat 4 of the one before"""
    if beats in (-1, 0xFFFFFFFF):
        return "--.-"
    return f"{(beats - 1) // 4 % 100:02d}.{(beats - 1) % 4 + 1}" if beats else "00.0"


def count(screen, layout, beats, colour=None, who="", also=""):
    """the counter (who="master": the upper one) and its word, in one colour"""
    return shows(screen, layout, who + "bars", bars(beats), colour=colour) and \
        shows(screen, layout, who + "label", "Bars" + also, colour=colour) if who else \
        shows(screen, layout, "bars", bars(beats), colour=colour) and shows(screen, layout, "barslabel", "Bars", colour=colour)


def lit(screen, layout):
    """the names of the lamps that are lit, of those about beats and masters"""
    out = set()
    for name in LAMPS:
        if "beat" in name or "master" in name:
            x, y, w, h, on = layout.lamps[LAMPS[name]]
            if np.array_equal(screen[y:y + h, x:x + w], on):
                out.add(name)
    return out


def test_player_number(player, layout):
    assert player.u32(PLAYER) == 1 and shows(player.screen(), layout, "player", "1")
    for number, text in ((3, "3"), (0, "-")):
        assert player.hold({PLAYER: number}, lambda s: shows(s, layout, "player", text))


def test_the_tempo_is_what_the_original_shows(start, layout):
    """not the speed the player runs at, which can be anything while it is not following. It may not play again after this"""
    player = start()
    for value, range_, follows, speed, text in ((0, 1, 0, -10000, "0.00"), (-447, 1, 0, 0, "-4.47"), (1234, 2, 0, -10000, "+12.34"),
                                                (-125, 3, 0, 0, "-12.5"), (1340, 1, 1, 469, "+4.69")):
        assert player.hold({TEMPO: value, RANGENO: range_ + 1, RANGE: range_, FOLLOWS: follows, SPEED: speed},
                           lambda s: shows(s, layout, "tempo", text)), text


def test_beats_follow_the_music(player, layout):
    play(player)
    seen, t = set(), time.time()
    while len(seen) < 4 and time.time() - t < 20:
        a, s, b = player.u32(BEAT), player.screen(), player.u32(BEAT)
        if a == b:                                          # else it changed meanwhile
            now = lit(s, layout)
            if now == {"master", "beat 1" if a == 1 else f"beat {a}, master"}:
                seen.add(a)
    assert seen == {1, 2, 3, 4}


def test_bars_to_the_next_memory_point(player, layout):
    def marks(which):
        return np.nonzero(np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3] & which)[0]
    play(player)
    time.sleep(1)
    pause(player)
    assert not moves(player) and count(player.screen(), layout, -1)
    for press, which in ((lambda: player.key(CUE), 4), (lambda: player.original(*MEMORY), 3)):
        for _ in range(4):                                  # right after a stop the firmware may miss one
            if not len(marks(which)):
                press()
                time.sleep(.8)
    (point,) = marks(3)
    beat = 150 * 6000 / player.u16(BPM100)                  # in the firmware's 1/150 s
    play(player)                                            # on the cue point it refuses needle search
    time.sleep(1)
    pause(player)
    for before in (25, 10):
        player.touch(round(OVER + OVER_WIDTH * (point - before * beat) / player.u32(TRACK)), 440, 400)
        player.wait(lambda: abs(player.u32(COUNT) - before) < 6, f"about {before} beats", 4)      # it jumps to a bar
        time.sleep(.3)
        n = player.u32(COUNT)
        assert abs(n - (int(point) - player.u32(WAVEPOS)) / beat) < 1.05       # both are rounded to 1/150 s
        player.wait(lambda: count(player.screen(), layout, n, SOON if n <= 16 else None), f"{bars(n)} bars", 3)


def test_bars_to_the_finger(player, layout):
    """playing, a finger on the overview shows how far that place is, in green"""
    player.touch(round(OVER + OVER_WIDTH * .1), 440, 400)
    time.sleep(.6)
    play(player)
    time.sleep(.5)
    player.touch(700, 440, 300)
    player.wait(lambda: player.u32(NEEDLED) == 1, "the needle", 4)
    time.sleep(.3)                                          # PLAY at the very moment the finger goes up: the firmware drops the count
    pause(player)
    n = player.u32(COUNT)
    assert 16 < n < 1000
    player.wait(lambda: count(player.screen(), layout, n, GREEN), f"{bars(n)} bars in green", 3)


@pytest.mark.parametrize("beats", [0, 1, 4, 16, 17, 64, 399, 404])
def test_how_a_count_is_written(player, layout, beats):
    colour = SOON if beats <= 16 else None
    assert player.hold(ALONE | {COUNT: beats, MASTER: 2, OTHER: 2, MASTERCOUNT: beats},
                       lambda s: count(s, layout, beats, colour) and count(s, layout, beats, colour, "master"))


@pytest.mark.parametrize("who", [1, 2, 3, 4, 5, 6])
def test_another_master(player, layout, who):
    """its number, its beat and its count. A mixer and rekordbox say which player they count for"""
    name = {5: "mixer", 6: "rekordbox"}.get(who, who)
    text = (WHITE, "master", " P2") if who > 4 else (None, "master")
    for beat in (1, 2, 3, 4):
        assert player.hold(ALONE | {MASTER: who, MASTERBEAT: beat, BEAT: 5 - beat, OTHER: 2, MASTERCOUNT: 77},
                           lambda s: lit(s, layout) == {f"master is {name}", f"master beat {beat}", f"beat {5 - beat}"} and
                           count(s, layout, 77, *text))


def test_in_step_with_the_master(player, layout):
    """our beats have the master's colour then, but MASTER is not lit: the other one is it"""
    assert player.hold(ALONE | {ISMASTER: 1, MASTER: 2, MASTERBEAT: 3, BEAT: 3},
                       lambda s: lit(s, layout) == {"master is 2", "master beat 3", "beat 3, master"})


def test_nobody_is_master(player, layout):
    assert player.hold(ALONE, lambda s: not lit(s, layout))


def test_auto_hot_cue(player, layout):
    """HOT CUE AUTO LOAD: white as set in rekordbox, red when on, nothing when off"""
    assert not np.array_equal(layout.lamps[LAMPS["autohot"]][4], layout.lamps[LAMPS["autohot on"]][4])
    x, y, w, h, _ = layout.lamps[LAMPS["autohot"]]
    box = slice(y, y + h), slice(x, x + w)
    for value, want in ((0, layout.background[box]), (1, layout.lamps[LAMPS["autohot"]][4]),
                        (2, layout.lamps[LAMPS["autohot on"]][4]), (0, layout.background[box])):
        assert player.hold({HOTLOAD: value}, lambda s: np.array_equal(s[box], want))
