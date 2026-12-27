"""The playing screen: what is on the display, pixel for pixel."""
import numpy as np
import pytest
from conftest import BPM100, LENMS, MODEW, POSMS
from layout import LAMPS
from make_test_tracks import TRACKS

# our button, the original one that closes the screen again, the screen
NAV = {"browse": ((471, 26), (165, 37), 2), "info": ((599, 26), (433, 37), 4), "perform": ((727, 26), (712, 37), 7)}


def shows(screen, layout, source, text, n=0):
    (x0, y0, x1, y1), want = layout.text(source, text, n)
    return np.array_equal(screen[y0:y1, x0:x1], want)


def lamp(screen, layout, name):
    x, y, w, h, lit = layout.lamps[LAMPS[name]]
    got = screen[y:y + h, x:x + w]
    if np.array_equal(got, lit):
        return True
    assert np.array_equal(got, layout.background[y:y + h, x:x + w]), f"{name}: neither lit nor unlit"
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
    assert any(shows(s, layout, "remain", t) for t in left), left


@pytest.mark.parametrize("name,key", [("quantize", "0x13:0x01"), ("mt", "0x14:0x04")])
def test_lamp_follows_its_key(player, layout, name, key):
    was = lamp(player.screen(), layout, name)
    for want in (not was, was):
        player.key(key)
        player.wait(lambda: lamp(player.screen(), layout, name) == want, f"{name} lit={want}", 4)


def test_tempo_range_goes_round(player, layout):
    texts, seen = ("`6", "`10", "`16", "WIDE"), []
    for _ in range(4):
        s = player.screen()
        seen.append(next(t for t in texts if shows(s, layout, "range", t)))
        player.key("0x14:0x02")
        player.wait(lambda: not shows(player.screen(), layout, "range", seen[-1]), "the next range", 4)
    assert sorted(seen) == sorted(texts)


@pytest.mark.parametrize("name", NAV)
def test_other_screens_come_and_go(player, layout, name):
    there, back, mode = NAV[name]
    player.touch(*there)
    player.wait(lambda: player.u32(MODEW) == mode, name)
    paints = player.count("full paints")
    player.touch(*back)
    player.wait(lambda: player.u32(MODEW) == 1 and player.count("full paints") == paints + 1, "the player again")
    player.wait(lambda: not (player.screen() != layout.background)[layout.still()].any(), "a clean repaint", 4)
