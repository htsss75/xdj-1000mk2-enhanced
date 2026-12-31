"""The waveform, in 3 bands, RGB and BLUE: drawn from the track's own file, and only as much as needed. And the overview."""
import os
import shutil
import socket
import struct
import time

import numpy as np
import pytest

from conftest import LENMS, POSMS, STICK, analyses
from layout import BANDS, BLUE, BOTTOM, MESSAGE, OVER, OVER_WIDTH, PERFORM, PLAYHEAD, RGB, SOON, SPLIT, STEM, own
from test_screen import clock, shows
from test_why import LOOP

TRACK, MARKS, WAVEPOS, WAVEZOOM, MODEW = 0x0DA7B920, 0x0DA7B920 + 0x2EE10, 0x0E3413D4, 0x0E341444, 0x13BCB740
PLAY, LOOP_IN, LOOP_OUT, EXIT = "0x10:0x01", "0x10:0x10", "0x10:0x08", "0x10:0x04"
MEMORY, DELETE = (748, 190), (675, 190)                     # on the original screen
HOT_A, HOT_B, CALL_BACK, CALL_FORTH, CUE = (117, 228), (195, 228), (32, 87), (71, 87), "0x10:0x02"
WHITE, RED, GREEN = 0xFFFF, 0xF800, 0x07E0
STATE = 0x0D5B0E34                                      # 3 it plays, 4 in a loop, 5 stopped, 7 at the cue point
AT_CUE = 7
CLOSE, PACKED, SMALL = (27, 26), 0x0D737C88, 0x0DA7AB10     # the page's cross; the settings; the firmware's overview
POINTS, HUE = 0x0DAACA48, 0x13BC9068                    # its list of memory points; the colours they are given


def analysis(stick, title):
    """the files of the track with this title: it is in the path the analysis names"""
    return next(f for f in stick.values() if title.encode("utf-16-be") in f["DAT"])


def entries(data, tag, size):
    i = struct.unpack_from(">I", data, 4)[0]
    while data[i:i + 4] != tag:
        i += struct.unpack_from(">I", data, i + 8)[0]
    head, end = struct.unpack_from(">2I", data, i + 4)
    return np.frombuffer(data, np.uint8, (end - head) // size * size, i + head).reshape(-1, size)


def hues(f):
    """PWV5's entries: their colour tells a faint sound from silence. None: no entries"""
    return entries(f["EXT"], b"PWV5", 2) if b"PWV5" in f["EXT"] else np.zeros((0, 2), np.uint8)


def points(player):
    """{where: the number of its colour}, of the track's memory points"""
    hue, them = struct.unpack("<36I", player.bytes(HUE, 144)), struct.iter_unpack("<4I", player.bytes(POINTS, 160))
    return {at: hue[colour] for colour, is_one, at, _ in them if is_one & 0x40}


def wave_state(player, stick, kind=BANDS):
    """of a player that is stopped"""
    f = analysis(stick, player.title())
    data = entries(f["2EX"], b"PWV7", 3) if kind == BANDS else entries(f["EXT"], b"PWV3", 1) if kind == BLUE else entries(f["EXT"], b"PWV5", 2)
    small = (entries(f["2EX"], b"PWV6", 3) if kind == BANDS else entries(f["EXT"], b"PWV4", 6) if kind == SPLIT else
             np.frombuffer(player.bytes(SMALL, 3600), "<u2").reshape(-1, 3))
    gain = entries(f["2EX"], b"PWVC", 2).astype(int) @ [256, 1]        # percent
    length, _, _, beats = struct.unpack("<4I", player.bytes(TRACK, 16))
    marks, pos = np.frombuffer(player.bytes(player.u32(MARKS), 12 * length), "<u4").reshape(-1, 3), player.u32(WAVEPOS)
    waiting = (np.abs(np.nonzero(marks[:, 0] & 4)[0] - pos) < 2).any()         # at the cue point: no needle search there
    return dict(kind=kind, data=data, hue=hues(f), small=small, gain=gain, length=length, pos=pos, zoom=player.u32(WAVEZOOM),
                head=WHITE if waiting else RED, marks=marks, points=points(player), bar=SOON if player.u32(LENMS) - player.u32(POSMS) <= 30000 else WHITE,
                beats=list(struct.iter_unpack("<2I", player.bytes(TRACK + 16, 8 * beats))))


def box(player, layout):
    x0, y0, x1, y1 = layout.wave
    return player.screen()[y0:y1, x0:x1]


def assert_drawn(player, layout, stick, kind=BANDS, timeout=5, needle=None):
    """the waveform, the overview and the line's ends are what they have to be, soon"""
    def wrong():
        shown, state = player.screen(), wave_state(player, stick, kind) | {"needle": needle}
        out = {}
        for name, (x0, y0, x1, y1), want in (("waveform", layout.wave, layout.waveform(state)), ("overview", BOTTOM, layout.overview(state))):
            bad = shown[y0:y1, x0:x1] != want
            if bad.any():
                x = np.nonzero(bad.any(0))[0]
                out[name] = f"{bad.sum()} pixels differ, columns {x[:20]}, rows {np.nonzero(bad.any(1))[0][:20]}; " \
                            f"there {shown[y0 + 30, x0 + x[:6]]}, not {want[30, x[:6]]}; at {state['pos']} of {state['length']}, needle {player.u32(0x0E341430)}"
        if (shown[STEM] != state["head"]).any():
            out["line"] = "its ends have another colour"
        return out
    t = time.time()
    while bad := wrong():
        if time.time() - t > timeout:
            pytest.fail(str(bad))
        time.sleep(.2)


def choose(player, layout, value, setting="wave"):
    """on the page of settings. Waveform: 3BAND 0, RGB 1, BLUE 2"""
    def up():
        return player.u32(player.u32(0x0A000028))
    for do, done in ((player.shortcut, up), (lambda: player.choose(layout, setting, value, 150), lambda: own(player.bytes(PACKED + 7, 1)[0], setting) == value), (lambda: player.touch(*CLOSE, 150), lambda: not up())):
        do()
        player.wait(done, f"the page, for {setting} {value}", 4)
        time.sleep(.3)


def foreign(layout, screen):
    """how many pixels of the two waveforms have a colour that ours never have. A cue's edges can: some hundred"""
    v = struct.unpack_from("<14H", layout.b, layout.look)           # bands and their mixtures, beat, bar, loop, overview
    half = [(c >> 11) // 2 << 11 | (c >> 5 & 63) // 2 << 5 | (c & 31) // 2 for c in v[11:]]
    x0, y0, x1, y1 = layout.wave
    mine = [*v, *half, 0, WHITE, RED]
    return [int((~np.isin(box, mine)).sum()) for box in (screen[y0 + 20:y1 - 20, x0:x1], screen[BOTTOM[1] + 20:BOTTOM[1] + 60, BOTTOM[0]:BOTTOM[2]])]


def assert_no_flash(player, layout, seconds):
    """to the next track, and never the firmware's own waveforms, which are blue"""
    old, n, t = player.title(), 0, time.time()
    player.d.key("0x12:0x02:150")
    while time.time() - t < seconds:
        there = foreign(layout, player.screen())
        n += 1
        assert max(there) < 1000, f"{there} pixels of another colour, {time.time() - t:.2f} s after the key"
    assert player.title() != old and n > 10 * seconds


def flags(player, i=None):
    """of one entry of the table, or of all together"""
    f = np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3]
    return int(np.bitwise_or.reduce(f) if i is None else f[i])


def moves(player, patience=0):
    a, t = player.u32(WAVEPOS), time.time()
    while time.time() - t < max(patience, player.patience):
        time.sleep(.2)
        if player.u32(WAVEPOS) != a:
            return True
    return False


def pause(player):
    """stopped, and not only slow: with other emulators beside it, it may stand still for a moment while it plays"""
    for _ in range(4):                                      # a key may be missed
        if player.u32(STATE) not in (3, 4) and not moves(player):
            return time.sleep(.3)
        player.key(PLAY)
        time.sleep(.5)
    assert not moves(player), "it does not stop"


def play(player):
    """after CUE the player sometimes looks for the exact place for three seconds, the original too: it takes no PLAY then, and its
    place changes in the end though it does not play"""
    plays = lambda patience=0: moves(player, patience) and player.u32(STATE) != AT_CUE
    for _ in range(4):
        if plays():
            return
        player.key(PLAY)
        if plays(2):                                        # pressed again too soon, it would stop what is about to start
            return
    assert moves(player), "it does not play"


def jump(player, part):
    """a finger on the overview of a stopped track. The emulated deck, when it is slow, loses a touch, or a jump a moment later"""
    there = lambda: abs(player.u32(WAVEPOS) / player.u32(TRACK) - part) < .015
    for _ in range(4):
        player.touch(round(OVER + OVER_WIDTH * part), 440, 400)
        t = time.time()
        while time.time() - t < 3 and not there():
            time.sleep(.1)
        time.sleep(.8)
        if there():
            return
        pause(player)
    pytest.fail(f"no jump to {part:.0%} of the track")


def remember(player):
    """a memory point where the cue point is; the original's button may miss a touch, and a second one does nothing"""
    def there():
        f = np.frombuffer(player.bytes(player.u32(MARKS), 12 * player.u32(TRACK)), "<u4")[::3]
        return ((f & 3 > 0) & (f & 4 > 0)).any()
    for _ in range(4):
        t = time.time()
        while time.time() - t < 2:
            if there():
                return
            time.sleep(.2)
        player.original(*MEMORY)
    player.wait(there, "a memory point at the cue point")


def perform(player, pad):
    """set a hot cue on the page of pads, and close it"""
    old = flags(player)
    for spot, done in ((PERFORM, lambda: player.u32(player.u32(0x0A000028)) >= 3), (pad, lambda: flags(player) != old),
                       (PERFORM, lambda: not player.u32(player.u32(0x0A000028)))):
        time.sleep(.6)
        player.touch(*spot)
        player.wait(done, "that button's effect", 5)
    time.sleep(.8)


def zoom(player, turn):
    socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(f"0x0E:{1 if turn > 0 else 255}:50:rot".encode(),
                                                            ("127.0.0.1", player.d.KEYPORT))
    time.sleep(.4)


@pytest.fixture(scope="module")
def track(player):
    """a track loaded with our code in place, so with its 3-band file, stopped a few seconds in"""
    player.next_track()
    play(player)
    time.sleep(2.5)
    pause(player)
    return player


def test_three_bands_from_the_file(track, layout, stick):
    assert_drawn(track, layout, stick)
    assert len(np.unique(box(track, layout))) > 5


def test_every_zoom_level(track, layout, stick):
    seen = set()
    for turn in (1, 1, -1, -1, -1, -1, 1, 1):
        zoom(track, turn)
        seen.add(track.u32(WAVEZOOM))
        assert_drawn(track, layout, stick)
    assert seen == {0, 1, 2, 3, 4} and track.u32(WAVEZOOM) == 2


def test_scrolling_draws_new_columns_only(track, layout, stick):
    play(track)
    time.sleep(.5)
    f, c, w = track.count("frames"), track.count("columns"), track.count("whole waveforms")
    time.sleep(3)
    f, c, w = track.count("frames") - f, track.count("columns") - c, track.count("whole waveforms") - w
    pause(track)
    assert w == 0 and f > 20
    # 150 entries a second at 1.2 a column; whatever the emulator's speed, a picture is far from 800
    assert 0 < c / f < 16, f"{c} columns in {f} pictures"
    assert_drawn(track, layout, stick)


def loop_here(track):
    play(track)
    for _ in range(12):                                     # for some seconds after a jump the firmware refuses, the original too
        if not flags(track) & 8:
            track.key(LOOP_IN)
            time.sleep(.8)
            track.key(LOOP_OUT)
            time.sleep(.4)
    track.wait(lambda: flags(track) & 8, "the loop")
    pause(track)


def test_loop_and_cues_show_at_once(track, layout, stick):
    loop_here(track)
    assert_drawn(track, layout, stick)
    track.original(*MEMORY)
    track.wait(lambda: flags(track) & 1, "the memory point")
    assert_drawn(track, layout, stick)
    track.key(EXIT)
    track.wait(lambda: flags(track) & 16, "the stored loop")
    assert_drawn(track, layout, stick)
    perform(track, HOT_A)
    assert flags(track) & 0x20
    pause(track)
    assert_drawn(track, layout, stick)


def test_the_table_is_not_looked_at_while_it_is_made(track, layout, stick):
    """for every change the firmware wipes its table of cues and loops, and fills it again. On the player that takes some pictures: a loop is not to vanish meanwhile"""
    pause(track)
    if not flags(track) & (8 | 16):
        loop_here(track)
    assert_drawn(track, layout, stick)
    busy, table, first = track.ours("remark"), track.u32(MARKS), max(track.u32(WAVEPOS) - 1500, 0)
    rows = track.bytes(table + 12 * first, 12 * 4500)
    was = [track.screen()[y0:y1, x0:x1] for x0, y0, x1, y1 in (layout.wave, BOTTOM)]
    now = lambda: struct.pack("<I", track.u32(track.ours("ticks")))

    def made():
        track.d.write(busy, bytes(4) + now() + struct.pack("<I", track.u32(busy + 8) + 1))
    try:
        track.d.write(busy, struct.pack("<I", 1) + now())
        track.d.write(table + 12 * first, bytes(len(rows)))
        n = track.count("frames")
        while track.count("frames") < n + 30:
            s = track.screen()
            for part, (x0, y0, x1, y1) in zip(was, (layout.wave, BOTTOM)):
                assert np.array_equal(s[y0:y1, x0:x1], part)
        made()
        assert_drawn(track, layout, stick, timeout=2)               # the whole of it, at once
    finally:
        track.d.write(table + 12 * first, rows)
        made()
    assert_drawn(track, layout, stick, timeout=2)
    assert flags(track) & (8 | 16)


def test_memory_point_on_a_hot_cue_shows_under_it(track, layout, stick):
    def both(a=3, b=0x40):
        f = np.frombuffer(track.bytes(track.u32(MARKS), 12 * track.u32(TRACK)), "<u4")[::3]
        return [int(i) for i in np.nonzero((f & a > 0) & (f & b > 0))[0]]
    play(track)
    time.sleep(1)
    pause(track)
    track.key(CUE)
    time.sleep(.5)
    remember(track)
    perform(track, HOT_B)
    at = track.wait(both, "a memory point and hot cue B at one place")[0]
    track.key(CUE)
    assert_drawn(track, layout, stick)
    play(track)
    time.sleep(1.5)
    pause(track)
    assert flags(track, at) & 3 == 1                        # not standing on it: in its own colour
    assert_drawn(track, layout, stick)
    x = at * OVER_WIDTH // track.u32(TRACK) + OVER
    shown = track.screen()[394:410, x - 6:x + 7]
    assert (shown == 0x07E0).any() and (shown[13:] == RED).any()        # the letter, the tip under it
    track.touch(*CALL_BACK)                                 # only the point the player stands on can be deleted
    time.sleep(1)
    for _ in range(3):
        if flags(track, at) & 3:
            track.original(*DELETE)
            time.sleep(.8)
    assert not flags(track, at) & 3 and flags(track, at) & 0x40
    assert_drawn(track, layout, stick)


def test_playhead_is_red_when_needle_search_works(track, layout):
    def colours():
        s = track.screen()
        x = track.u32(WAVEPOS) * OVER_WIDTH // track.u32(TRACK) + OVER
        return {int(s[200, PLAYHEAD - 1]), int(s[200, PLAYHEAD]), int(s[111, PLAYHEAD - 1]), int(s[304, PLAYHEAD]), int(s[454, x])}
    play(track)
    track.wait(lambda: colours() == {WHITE}, "a white playhead")
    pause(track)
    track.wait(lambda: colours() == {RED}, "a red playhead")
    track.key(CUE)                                          # standing at the cue point: the firmware refuses it there
    track.wait(lambda: colours() == {WHITE}, "a white playhead")


def test_overview_follows_a_jump(track, layout, stick):
    play(track)
    time.sleep(.5)
    pause(track)
    for part in (.8, .3):
        jump(track, part)
        assert_drawn(track, layout, stick)


def test_the_last_30_seconds(track, layout, stick):
    """the bar under the overview flashes while the track plays, like the original's; the time is red"""
    def left():
        return track.u32(LENMS) - track.u32(POSMS)

    def bar():                                              # its last columns
        return int(track.screen()[457, 780])
    play(track)
    time.sleep(.5)
    pause(track)
    track.touch(round(OVER + OVER_WIDTH * .815), 440, 400)
    track.wait(lambda: 30500 < left() < 36000, "just before it", 4)
    assert_drawn(track, layout, stick)
    play(track)
    seen = []
    while left() > 27000:
        a = left()
        seen.append((a, bar(), left()))
    assert {c for _, c, b in seen if b > 30300} == {WHITE}
    late = [c for a, c, _ in seen if a < 29700]
    grey = struct.unpack_from("<H", layout.b, layout.look + 16)[0]
    assert set(late) == {SOON, grey} and .25 < late.count(SOON) / len(late) < .75
    assert 6 <= sum(a != b for a, b in zip(late, late[1:])) <= 14, "2.7 s at two flashes a second"
    pause(track)
    assert_drawn(track, layout, stick)                      # red, and it stays so
    now = clock(left())
    assert any(shows(track.screen(), layout, "remain", t, colour=SOON) for t in (now, clock(left() + 999))), now
    track.touch(round(OVER + OVER_WIDTH * .3), 440, 400)
    track.wait(lambda: left() > 60000, "a place further back", 4)
    assert_drawn(track, layout, stick)
    assert shows(track.screen(), layout, "remain", clock(left()))


@pytest.mark.parametrize("turns", [0, -2, 2], ids=["usual zoom", "widest", "closest"])
def test_played_to_the_very_end(track, layout, stick, turns):
    """past the last beat there is none to look for"""
    for _ in range(abs(turns)):
        zoom(track, turns)
    try:
        play(track)
        time.sleep(.5)
        pause(track)
        track.touch(round(OVER + OVER_WIDTH * .95), 440, 400)
        track.wait(lambda: track.u32(LENMS) - track.u32(POSMS) < 12000, "the end of the track", 4)
        play(track)
        beats = np.frombuffer(track.bytes(TRACK + 16, 8 * track.u32(TRACK + 12)), "<u4")[::2]
        assert beats[-1] * 3 // 20 < track.u32(TRACK) - 20      # there is track left after it
        t, seen = time.time(), 0

        def left():
            return track.u32(LENMS) - track.u32(POSMS)
        while time.time() - t < 25 and left() > 1500:
            n = track.count("frames")
            time.sleep(.4)
            assert track.count("frames") > n, f"the screen stands still, {left()} ms before the end"
            seen += 1
        pause(track)
        assert seen > 5
        assert_drawn(track, layout, stick)
        play(track)                                         # and over the end: to the next track, if the player is set so
        time.sleep(4)
        assert track.alive()
        track.wait(lambda: track.u32(TRACK) and track.u32(LENMS), "a track", 8)
        pause(track)
    finally:
        for _ in range(abs(turns)):
            zoom(track, -turns)


def test_a_finger_on_the_overview_while_playing(track, layout, stick):
    """no jump then: a green line where it would go, to the bar, and the playhead keeps its colour"""
    def line():
        s = track.screen()
        assert int(s[200, PLAYHEAD]) in (WHITE, RED)
        return [int(x) for x in np.nonzero((s[414:458] == GREEN).all(0))[0]]
    if track.u32(POSMS) > track.u32(LENMS) // 2:            # the test before this one may have left it at the end
        track.next_track()
    play(track)
    time.sleep(.5)
    at = None
    for x in (450, 700):                                    # ahead of the playhead: behind it the firmware shows none
        track.touch(x, 440, 300)
        track.wait(lambda: line() and line() != at, "the green line", 4)
        at = line()
        assert len(at) == 2 and abs(at[0] - x) < 8, at
        assert track.screen()[200, PLAYHEAD] == WHITE
    pause(track)
    assert_drawn(track, layout, stick, needle=at[0] - OVER)
    track.touch(400, 440, 300)                              # stopped: it jumps, and the line has done its work
    track.wait(lambda: not line(), "no green line", 4)
    assert_drawn(track, layout, stick)


def test_no_other_waveform_flashes_up_first(track, layout):
    assert_no_flash(track, layout, 2.5)


def test_the_first_track_shows_no_other_overview(start, layout, stick):
    """after the player was switched on, too: there is no track before it"""
    def nothing(player):
        player.key(PLAY)
        time.sleep(.5)
        player.d.unplug()
        player.wait(lambda: not player.u32(LENMS), "no track", 10)
        time.sleep(1)
    player = start(before=nothing)
    wait, n = player.wait, 0
    player.wait = lambda there, what, timeout=8: what == "it to play" or wait(there, what, timeout)          # from the press on we look
    try:
        player.change_stick(STICK)
    except AssertionError:
        pass                                                        # its name is not there yet
    player.wait, t = wait, time.time()
    while time.time() - t < 3:
        there, n = foreign(layout, player.screen()), n + 1
        assert max(there) < 1000, f"{there} pixels of another colour, {time.time() - t:.2f} s after the key"
    assert n > 30 and player.title() == "Glass Harbour"
    pause(player)
    assert_drawn(player, layout, stick)


@pytest.fixture(params=[(1, RGB), (2, BLUE)], ids=["rgb", "blue"])
def coloured(track, layout, request):
    """the track stopped a few seconds in, its waveform in one of the other looks: (player, what it is drawn from)"""
    play(track)
    choose(track, layout, request.param[0])
    time.sleep(1.5)
    pause(track)
    yield track, request.param[1]
    choose(track, layout, 0)


def test_other_looks_at_every_zoom_level(coloured, layout, stick):
    player, kind = coloured
    for turn in (1, 1, -1, -1, -1, -1, 1, 1):
        zoom(player, turn)
        assert_drawn(player, layout, stick, kind)
    x = round(OVER + OVER_WIDTH * .6)
    player.touch(x, 440, 400)
    player.wait(lambda: abs(player.u32(WAVEPOS) / player.u32(TRACK) - .6) < .015, "60% of the track", 4)
    assert_drawn(player, layout, stick, kind)
    assert len(np.unique(box(player, layout))) > 5


def test_magenta_in_the_overview(coloured, layout, stick):
    """a colour that the display leaves out: the firmware makes it of a sound that has lows and highs and nothing between"""
    player, kind = coloured
    old = player.bytes(SMALL, 3600)
    new = np.frombuffer(old, "<u2").reshape(-1, 3).copy()
    new[300:, 1:] = 0xF81F, 40 << 10 | 30 << 4 | 1
    for data in (new.tobytes(), old):
        for i in range(0, 3600, 240):
            player.d.write(SMALL + i, data[i:i + 240])
        assert_drawn(player, layout, stick, kind)           # painted again, for the table is another


def test_another_look_at_once(track, layout, stick):
    """stopped, where nothing scrolls into view: all of it is drawn again, and the overview's marks never go"""
    play(track)
    time.sleep(1)
    pause(track)
    track.key(CUE)
    time.sleep(.5)
    remember(track)
    assert_drawn(track, layout, stick)

    def marks(s):
        return s[BOTTOM[1] + 1:BOTTOM[1] + 13, OVER:OVER + OVER_WIDTH]      # above the track itself
    old = marks(track.screen())
    assert old.any()
    track.shortcut()
    time.sleep(.8)
    for value in (1, 2, 0):
        track.choose(layout, "wave", value, 150)
        t = time.time()
        while time.time() - t < 1:
            assert (marks(track.screen()) == old).all(), f"the marks go, for colours {value}"
    track.touch(*CLOSE)
    time.sleep(.6)
    for value, kind in ((1, RGB), (2, BLUE), (1, RGB), (0, BANDS), (2, BLUE), (0, BANDS)):
        choose(track, layout, value)
        assert_drawn(track, layout, stick, kind, 2)


def test_other_looks_scroll_and_show_cues(coloured, layout, stick):
    player, kind = coloured
    play(player)
    time.sleep(.5)
    f, c, w = player.count("frames"), player.count("columns"), player.count("whole waveforms")
    time.sleep(2)
    f, c, w = player.count("frames") - f, player.count("columns") - c, player.count("whole waveforms") - w
    pause(player)
    assert w == 0 and f > 13 and 0 < c / f < 16, f"{c} columns in {f} pictures"
    assert_drawn(player, layout, stick, kind)
    player.key(CUE)
    time.sleep(.5)
    remember(player)
    assert_drawn(player, layout, stick, kind)


def test_a_new_track_in_another_look(coloured, layout, stick):
    """the overview goes from the old one to nothing to the new one, and is never half of it. In its
    middle the firmware may say NOW LOADING... meanwhile, so this looks beside that"""
    player, kind = coloured

    def bars(s):
        rows = s[BOTTOM[1] + 20:BOTTOM[1] + 60]
        return np.hstack([rows[:, 100:MESSAGE[0]], rows[:, MESSAGE[1]:OVER + OVER_WIDTH]])
    old, title, seen, t = bars(player.screen()), player.title(), [], time.time()

    def there():                                            # the new one, for some pictures
        return player.title() != title and len(seen) > 40 and all(s.any() and (s != old).any() for _, s in seen[-40:])
    player.d.key("0x12:0x02:150")
    while time.time() - t < 10 and not there():
        seen.append((player.title(), bars(player.screen())))
    assert there(), "no new overview"
    for name, s in seen:
        assert not s.any() or min((s != old).any(0).mean(), (s != seen[-1][1]).any(0).mean()) < .08, \
            f"neither the overview of {title} nor that of {player.title()}, while the title was {name}"
    pause(player)
    assert_drawn(player, layout, stick, kind)


def test_a_file_rekordbox_never_saw_keeps_the_original_overview(start, layout, tmp_path):
    from pyfatfs.PyFatFS import PyFatFS
    image = str(tmp_path / "bare.img")
    shutil.copyfile(STICK, image)
    fs = PyFatFS(image, offset=63 * 512)
    fs.removetree("/PIONEER")
    fs.close()
    player = start()
    player.d.unplug()
    time.sleep(2)
    player.d.plug(image)
    time.sleep(3)
    for key in ["0x13:0x04"] + 5 * ["0x11:0x01"]:           # FOLDER, and its first line four times: down to the track
        player.key(key)
        time.sleep(2)
    player.touch(110, 26)                                   # BROWSE: back
    player.wait(lambda: player.u32(MODEW) == 1 and player.title() == "Midnight Drive", "the track", 6)
    player.wait(lambda: (player.screen()[BOTTOM[1]:BOTTOM[3], 80:780] == WHITE).sum() > 2000, "the original's overview: a bar", 8)
    assert player.u32(TRACK) == 0 and player.alive()


def test_a_thin_line_for_a_faint_sound_and_none_in_silence(start, layout, tmp_path):
    """each second for 20 s: a sound too low for the file's heights, of which only PWV5's colour tells, then none at all"""
    from pyfatfs.PyFatFS import PyFatFS
    image = str(tmp_path / "quiet.img")
    shutil.copyfile(STICK, image)
    fs = PyFatFS(image, offset=63 * 512)
    folder = next(k for k, f in analyses(STICK).items() if "Glass Harbour".encode("utf-16-be") in f["DAT"])
    for extension, tag, size, faint, silent in (("2EX", b"PWV7", 3, bytes(3), bytes(3)), ("EXT", b"PWV5", 2, b"\x17\x80", b"\xff\x80"), ("EXT", b"PWV3", 1, b"\xe0", b"\xe0")):
        path = f"{folder}/ANLZ0000.{extension}"
        b = bytearray(fs.readbytes(path))
        at = b.index(entries(bytes(b), tag, size)[:3000].tobytes())
        b[at:at + 3000 * size] = b"".join(silent if n // 150 % 2 or n % 150 in (70, 71, 72) else faint for n in range(3000))
        fs.remove(path)
        fs.writebytes(path, bytes(b))
    fs.close()
    player, files = start(), analyses(image)
    player.change_stick(image)
    pause(player)
    x0, y0, x1, y1 = layout.wave
    for value, kind in ((0, BANDS), (1, RGB), (2, BLUE), (0, BANDS)):
        choose(player, layout, value)
        assert_drawn(player, layout, files, kind)
        middle, step = player.screen()[y0 + (y1 - y0) // 2, x0 + PLAYHEAD + 4:x1] != 0, struct.unpack_from("<5H", layout.b, layout.look + 28)[player.u32(WAVEZOOM)] / 256
        want = [(player.u32(WAVEPOS) + (x + 4) * step) // 150 % 2 == 0 for x in range(len(middle))]
        assert np.mean(middle == want) > .97, "a line, a gap, a line"          # but for the ends of each, which reach a little further


def with_points(image, title, them):
    """as rekordbox writes memory points into a track's analysis: (ms, colour) each"""
    from pyfatfs.PyFatFS import PyFatFS
    n, none = len(them), 0xFFFFFFFF
    old = b"".join(b"PCPT" + struct.pack(">5I2H2BH2I16x", 28, 56, 0, 0, 0x10000, i - 1 & 0xFFFF, i + 1 if i < n - 1 else 0xFFFF, 1, 0, 1000, ms, none)
                   for i, (ms, _) in enumerate(them))
    new = b"".join(b"PCP2" + struct.pack(">3I2BH2I2B58x", 16, 88, 0, 1, 0, 1000, ms, none, colour, 1) for ms, colour in them)
    lists = {b"PCOB": b"PCOB" + struct.pack(">3I2HI", 24, 24 + len(old), 0, 0, n, n - 1) + old, b"PCO2": b"PCO2" + struct.pack(">3I2H", 20, 20 + len(new), 0, n, 0) + new}
    fs = PyFatFS(image, offset=63 * 512)
    folder = next(k for k, f in analyses(image).items() if title.encode("utf-16-be") in f["DAT"])
    for name in ("DAT", "EXT"):
        path = f"{folder}/ANLZ0000.{name}"
        b = fs.readbytes(path)
        at, parts = struct.unpack_from(">I", b, 4)[0], []
        while at < len(b):
            size = struct.unpack_from(">I", b, at + 8)[0]
            parts.append(lists[b[at:at + 4]] if b[at:at + 4] in lists and not any(b[at + 12:at + 16]) else b[at:at + size])      # 0: memory points, 1: hot cues
            at += size
        body = b"".join(parts)
        fs.remove(path)
        fs.writebytes(path, b[:8] + struct.pack(">I", 28 + len(body)) + b[12:28] + body)
    fs.close()


def test_a_memory_point_keeps_its_colour(start, layout, tmp_path):
    """without one it is red, also while the player stands on it: there the firmware forgets the colour, and under a hot cue"""
    image = str(tmp_path / "points.img")
    shutil.copyfile(STICK, image)
    with_points(image, "Glass Harbour", [(5000, 0), (8000, 5), (11000, 8)])
    player, files = start(), analyses(image)
    player.change_stick(image)
    pause(player)
    jump(player, .3)
    colours = struct.unpack_from("<9H", layout.b, layout.look + 68)         # what rekordbox calls them: none, pink, red, orange, yellow, green, aqua, blue, purple

    def shown(at):
        """a pixel in the middle of its triangle on the overview"""
        return int(player.screen()[BOTTOM[1] + 4, OVER + at * OVER_WIDTH // player.u32(TRACK)])
    want = {750: colours[0], 1200: colours[5], 1650: colours[8]}
    assert points(player) == {750: 0, 1200: 5, 1650: 8} and len(set(want.values())) == 3 and colours[0] == RED
    assert_drawn(player, layout, files)
    assert {at: shown(at) for at in want} == want
    for ms in (11000, 8000, 5000):
        player.touch(*CALL_BACK)
        player.wait(lambda: player.u32(POSMS) == ms, f"the point at {ms} ms", 4)
        time.sleep(.6)
        assert_drawn(player, layout, files)
        assert all(shown(at) == colour for at, colour in want.items() if at * 20 // 3 != ms)          # the playhead covers the one it stands on
    player.touch(*CALL_BACK)
    player.d.touch(*CALL_FORTH)
    player.wait(lambda: player.u32(POSMS) == 8000, "the green one again", 6)
    player.touch(*PERFORM)
    for _ in range(8):                          # and a hot cue over it. For some seconds after CALL that does nothing, on the original too
        time.sleep(1.2)
        if flags(player) & 0x20:
            break
        player.touch(*HOT_A)
    assert flags(player, 1200) & 0x20 and flags(player, 1200) & 3
    player.touch(*PERFORM)
    time.sleep(.6)
    pause(player)
    jump(player, .3)
    assert_drawn(player, layout, files)
    x = OVER + 1200 * OVER_WIDTH // player.u32(TRACK)
    assert (player.screen()[BOTTOM[1] + 14:BOTTOM[1] + 18, x - 6:x + 7] == want[1200]).any(), "its tip, under the letter"


@pytest.mark.skipif(bool(os.environ.get("DECK_IMAGE")), reason="there our code is there before any track")
def test_track_without_the_file_uses_its_colours(start, layout, stick):
    player = start()                            # its track was loaded before our code was there
    pause(player)
    assert_drawn(player, layout, stick, SPLIT)
    for value, kind in ((1, RGB), (2, BLUE), (0, SPLIT)):
        choose(player, layout, value)
        assert_drawn(player, layout, stick, kind)


def test_a_pulled_stick_leaves_no_remains(start, layout, stick):
    """the track's data goes with it, and a message comes; with a stick again, all is back"""
    player = start()
    player.next_track()
    player.d.unplug()

    def bottom():
        return player.screen()[BOTTOM[1]:BOTTOM[3], BOTTOM[0]:BOTTOM[2]]
    rows, cols, picture = layout.reason(*LOOP)
    player.wait(lambda: np.array_equal(player.screen()[rows, cols], picture), "the message", 6)
    time.sleep(1)
    bands = struct.unpack_from("<3H", layout.b, layout.look + 22)
    assert not np.isin(bottom(), bands[:2]).any()
    assert player.alive()
    player.change_stick(STICK)
    pause(player)
    assert_drawn(player, layout, stick)
