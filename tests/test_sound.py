"""A "stop" the sound processor loses (deck/sound.c): just when it goes on by itself, after it had run out of music. The next track
then never comes, or none can be played any more, on the original either. Ours says it again."""
import struct
import time

from conftest import MODEW, TRACK
from test_heap import Call
from test_wave import play

LOAD, SAY = 0x0931B736, 0x0931A8A4          # firmware: sends "load this track", once the sound processor has stopped; writes a word to its memory
SLEEP = 0x0958BECC                          # (ms)
WANTS, SAYS = 0x1182CFB0, 0x11837678        # there: what it means to do, and where it says so
GOES_ON = 8
STATE = 0x0D5B0E34                          # 2: a track is being loaded
FAILED = 14                                 # it cannot be played
STOPPED = 0x0A000000 + 4 * 26               # -> how often ours had to help


def lose_the_stop(player):
    """calls the next track; between "stop" and "load" the sound processor writes that it goes on"""
    c = Call.__new__(Call)
    c.g, c.at = player.d.Gdb(), LOAD
    c.g.cmd(b"Z0,%x,2" % LOAD)
    try:
        c.g.s.sendall(b"$c#63")
        player.key("0x12:0x02")
        c.g.s.settimeout(20)
        c.g.packet()
        r = c.g.regs()
        assert r[16] == LOAD
        c.g.cmd(b"z0,%x,2" % LOAD)
        c.stack = r[15]
        for word in (WANTS, SAYS):
            c.call(SAY, LOAD, word, GOES_ON)
        c.call(SLEEP, LOAD, 30)                     # until it does
        for n, v in ((4, r[4]), (5, r[5]), (6, r[6]), (7, r[7]), (17, r[17])):
            assert c.g.cmd(b"P%x=" % n + struct.pack("<I", v).hex().encode()) == b"OK"
    finally:
        c.g.close()


def test_a_lost_stop_is_said_again(player):
    player.next_track()
    play(player)
    before, helped = player.u32(TRACK), player.u32(player.u32(STOPPED))
    lose_the_stop(player)
    player.wait(lambda: player.u32(player.u32(STOPPED)) == helped + 1, "the second stop", 8)
    player.wait(lambda: player.u32(TRACK) not in (0, before) and player.u32(STATE) not in (2, FAILED), "the next track", 8)
    play(player)
    player.next_track()                         # and the one after it, as always
    play(player)
    assert player.u32(player.u32(STOPPED)) == helped + 1


def test_the_original_cannot_play_any_more(start):
    stock = start(ours=False)
    stock.next_track()
    lose_the_stop(stock)
    stock.wait(lambda: stock.u32(STATE) == FAILED, "the failure", 10)
    stock.key("0x13:0x04")                      # nor one that is chosen from the list
    stock.wait(lambda: stock.u32(MODEW) == 2, "the list", 5)
    time.sleep(1)
    stock.key("0x11:0x01")
    stock.wait(lambda: stock.u32(MODEW) == 1, "the playing screen", 5)
    time.sleep(5)
    assert stock.u32(STATE) == FAILED and not stock.u32(TRACK)
