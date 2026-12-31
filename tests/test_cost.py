"""What a picture costs the player: instructions, counted by a QEMU plugin."""
import os
import tempfile
import time

import cost
from conftest import POSMS
from layout import INFO, KEY, KEY_UP, MENU, PERFORM
from pair import Pair
from test_link import TITLES, USB, Linked
from test_page import CLOSE, PAGE
from test_screen import lamp
from test_wave import choose, play

PICTURE = 3_300_000
OURS, UNCACHED = 66_000, 1_200  # our code alone (60,200 and 970; RGB and PERFORM 62,200, the menu 63,300): instructions, memory accesses past the cache,
                                # from the cue point on; up to 68,000 where the music is louder. 5,300 are the way out of a mistake, rescue.c
LINKED = 68_000                 # and with another player's waveform above ours (63,000), or its beats (65,900): 1,100 more than before the letters of E3, which are larger


def measured(seconds, limit, run=None):
    """instructions of our code per picture"""
    s = cost.span(seconds, run)
    n = cost.runs(s, cost.PAINTER)
    total, (ours, uncached) = cost.work(s) / n, cost.ours(s)
    print(f"{n} pictures, {total:,.0f} instructions each; ours {ours / n:,.0f}, {uncached / n:,.0f} past the cache")
    assert n > 20
    assert total < PICTURE and ours / n < limit and uncached / n < UNCACHED
    return ours / n


def again(player):
    """from its cue point on, so that all are measured with the same music: what is drawn costs up to a fifth more elsewhere in it"""
    player.key("0x10:0x02")
    time.sleep(.6)
    play(player)
    time.sleep(1)


def test_a_picture_stays_cheap(start, layout):
    player = start(args=cost.args())
    player.wait(lambda: os.path.exists(cost.out()), "the counter", 5)
    player.next_track()
    time.sleep(2.5)                             # loading a track costs too, once
    again(player)
    playing = measured(4, OURS)
    for look in (1, 2, 0):                      # RGB and BLUE are not to cost more than three bands. The same look twice: up to 3 % apart
        choose(player, layout, look)
        again(player)
        assert not look or measured(4, OURS) < playing * 1.05
    player.shortcut()                     # with the page of settings up it has to be less
    again(player)
    page = measured(4, OURS)
    assert player.u32(player.u32(PAGE)) == 1 and page < playing
    player.touch(*CLOSE)
    time.sleep(1)
    player.touch(*MENU)                         # the menu is drawn once; the waveform goes around it. 3,000 more
    again(player)
    assert measured(4, OURS) < playing * 1.1
    player.touch(*MENU)
    time.sleep(1)
    player.touch(*PERFORM)                      # about as much with the pads up: 5 % more, and the measure itself moves by 1 %
    again(player)
    pads = measured(4, OURS)
    assert player.u32(player.u32(PAGE)) == 3 and pads < playing * 1.07


def test_another_player_costs_little(built, layout):
    pair = Pair(tempfile.mkdtemp(prefix="pair-", dir=os.environ["DECK_RUN"]), cost.args)
    try:
        one, two = Linked(pair.players[0], built), Linked(pair.players[1])
        one.load(USB, TITLES[1])
        play(one)
        two.load_there(TITLES[0])
        play(two)
        for kind in (0, 1, 2):                  # WAVE, TYPE 1, TYPE 2
            choose(one, layout, kind, "phase")
            time.sleep(1.5)
            a = one.u32(POSMS), two.u32(POSMS)
            measured(6, LINKED, one.d.RUN)
            assert one.u32(POSMS) > a[0] and two.u32(POSMS) > a[1]      # both still play
        for spot in (KEY, KEY_UP):              # another key, and the row of buttons for it
            one.touch(*spot, 150)
            time.sleep(.8)
        measured(6, LINKED, one.d.RUN)
        assert lamp(one.screen(), layout, "keys")
        one.touch(*INFO, ms=1100)               # LINK INFO in place of the waveform
        one.wait(lambda: one.u32(one.u32(PAGE)) == 2, "the page", 3)
        time.sleep(2)                           # until the cover is there
        measured(6, OURS, one.d.RUN)
        assert one.u32(one.u32(PAGE)) == 2
    finally:
        pair.stop()
