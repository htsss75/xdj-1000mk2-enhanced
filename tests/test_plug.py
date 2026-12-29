"""a stick that goes in opens its lists by itself, but only while no track is loaded"""
import time

from conftest import LENMS, MODEW, STICK


def test_the_lists_open_by_themselves(start):
    player = start()
    player.key("0x10:0x01")                     # stopped: a track that plays would go on in an emergency loop
    time.sleep(1)
    for _ in range(2):
        player.d.unplug()
        player.wait(lambda: not player.u32(LENMS), "no track", 8)
        assert player.u32(MODEW) == 1
        time.sleep(1)
        player.d.plug(STICK)
        player.wait(lambda: player.u32(MODEW) == 2 and player.title() == "USB" and player.chosen(), "its lists", 8)
        time.sleep(1)
        assert player.u32(MODEW) == 2 and player.alive()
        player.touch(110, 26)                   # BROWSE: back. (The key does not lead out of there, on the original either)
        player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 4)


def test_not_with_a_track_loaded(start):
    player = start()                            # its track goes on in an emergency loop
    player.d.unplug()
    time.sleep(3)
    player.d.plug(STICK)
    for _ in range(12):
        time.sleep(.5)
        assert player.u32(MODEW) == 1
