"""The 3-band waveform: drawn from the track's own file, and only as much as needed."""
import socket
import struct
import time

import numpy as np
import pytest

TRACK, MARKS, WAVEPOS, WAVEZOOM = 0x0DA7B920, 0x0DA7B920 + 0x2EE10, 0x0E3413D4, 0x0E341444
PLAY, LOOP_IN, LOOP_OUT, EXIT = "0x10:0x01", "0x10:0x10", "0x10:0x08", "0x10:0x04"
MEMORY, PERFORM, HOT_A = (149, 368), (712, 37), (174, 184)       # PERFORM: the same place on both screens


def analysis(stick, title):
    """the files of the track with this title: it is in the path the analysis names"""
    return next(f for f in stick.values() if title.encode("utf-16-be") in f["DAT"])


def entries(data, tag, size):
    i = struct.unpack_from(">I", data, 4)[0]
    while data[i:i + 4] != tag:
        i += struct.unpack_from(">I", data, i + 8)[0]
    head, end = struct.unpack_from(">2I", data, i + 4)
    return np.frombuffer(data, np.uint8, (end - head) // size * size, i + head).reshape(-1, size)


def wave_state(player, stick, kind=7):
    f = analysis(stick, player.title())
    data = entries(f["2EX"], b"PWV7", 3) if kind == 7 else entries(f["EXT"], b"PWV5", 2)
    gain = entries(f["2EX"], b"PWVC", 2).astype(int) @ [256, 1]        # percent
    length, _, _, beats = struct.unpack("<4I", player.bytes(TRACK, 16))
    return dict(kind=kind, data=data, gain=gain, length=length, pos=player.u32(WAVEPOS), zoom=player.u32(WAVEZOOM),
                beats=list(struct.iter_unpack("<2I", player.bytes(TRACK + 16, 8 * beats))),
                marks=np.frombuffer(player.bytes(player.u32(MARKS), 12 * length), "<u4").reshape(-1, 3))


def box(player, layout):
    x0, y0, x1, y1 = layout.wave
    return player.screen()[y0:y1, x0:x1]


def assert_drawn(player, layout, stick, kind=7):
    def same():
        return not (box(player, layout) != layout.waveform(wave_state(player, stick, kind))).any()
    t = time.time()
    while not same():
        if time.time() - t > 4:
            wrong = box(player, layout) != layout.waveform(wave_state(player, stick, kind))
            pytest.fail(f"{wrong.sum()} pixels differ, columns {np.nonzero(wrong.any(0))[0][:20]}, rows {np.nonzero(wrong.any(1))[0][:20]}")
        time.sleep(.2)


def pause(player):
    a = player.u32(WAVEPOS)
    time.sleep(.2)
    if player.u32(WAVEPOS) != a:
        player.key(PLAY)
        time.sleep(.3)


def play(player):
    a = player.u32(WAVEPOS)
    time.sleep(.2)
    if player.u32(WAVEPOS) == a:
        player.key(PLAY)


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


def test_loop_and_cues_show_at_once(track, layout, stick):
    def flags():
        return int(np.bitwise_or.reduce(np.frombuffer(track.bytes(track.u32(MARKS), 12 * track.u32(TRACK)), "<u4")[::3]))
    play(track)
    track.key(LOOP_IN)
    time.sleep(.8)
    track.key(LOOP_OUT)
    track.wait(lambda: flags() & 8, "the loop")
    pause(track)
    assert_drawn(track, layout, stick)
    track.touch(*MEMORY)
    track.wait(lambda: flags() & 1, "the memory point")
    assert_drawn(track, layout, stick)
    track.key(EXIT)
    track.wait(lambda: flags() & 16, "the stored loop")
    assert_drawn(track, layout, stick)
    track.touch(*PERFORM)
    time.sleep(1.2)
    track.touch(*HOT_A)
    track.wait(lambda: flags() & 0x20, "hot cue A")
    track.touch(*PERFORM)
    time.sleep(1.2)
    pause(track)
    assert_drawn(track, layout, stick)


def test_overview(track, layout, stick):
    f = analysis(stick, track.title())
    data = entries(f["2EX"], b"PWV6", 3).astype(int)       # low, mid, high
    weight = struct.unpack_from("<3H", layout.b, layout.look + 40)
    colours = struct.unpack_from("<3H", layout.b, layout.look + 22)
    x0, y0, x1, y1 = layout.over
    w, h = (x1 - x0) * 504 // 528, (y1 - y0) * 34 // 60
    left, low = x0 + (x1 - x0) * 8 // 528, y0 + (y1 - y0) * 42 // 60
    tops = np.cumsum(data * weight, 1)
    want = np.zeros((h, w), np.uint16)
    for x in range(w):
        i, e = x * len(data) // w, (x + 1) * len(data) // w
        a, b, c = max(tops[i:max(e, i + 1)][::-1], key=lambda t: t[2]) >> 8       # the last of the highest
        want[:, x] = ([colours[0]] * a + [colours[1]] * (b - a) + [colours[2]] * (c - b) + [0] * (h - c))[::-1]
    got = track.screen()[low - h:low, left:left + w]
    free = np.ones(w, bool)                     # the firmware puts its playhead and markers over it
    marks = wave_state(track, stick)
    for i in [marks["pos"], *np.nonzero(marks["marks"][:, 0])[0]]:
        at = int(i) * w // marks["length"]
        free[max(at - 14, 0):at + 15] = False
    assert free.sum() > w / 2
    assert not (got != want)[:, free].any()


def test_track_without_the_file_uses_its_colours(start, layout, stick):
    player = start()                            # its track was loaded before our code was there
    pause(player)
    assert_drawn(player, layout, stick, kind=5)
