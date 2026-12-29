"""The player's own keys: loops with TAG TRACK and the rotary selector, SHORTCUT, and how fast VINYL lets go."""
import socket
import time

import numpy as np
import pytest
from conftest import MODEW, POSMS
from test_page import CLOSE, PAGE, value
from test_screen import lamp, shows
from test_wave import MARKS, TRACK, WAVEZOOM, choose, pause, play

LOOPON, LOOPSIZE, CLOCK, ICON = 0x0D5AE89C, 0x0E341438, 0x0CFCCED8, 0x0DA77DF8
KNOB = 0x0E3251AC                                       # VINYL SPEED ADJUST, as the firmware has noted it
SIZES = {"1/4": 8, "1/2": 10, "1": 12, "2": 13, "4": 14, "8": 15, "16": 16, "32": 17}
TAG, PUSH, SHORT, SHORTCUT, PLAY, PLATTER, VINYL = "0x13:8", "0x11:1", ":200:or", "0x13:16", "0x10:1", "0x0F:32", "0x14:1"


def send(player, spec):
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(spec.encode(), ("127.0.0.1", player.d.KEYPORT))


def turn(player, n):
    send(player, f"0x0e:{n % 256}:0:rot")


def loop(player):
    """(is there one, its length's number, first and last entry of the waveform in it)"""
    f = np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3]
    i = np.nonzero(f & 8)[0]
    return player.bytes(LOOPON, 1)[0] == 1, player.u32(LOOPSIZE), int(i[0]) if len(i) else None


@pytest.fixture
def tag(player):
    """TAG TRACK, held"""
    play(player)
    send(player, TAG + ":0:hold")
    time.sleep(.3)
    yield
    send(player, TAG + ":0:rel")
    time.sleep(.5)
    if player.bytes(LOOPON, 1)[0] == 1:
        player.key("0x10:4")


def test_loops_with_the_selector(player, layout, tag):
    zoom, icon = player.u32(WAVEZOOM), player.u32(ICON)

    def says(text, on):
        s = player.screen()
        return shows(s, layout, "loop", text, colour=None if on else layout.tones["ink"]) and lamp(s, layout, "choosing")
    turn(player, -9)                                        # from any length to the shortest
    player.wait(lambda: says("1/4", False), "the shortest", 3)
    for text in list(SIZES)[1:5]:                           # it says what is chosen, and nothing starts
        turn(player, 1)
        player.wait(lambda: says(text, False), text, 3)
    assert not loop(player)[0]
    send(player, PUSH + SHORT)
    player.wait(lambda: loop(player)[:2] == (True, SIZES["4"]) and says("4", True), "a loop of 4", 4)
    start = loop(player)[2]
    for n, text in ((1, "8"), (-1, "4"), (-2, "1"), (1, "2"), (9, "32"), (1, "32"), (-3, "4")):     # it keeps where it starts
        time.sleep(.7)
        turn(player, n)
        player.wait(lambda: loop(player) == (True, SIZES[text], start) and says(text, True), f"{n:+d}: {text}", 4)
    send(player, PUSH + SHORT)
    player.wait(lambda: not loop(player)[0], "the loop's end", 4)
    send(player, TAG + ":0:rel")
    player.wait(lambda: not lamp(player.screen(), layout, "choosing"), "the frame to go", 4)
    time.sleep(.5)
    assert player.u32(WAVEZOOM) == zoom and player.u32(ICON) == icon and not loop(player)[0]      # not zoomed, not tagged
    turn(player, 1)
    player.wait(lambda: player.u32(WAVEZOOM) == zoom + 1, "one zoom level, as ever", 3)
    turn(player, -1)
    player.wait(lambda: player.u32(WAVEZOOM) == zoom, "and back", 3)


def test_a_push_starts_a_loop_as_long_as_the_last(player, tag):
    turn(player, -9)
    time.sleep(.3)
    turn(player, 3)
    time.sleep(.3)
    send(player, TAG + ":0:rel")
    time.sleep(1.5)
    send(player, TAG + ":0:hold")
    time.sleep(.3)
    send(player, PUSH + SHORT)
    player.wait(lambda: loop(player)[:2] == (True, SIZES["2"]), "a loop of 2", 4)


def test_tag_track_still_tags(player, layout):
    """when it is let go, held or not; and there is a tick in front of the title"""
    assert not lamp(player.screen(), layout, "tagged")
    for tagged, ms in ((True, 200), (False, 1500), (True, 1500), (False, 200)):
        send(player, f"{TAG}:{ms}:or")
        player.wait(lambda: lamp(player.screen(), layout, "tagged") == tagged, f"tagged: {tagged}", 5)
        time.sleep(1)


def test_the_shortcut_key(player):
    """our page, and the original's when it is held"""
    def up():
        return player.u32(MODEW), player.u32(player.u32(PAGE))
    for ms, there in ((200, (1, 1)), (200, (1, 0)), (1500, (10, 0)), (200, (1, 0))):
        send(player, f"{SHORTCUT}:{ms}:or")
        player.wait(lambda: up() == there, f"{there} after {ms} ms", 5)
        time.sleep(1)
        assert up() == there


def speed(player, ms=300):
    """of the sound, against the player's own clock. The emulated sound runs at a quarter or at two thirds of that, and changes over at will"""
    a, t = player.u32(POSMS), player.u32(CLOCK)
    while player.u32(CLOCK) - t < ms:
        time.sleep(.03)
    return (player.u32(POSMS) - a) / (player.u32(CLOCK) - t)


def test_vinyl_release(player, layout):
    """the knob turned to slow. INSTANT: at full speed at once when the platter is let go and after PLAY; the stops stay slow"""
    def knob(value):
        send(player, f"0x02:{value}:0:lvl")
        time.sleep(.3)

    def told():
        return player.u32(KNOB)
    play(player)
    send(player, VINYL + SHORT)
    time.sleep(1)
    try:
        for instant in (0, 1, 0):
            choose(player, layout, instant, "vinyl")
            assert value(player, "vinyl") == instant
            for stop, go in ((PLATTER + ":0:hold", PLATTER + ":0:rel"), (PLAY + SHORT, PLAY + SHORT)):
                knob(255)
                assert told() == (0 if instant else 255)
                send(player, stop)
                time.sleep(.1)
                assert told() == 255 and speed(player) > .1, "it stops slowly, whatever is chosen"
                knob(0)
                player.wait(lambda: speed(player) == 0, "it to stand", 6)
                knob(255)
                send(player, go)
                time.sleep(.1)
                now = speed(player)
                assert told() == (0 if instant else 255) and (now > .18 if instant else now < .08), (instant, stop, now)
                knob(0)
    finally:
        send(player, PLATTER + ":0:rel")
        knob(0)
        send(player, VINYL + SHORT)
