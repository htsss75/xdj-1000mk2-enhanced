"""a track that does not load, and an emergency loop: the firmware's message, and in plain words what it means"""
import time

import brokenstick
import numpy as np
import pytest
from conftest import MODEW, POSMS, STICK
from layout import Layout

GONE = "E-8302: CANNOT PLAY TRACK", "The file is no longer on the stick, or cannot be read"
BROKEN = "E-8305: UNSUPPORTED FILE FORMAT", "The file is damaged, above 48 kHz, or of an unknown kind"
LOOP = "EMERGENCY LOOP", "The stick is gone: this loop plays until you load a track"


def stands(player, drawn, name, seconds=6):
    rows, cols, picture = drawn
    player.wait(lambda: np.array_equal(player.screen()[rows, cols], picture), name, seconds)


@pytest.mark.parametrize("body, says", [(None, GONE), (b"this is no music " * 9000, BROKEN)], ids=["gone", "damaged"])
def test_why_a_track_does_not_load(start, layout, built, tmp_path, body, says):
    img = str(tmp_path / "broken.img")
    brokenstick.make(img, body)
    player = start()
    player.change_stick(img)
    player.key("0x12:0x02")
    stands(player, layout.reason(*says), "the reason", 12)
    (x0, y0, x1, y1), picture = layout.text("track", "02")
    assert np.array_equal(player.screen()[y0:y1, x0:x1], picture), "its number is there, as on the original"
    for _ in range(4):                          # the firmware's own window is there for some seconds, and takes the key
        if player.u32(MODEW) != 2:
            player.key("0x13:0x04")
            time.sleep(1.5)
    assert player.u32(MODEW) == 2, "the list"
    stands(player, Layout(f"{built}/ui.blob", 1).reason(*says), "the reason, beside the smaller clock")
    player.change_stick(STICK)
    rows, cols, picture = layout.reason(*says)
    s = player.screen()[rows, cols]
    assert (s != picture).any(1).sum() > 20 and not (s == 0xE9C6).any(), "the overview, without a word"


def test_an_emergency_loop(start, layout):
    player = start()
    player.next_track()
    time.sleep(3)
    player.d.unplug()
    stands(player, layout.reason(*LOOP), "the reason", 12)
    was = player.u32(POSMS)
    player.wait(lambda: player.u32(POSMS) != was, "the loop", 3)
    time.sleep(3)
    stands(player, layout.reason(*LOOP), "still the same, over the playhead", 2)
    assert player.alive()
