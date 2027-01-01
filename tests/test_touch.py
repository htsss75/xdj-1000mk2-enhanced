"""The drawn buttons: a finger on them does what the original button or key does."""
import os
import socket
import time

import numpy as np
import pytest
from conftest import LENMS, MODEW, POSMS
from layout import BROWSE, INFO, LINK, Layout, OVER, OVER_WIDTH, REKORDBOX

POPUP, MARKS = 0x0DA77D90, 0x0DA7B920 + 0x2EE10
SOUND = 0x0B5DF804                                      # the position the sound is at, ms: after CALL it comes a second behind the screen's
RANGE, SLIP, SYNC, MT, QUANTIZE = 0x0D5AEA84, 0x0D5AE8DC, 0x0D5AE918, 0x0D5B0E64, 0x0C7A485C
MEMORY, DELETE, CALL_BACK = (748, 190), (675, 190), (32, 87)      # the first two: on the original screen only
CLOSE = {1: (770, 26), 2: (173, 26), 3: (397, 26), 4: (624, 26), 6: (165, 37)}     # all ours, but for UTILITY. 1: the window over the playing screen


def mode(player):
    return player.u32(MODEW)


def home(player):
    """back to the playing screen, from wherever a test ended"""
    for _ in range(5):
        if mode(player) == 1 and not player.bytes(POPUP, 1)[0] & 8:
            return
        player.touch(*CLOSE[mode(player)])
        time.sleep(1)
    pytest.fail(f"stuck in screen {mode(player)}")


def pause(player):
    """out of play. Not the wait at a cue point: the firmware refuses needle search there"""
    def moves():
        a = player.u32(POSMS)
        time.sleep(.25)
        return player.u32(POSMS) != a
    if not moves():
        player.key("0x10:0x01")
        player.wait(moves, "play", 4)
    player.key("0x10:0x01")
    player.wait(lambda: not moves(), "pause", 4)


@pytest.fixture(autouse=True)
def at_home(player):
    home(player)
    yield
    home(player)
    time.sleep(.4)


@pytest.mark.parametrize("spot,want", [(BROWSE, 2), (INFO, 4)], ids=["browse", "info"])
def test_screens_open(player, spot, want):
    player.touch(*spot)
    player.wait(lambda: mode(player) == want, f"screen {want}", 4)


@pytest.mark.parametrize("spot", [(27, 26), LINK, REKORDBOX], ids=["usb", "link", "rekordbox"])
def test_sources_open(player, spot):
    player.menu(spot) if spot in (LINK, REKORDBOX) else player.touch(*spot)
    player.wait(lambda: mode(player) == 2, "the list", 4)


def test_the_other_lines_of_the_menu(player, layout, built):
    """see test_menu.py for the menu itself"""
    player.previous()
    look = Layout(os.path.join(built, "ui.blob"), 1)
    rows, columns, title = look.list_title("LOAD PREVIOUS TRACK", 0x24)
    assert np.array_equal(player.screen()[rows, columns], title)
    home(player)
    player.wait(lambda: not (player.screen() != layout.background)[layout.still()].any(), "our screen again", 4)
    player.utility(layout)


@pytest.mark.parametrize("spot,at,presses", [((701, 362), SYNC, 2), ((37, 460), SLIP, 2), ((565, 362), MT, 2),
                                             ((37, 403), QUANTIZE, 2), ((509, 362), RANGE, 4), ((432, 366), RANGE, 4)],
                         ids=["sync", "slip", "master tempo", "quantize", "tempo range", "tempo range by the tempo"])
def test_switches(player, spot, at, presses):
    seen = [player.bytes(at, 1)[0]]
    for _ in range(presses):
        player.touch(*spot)
        player.wait(lambda: player.bytes(at, 1)[0] != seen[-1], "the switch", 4)
        time.sleep(.5)
        seen.append(player.bytes(at, 1)[0])             # and it has changed once only
    assert seen[0] == seen[-1] and len(set(seen)) == presses


def test_memory_call_delete(player):
    def points():
        n = player.u32(MARKS - 0x2EE10)
        return int((np.frombuffer(player.bytes(player.u32(MARKS), 12 * n), "<u4")[::3] & 3 > 0).sum())
    def until(press, n):
        for _ in range(4):                              # right after a stop the firmware may miss one
            press()
            t = time.time()
            while time.time() - t < 2:
                if points() == n:
                    return time.sleep(.5)
                time.sleep(.1)
        pytest.fail(f"never {n} memory points")
    pause(player)
    player.key("0x10:0x02")                             # CUE: the cue point is here now
    until(lambda: player.original(*MEMORY), 1)
    until(lambda: player.original(*DELETE), 0)
    until(lambda: player.original(*MEMORY), 1)
    here = player.u32(POSMS)                            # not before: CUE can take a while to move to the beat
    player.key("0x10:0x01")
    time.sleep(1)
    assert player.u32(POSMS) > here + 200
    player.touch(*CALL_BACK)
    # CUE goes on to find the exact place for some three seconds, 1 to 5 ms further: the point has that one, perhaps not "here" yet
    player.wait(lambda: all(abs(player.u32(a) - here) < 10 for a in (POSMS, SOUND)), "the point called")
    for _ in range(2):                                  # the first DELETE after CALL does nothing: the firmware's own way
        time.sleep(.5)
        player.original(*DELETE)
    player.wait(lambda: points() == 0, "no memory point", 4)


def test_needle_search(player):
    pause(player)
    for part in (.5, .9, .1):
        player.touch(round(OVER + OVER_WIDTH * part), 440, 400)
        player.wait(lambda: abs(player.u32(POSMS) / player.u32(LENMS) - part) < .015, f"{part:.0%} of the track", 4)
    player.key("0x10:0x01")


@pytest.mark.parametrize("spot", [(165, 37), (299, 37), (51, 161), (675, 190), (748, 190), (675, 264), (400, 200)],
                         ids=lambda s: f"{s[0]},{s[1]}")
def test_unseen_original_buttons_are_dead(player, spot):
    marks = player.bytes(player.u32(MARKS), 60000)
    player.touch(*spot)
    time.sleep(.8)
    assert mode(player) == 1 and player.bytes(player.u32(MARKS), 60000) == marks


def test_one_press_does_not_go_on_in_the_next_screen(player):
    """the stick's list opens under the finger, and its button there, which opens a window, must not be pressed"""
    player.touch(27, 26, 1200)
    time.sleep(.6)
    assert mode(player) == 2 and not player.bytes(POPUP, 1)[0] & 8


def test_a_sliding_finger_stays_with_its_button(player):
    slip, quantize = player.bytes(SLIP, 1), player.bytes(QUANTIZE, 1)
    q = player.d.Qmp()

    def finger(x, y, *more):
        q("input-send-event", events=[{"type": "abs", "data": {"axis": a, "value": round(v * 32767 / m)}}
                                      for a, v, m in (("x", x, 799), ("y", y, 479))] + list(more))
        time.sleep(.5)

    def button(down):
        return {"type": "btn", "data": {"down": down, "button": "left"}}
    finger(37, 460, button(True))                       # down on SLIP
    finger(37, 403)                                     # over to QUANTIZE
    finger(37, 403, button(False))
    q.f.close()                                         # the deck listens to one of these at a time
    q.s.close()
    assert player.bytes(SLIP, 1) != slip and player.bytes(QUANTIZE, 1) == quantize
    player.touch(37, 460)


def test_pressed_button_lights_up(player, layout):
    def box():
        return player.screen()[70:105, 53:89]
    want = layout.background[70:105, 53:89]
    assert np.array_equal(box(), want)
    tap = b"71:87:1200:tap"                              # CALL >; not touch(): that keeps screen() waiting
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(tap, ("127.0.0.1", player.d.KEYPORT))
    player.wait(lambda: (box() != want).mean() > .9, "the pressed look", 3)
    player.wait(lambda: np.array_equal(box(), want), "the button as it was", 3)
