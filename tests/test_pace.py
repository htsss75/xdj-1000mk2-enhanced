"""30 pictures a second on our screens, 20 wherever that is too much, and all that is timed at the same speed as ever: deck/pace.c"""
import time

import pytest

from conftest import MODEW
from layout import MENU, PERFORM, UTILITY
from test_lists import first_level

CLOCK = 0x0CFCCED8                              # ms since power-on: the emulator's own time, whatever the computer it runs on is busy with
BEGUN, TOOK, CALM = 4, 8, 12                    # deck/pace.c


def pace(player, ms=3000):
    """pictures a second, and ticks"""
    begun, ticks = player.ours("pace") + BEGUN, player.ours("ticks")
    ours, began, first, n, last = player.count("frames"), player.u32(CLOCK), player.u32(ticks), 0, player.u32(begun)
    while (now := player.u32(CLOCK)) - began < ms:
        at = player.u32(begun)
        n, last = n + (at != last), at
    ours = player.count("frames") - ours        # those of our screens are counted there; the firmware's have to be watched
    return (ours or n) * 1000 / (now - began), (player.u32(ticks) - first) * 1000 / (now - began)


def test_thirty_on_our_screens(start):
    player = start()
    for name, go in (("the playing screen", None), ("a track that plays", lambda: player.key("0x10:0x01")), ("the pads", lambda: player.touch(*PERFORM)),
                     ("a list", lambda: (player.touch(*PERFORM), time.sleep(1), first_level(player)))):
        if go:
            go()
            time.sleep(1.5)
        pictures, ticks = pace(player)
        print(f"{name}: {pictures:.1f} pictures and {ticks:.1f} ticks a second, the longest took {player.u32(player.ours('pace') + TOOK)} ms")
        assert 28 < pictures < 31 and ticks == pytest.approx(20, abs=.8), name


def test_twenty_on_the_firmwares(player):
    player.touch(*MENU, 100)
    time.sleep(.3)
    player.touch(*UTILITY, 100)
    player.wait(lambda: player.u32(MODEW) == 6, "UTILITY", 2)
    time.sleep(1.5)
    pictures, ticks = pace(player)
    player.touch(567, 37)                       # where the original leads back to the playing screen
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen again", 3)
    assert 19 < pictures < 20.8 and ticks == pytest.approx(20, abs=.8)


def test_twenty_for_a_while_after_a_long_picture(player):
    """as after one that took 30 ms: 13 pictures until that is forgotten, or the 40 of CALM"""
    at = player.ours("pace")
    for where, value in ((CALM, 40), (TOOK, 57)):
        time.sleep(1)
        assert pace(player, 1500)[0] > 28
        player.d.write(at + where, value.to_bytes(4, "little"))
        pictures, ticks = pace(player, 1500)
        assert 19 < pictures < 21.5 and ticks == pytest.approx(20, abs=1.2), where
        time.sleep(1)
        assert pace(player, 1500)[0] > 28, "never fast again"
