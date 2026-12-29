"""PERFORM, our page of pads: the hot cues, loops and jumps of the firmware, shown and done."""
import shutil
import struct
import time

import numpy as np
import pytest
from conftest import BPM100, MODEW, POSMS, STICK
from layout import BOTTOM, BROWSE, KEY, MENU, PERFORM, SMALL_STEM, near
from test_page import CLOSE, PAGE, ours
from test_screen import lamp, shows
from test_wave import CUE, EXIT, MARKS, TRACK, flags, pause, play, wave_state

AHEAD, BEHIND = 0x0B5DF7D8, 0x0B5DF7D4                       # music read already, in 1/75 s
HOTS, DELETING, LOOPON, LOOPSIZE = 0x0D5ADF60, 0x0D5AE750, 0x0D5AE89C, 0x0E341438
POPUP = 0x0DA77D90
SWITCH, OTHER, SPOTS = (38, 300), (760, 300), (38, 223)     # LOOP / JUMP, the jumps' 1 / 2, HOT CUE / DELETE
LOOPS = {3: (8, 1 / 4, "1/4"), 5: (10, 1 / 2, "1/2"), 7: (12, 1, "1"), 8: (13, 2, "2"), 10: (14, 4, "4"), 12: (15, 8, "8"), 15: (16, 16, "16"), 16: (17, 32, "32")}
LETTERS = (0x20, 0x40, 0x80, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000)


def page(player):
    return player.u32(player.u32(PAGE))


def hots(player):
    """{pad: its colour, None for one that can be called}"""
    out = {}
    for k in range(1, 9):
        state, *_, c = struct.unpack("<5I", player.bytes(HOTS + 0x6C * k + 4, 20))
        if state:
            out[k] = (c & 255, c >> 8 & 255, c >> 16 & 255) if state == 1 else None
    return out


def shown(player, layout, pressed=None):
    """the pads, as they have to be with what the firmware has now"""
    loop = player.u32(LOOPSIZE) if player.bytes(LOOPON, 1)[0] == 1 else None
    want = layout.perform(page(player), hots(player), loop, player.u32(DELETING), pressed)
    return page(player) >= 3 and near(player.screen()[layout.pads_top:layout.rows], want)


def go(player, layout, number=3):
    """the page of pads: 3 with loops, 4 and 5 with jumps"""
    if page(player) < 3:
        player.touch(*PERFORM)
        player.wait(lambda: page(player) >= 3, "the pads", 4)
        time.sleep(.3)
    while page(player) != number:
        old = page(player)
        player.touch(*(OTHER if old > 3 and number > 3 else SWITCH))
        player.wait(lambda: page(player) != old, "another page", 4)
        time.sleep(.3)
    player.wait(lambda: shown(player, layout), f"page {number}", 4)


def tap(player, layout, what, index, done, name):
    """a pad. Right after a jump the emulated deck misses one now and then"""
    for _ in range(3):
        player.touch(*layout.pad(what, index), 300)
        t = time.time()
        while time.time() - t < 2.5:
            if done():
                return time.sleep(.3)
            time.sleep(.1)
    pytest.fail(f"no {name}")


def stop(player, seconds=1.0):
    play(player)
    time.sleep(seconds)
    pause(player)
    return player.u32(POSMS)


@pytest.fixture(scope="module")
def track(player):
    player.next_track()
    return player


@pytest.fixture(autouse=True)
def closed(player, layout):
    yield
    if player.bytes(LOOPON, 1)[0] == 1:
        player.key(EXIT)
    if page(player) in (1, 2):
        player.touch(*CLOSE)
        time.sleep(.6)
    if page(player):
        player.touch(*PERFORM)
    player.wait(lambda: not page(player) and ours(player, layout), "the playing screen", 4)


def test_big_enough_for_a_finger(layout):
    """in mm: the screen is small. The pads no smaller than the original's buttons, and no place among them where a finger does nothing"""
    mm = .19
    for number, (_, hits, _) in layout.pads.items():
        there = np.zeros((480, 800), int)
        for x0, y0, x1, y1, *_ in hits:
            there[y0:y1, x0:x1] += 1
            assert x1 == x0 or (x1 - x0) * mm >= 13.8 and (y1 - y0) * mm >= 13, (number, x0, y0)
        assert (there[layout.pads_top:layout.rows] == 1).all() and not there[:layout.pads_top].any()
    small = [(h[0], h[1]) for h in layout.hits if (h[2] - h[0]) * mm < 7 or (h[3] - h[1]) * mm < 7.7]
    assert not small, small


def test_the_rest_of_the_screen_stays(track, layout, stick):
    """the waveform is lower, but whole; all above and below it is as it was"""
    stop(track)
    go(track, layout)
    x0, y0, x1, _ = layout.wave
    still = layout.still()
    still[layout.pads_top:layout.rows] = False

    def right():
        s, state = track.screen(), wave_state(track, stick)
        return (np.array_equal(s[y0:y0 + 72, x0:x1], layout.waveform(state, 72)) and np.array_equal(s[BOTTOM[1]:BOTTOM[3], BOTTOM[0]:BOTTOM[2]], layout.overview(state))
                and (s[SMALL_STEM] == state["head"]).all())
    track.wait(right, "the lower waveform", 5)
    s = track.screen()
    assert not (s != layout.background)[still].any() and lamp(s, layout, "pads") and shows(s, layout, "title", track.title())
    track.touch(*PERFORM)
    track.wait(lambda: not page(track) and ours(track, layout), "the playing screen", 4)
    track.wait(lambda: np.array_equal(track.screen()[y0:layout.wave[3], x0:x1], layout.waveform(wave_state(track, stick))), "the whole waveform", 5)
    assert not lamp(track.screen(), layout, "pads")


def test_hot_cues(track, layout, stick):
    """a pad without one sets it, one with it goes there; DELETE takes it away, and is off again when the page closes"""
    go(track, layout)
    at = {}
    for k in range(1, 9):
        at[k] = stop(track, .6)
        tap(track, layout, "hot", k, lambda: k in hots(track), f"hot cue {k}")
        assert flags(track) & LETTERS[k - 1]
        track.wait(lambda: shown(track, layout), "the pad lit", 3)
    stop(track)
    for k in (2, 7):
        tap(track, layout, "hot", k, lambda: abs(track.u32(POSMS) - at[k]) < 500, f"jump to {k}")     # QUANTIZE moved it a little
    track.touch(*SPOTS)
    track.wait(lambda: track.u32(DELETING) == 1 and shown(track, layout), "DELETE", 3)
    for k in (2, 7):
        tap(track, layout, "hot", k, lambda: k not in hots(track), f"{k} deleted")
    assert set(hots(track)) == {1, 3, 4, 5, 6, 8} and not flags(track) & (LETTERS[1] | LETTERS[6])
    track.wait(lambda: shown(track, layout), "two pads out", 3)
    track.touch(*PERFORM)
    track.wait(lambda: not page(track) and not track.u32(DELETING), "DELETE to be off", 4)
    assert set(hots(track)) == {1, 3, 4, 5, 6, 8}


def test_loops(track, layout):
    go(track, layout)
    for key, (number, beats, text) in LOOPS.items():
        play(track)
        tap(track, layout, "loop", key, lambda: track.bytes(LOOPON, 1)[0] == 1 and track.u32(LOOPSIZE) == number, f"loop of {text}")
        track.wait(lambda: shown(track, layout) and shows(track.screen(), layout, "loop", text), f"{text} lit", 3)
        inside = np.frombuffer(track.bytes(track.u32(MARKS), 12 * track.u32(TRACK)), "<u4")[::3] & 8
        long = np.count_nonzero(inside) / 150 * track.u16(BPM100) / 100 / 60
        assert abs(long - beats) < .06, long
        track.key(EXIT)
        track.wait(lambda: track.bytes(LOOPON, 1)[0] != 1 and shown(track, layout), "it to end", 3)
    tap(track, layout, "loop", 10, lambda: track.bytes(LOOPON, 1)[0] == 1, "loop of 4")     # a hot cue in a loop keeps it, in another colour
    free = next(k for k in range(1, 9) if k not in hots(track))
    tap(track, layout, "hot", free, lambda: free in hots(track), "hot loop")
    assert hots(track)[free] != (0, 255, 0)
    track.wait(lambda: shown(track, layout), "its colour", 3)


def beat(player):
    return 6_000_000 / player.u16(BPM100)                   # ms


def test_jumps(track, layout):
    """to the beat, 1 to 32, both ways. As on the original only where the music has been read: the emulated deck takes its time for it"""
    track.touch(400, 440, 300)                              # the middle of the track
    stop(track)
    for number, sizes in ((4, (1, 2, 4, 8)), (5, (4, 8, 16, 32))):
        go(track, layout, number)
        for beats in sizes:
            for way in (1, 0):
                was, index = track.u32(POSMS), 2 * (beats.bit_length() - 1) + way
                far = (beats if way else -beats) * beat(track)
                x, y = next(((h[0] + h[2]) // 2, (h[1] + h[3]) // 2) for h in layout.pads[number][1] if h[11:] == (8, 3, index))
                track.wait(lambda: track.u32(AHEAD if way else BEHIND) / 75 * 1000 > beats * beat(track), f"{beats} beats of music", 20)
                track.touch(x, y, 300)
                track.wait(lambda: abs(track.u32(POSMS) - was - far) < 12, f"{'+' if way else '-'}{beats} beats", 4)
                time.sleep(1)                               # it reads the track there
                assert abs(track.u32(POSMS) - was - far) < 12, "it has moved once only"


def test_a_loop_jumps_as_a_whole(track, layout):
    def loop():
        f = np.frombuffer(track.bytes(track.u32(MARKS), 12 * track.u32(TRACK)), "<u4")[::3]
        i = np.nonzero(f & 8)[0]
        return (int(i[0]), int(i[-1])) if len(i) else (0, 0)
    track.touch(400, 440, 300)
    go(track, layout)
    play(track)
    tap(track, layout, "loop", 10, lambda: track.bytes(LOOPON, 1)[0] == 1, "loop")
    go(track, layout, 5)
    was = loop()
    track.wait(lambda: track.u32(AHEAD) / 75 * 1000 > 36 * beat(track), "36 beats of music", 30)
    for index in (11, 10):                                  # 32 beats on, and back
        far = 32 * beat(track) * .15 * (index - 10)
        tap(track, layout, "jump", index, lambda: abs(loop()[0] - was[0] - far) < 4 and abs(loop()[1] - was[1] - far) < 4, "the loop moved by 32 beats")
        assert track.bytes(LOOPON, 1)[0] == 1
        time.sleep(1.5)


def test_memory_points(track, layout):
    def points():
        return np.count_nonzero(np.frombuffer(track.bytes(track.u32(MARKS), 12 * track.u32(TRACK)), "<u4")[::3] & 3)
    stop(track)
    track.key(CUE)
    time.sleep(.8)
    go(track, layout)
    n, cues = points(), hots(track)
    tap(track, layout, "as drawn", 0, lambda: points() == n + 1, "memory point")
    track.touch(760, 300)                                   # its DELETE, under MEMORY
    track.wait(lambda: points() == n, "it to go", 4)
    assert hots(track) == cues and track.u32(DELETING) == 0


def test_a_pressed_pad_lights_up(track, layout):
    go(track, layout, 4)
    old = track.u32(POSMS)
    q = track.d.Qmp()

    def finger(down, x=0, y=0):
        q("input-send-event", events=[{"type": "abs", "data": {"axis": a, "value": round(v * 32767 / m)}} for a, v, m in (("x", x, 799), ("y", y, 479))] +
          [{"type": "btn", "data": {"down": down, "button": "left"}}])
    x, y = layout.pad("as drawn")
    finger(True, x, y)
    time.sleep(.7)
    q.f.close()                                             # screen() needs the only line there is
    q.s.close()
    lit = shown(track, layout, (6, 0))
    q = track.d.Qmp()
    finger(False, x, y)
    q.f.close()
    q.s.close()
    assert lit
    track.wait(lambda: shown(track, layout), "the pad as it was", 3)
    assert abs(track.u32(POSMS) - old) < 5000


def test_the_pads_come_back(track, layout):
    """after another screen, a page of ours or a window, the one with jumps too; and the key's row of buttons takes their place"""
    go(track, layout, 5)
    for spot, back, there in ((BROWSE, (127, 26), lambda: track.u32(MODEW) == 2), (track.previous, (770, 26), lambda: track.bytes(POPUP, 1)[0] & 8),
                              (track.shortcut, CLOSE, lambda: page(track) == 1)):
        spot() if callable(spot) else track.touch(*spot)
        track.wait(there, f"what {spot} opens", 4)
        time.sleep(.8)
        track.touch(*back)
        track.wait(lambda: page(track) == 5 and shown(track, layout), "the pads", 5)
        time.sleep(.5)
        assert shown(track, layout)                         # nothing of the whole waveform comes over them
    track.touch(*PERFORM)
    track.wait(lambda: not page(track), "the playing screen", 4)
    track.touch(*PERFORM)
    track.wait(lambda: page(track) == 5, "the page that was up last", 4)
    time.sleep(.4)
    track.touch(*KEY)
    track.wait(lambda: not page(track) and lamp(track.screen(), layout, "keys"), "the key's buttons", 4)
    track.touch(*KEY)
    track.wait(lambda: not lamp(track.screen(), layout, "keys"), "them gone", 4)


def test_call(player, layout, tmp_path):
    """HOT CUE AUTO LOAD off: the pads keep what they have. DELETE held shows what the track has, and a touch gets it"""
    image = str(tmp_path / "stick.img")
    shutil.copy(STICK, image)
    player.change_stick(image, keep=True)
    go(player, layout)
    for k in (1, 4):
        tap(player, layout, "hot", k, lambda: k in hots(player), f"hot cue {k}")
        time.sleep(1)
    player.shortcut()
    time.sleep(.8)
    player.touch(*layout.spot("hotload", 0))
    time.sleep(.6)
    player.touch(*CLOSE)
    player.wait(lambda: page(player) == 3, "the pads", 4)
    set_ = hots(player)
    player.next_track()
    assert hots(player) == set_ and not flags(player) & 0x20
    player.wait(lambda: shown(player, layout), "the last track's hot cues", 3)
    player.change_stick(image, keep=True)                   # out: they are gone. In again, and the track with two of them
    assert not hots(player)
    player.wait(lambda: shown(player, layout), "empty pads", 3)
    player.touch(*SPOTS, 1600)
    player.wait(lambda: hots(player) == {1: None, 4: None} and player.u32(DELETING) == 2 and shown(player, layout), "two to call", 4)
    for k in (4, 1):
        tap(player, layout, "hot", k, lambda: hots(player).get(k), f"hot cue {k} called")
    player.wait(lambda: hots(player) == set_ and not player.u32(DELETING) and shown(player, layout), "both", 4)


def test_under_the_menu(track, layout):
    """the menu hangs over G, H and the edge of the longest loop: what lights up there is not seen while it is up, and is right once it is gone"""
    from test_menu import is_open, open_it
    go(track, layout)
    play(track)
    tap(track, layout, "loop", 16, lambda: track.bytes(LOOPON, 1)[0] == 1 and track.u32(LOOPSIZE) == LOOPS[16][0], "loop of 32")
    if 8 not in hots(track):
        tap(track, layout, "hot", 8, lambda: 8 in hots(track), "hot cue H")
    track.wait(lambda: shown(track, layout), "both", 3)
    x0, y0, x1, y1 = layout.drop
    open_it(track, layout)
    for on in (0, 1, 0):
        track.key(EXIT)
        track.wait(lambda: track.bytes(LOOPON, 1)[0] == on, "in the loop" if on else "out of it", 4)
        time.sleep(.4)
        assert is_open(track, layout)
        want = layout.perform(3, hots(track), track.u32(LOOPSIZE) if on else None, track.u32(DELETING))
        s, want = track.screen()[layout.pads_top:layout.rows], want.copy()
        want[:y1 - layout.pads_top, x0:x1] = s[:y1 - layout.pads_top, x0:x1]
        assert near(s, want)
    track.touch(*MENU, 150)
    track.wait(lambda: shown(track, layout), "all pads again", 3)
