"""the windows of the menu, the stick's own colour, and the firmware's messages: over the lists, and over the playing screen"""
import time

import numpy as np
import pytest
from conftest import CELL, MODEW, TRACK
from layout import MENU as OPEN_MENU, TINT
from test_lists import (KIND, MENU, POPUP, SONGS, TAG_LIST, TICK, TITLES, TOTAL, USB, WAVEFORM, browse, category, cursor, drag, first_level, line, lists, look,      # noqa: F401
                        name, open_tracks, shows, text, tracks, turn)

BEFORE, MORE, CHOICE, PLAIN, CANCEL, OK = 0x24, 1, 0x64, 0x63, 0x9E, 0x9D
COLOUR, MESSAGE = 0x0DA77D98, 0x0DA45848
SAVED, FOUND = 0x7B, 0x7D                               # "Your settings have been saved to USB/SD.", "MY SETTINGS DATA was found. .."
BOX = 0x0A4F                                            # the blue of the box they are in
COLOURS = ["DEFAULT COLOR", "PINK", "RED", "ORANGE", "YELLOW", "GREEN", "AQUA", "BLUE", "PURPLE"]
UP, DOWN, RIGHT = "\u25b2", "\u25bc", "\u25b6"


def window(player):
    return bool(player.u32(POPUP) & 8)


def words(player, r):
    """line r of it, 0 its name, without the brackets the firmware has around some"""
    return text(player, r, 1).strip("\u3010\u3011")


def open_menu(player, spot=MENU, called=None):
    player.touch(*spot, 150)
    player.wait(lambda: window(player) and (not called or words(player, 0) == called), "its window", 4)
    time.sleep(.5)


def named(player, what):
    """the line of the window that says this"""
    return next(r for r in range(1, 8) if words(player, r) == what)


def in_window(player, what, called=None):
    """one touch on that line. called: the window it opens"""
    player.touch(600, line(named(player, what))[1], 120)
    player.wait(lambda: window(player) and words(player, 0) == called if called else not window(player), called or "no window", 5)
    time.sleep(.5)


def window_lines(player, look):
    """as they have to look, with what the firmware has there"""
    top, total = player.u32(CELL + 0x110C - 0x20), player.u32(CELL + 0x110C - 0x24)
    out = [look.window_line(0, words(player, 0))]
    for r in range(1, 8):
        t = CELL + 0x110C + 0x220 * r
        number = player.u16(t - 0x14) & 0xFF
        arrow = RIGHT if number == MORE else UP if r == 1 and top else DOWN if r == 7 and total > top + 7 else None
        out.append(look.window_line(r, words(player, r), number, bool(player.u32(t - 0x1C) & 8), player.u32(t - 0x18) == 1, arrow))
    return out


def box(player):
    """is a message to be seen?"""
    s = player.screen()
    return bool((s[176:180, 380:420] == s[177, 400]).all() and s[177, 400] not in (0, 0xFFFF) and (s[177, 250:550] == s[177, 400]).all() and (s[180:236, 250:550] == 0xFFFF).sum() > 300)


def no_message(player):
    player.wait(lambda: not player.u32(MESSAGE), "no message", 8)
    time.sleep(.3)


@pytest.fixture
def plain(browse):                                       # noqa: F811
    """the stick as it was afterwards"""
    yield browse
    if browse.u32(COLOUR):
        first_level(browse)
        open_menu(browse)
        in_window(browse, "BACKGROUND COLOR", "BACKGROUND COLOR")
        turn(browse, -9)
        time.sleep(.6)
        in_window(browse, COLOURS[0])
        no_message(browse)
        assert not browse.u32(COLOUR)


def test_the_tracks_loaded_before(start, look):         # noqa: F811
    """a list like the others: the first touch chooses, the second loads, and then the playing screen is there again"""
    player = start()
    open_menu(player, OPEN_MENU)
    shows(player, look.list_title("LOAD PREVIOUS TRACK", BEFORE), look.list_head("No other track yet"), look.list_bar(0, 0), *[look.list_line(r, "", 0, tracks=False) for r in range(1, 8)])
    player.touch(*line(1), 120)
    time.sleep(.5)
    player.touch(*MENU, 150)
    player.wait(lambda: not window(player), "the playing screen", 4)
    first = player.title()
    player.next_track()
    player.next_track()
    second = player.title()
    open_menu(player, OPEN_MENU)
    at = [text(player, r, 1) for r in (1, 2)]
    assert first in at and second not in at and player.u32(CELL + 0x110C - 0x24) == 2
    numbers = [player.u16(CELL + 0x110C + 0x220 * r - 0x14) & 0xFF for r in (1, 2)]
    shows(player, look.list_title("LOAD PREVIOUS TRACK", BEFORE), look.list_head("Track   1 / 2"), look.list_bar(0, 2),
          *[look.list_line(r, at[r - 1] if r < 3 else "", numbers[r - 1] if r < 3 else 0, r == 1, tracks=False) for r in range(1, 8)])
    player.touch(*line(2), 120)
    player.wait(lambda: player.u32(CELL + 0x110C + 0x440 - 0x1C) & 8, "the second line", 3)
    time.sleep(1)
    assert window(player) and player.title() in ("LOAD PREVIOUS TRACK", second)
    player.touch(*line(2), 120)
    player.wait(lambda: not window(player) and player.u32(MODEW) == 1 and player.title() == at[1], "that track, on the playing screen", 12)
    player.wait(lambda: player.u32(TRACK), "its waveform", 5)
    time.sleep(1)
    assert not window(player) and player.alive()


def test_what_is_done_with_one_touch(browse, look):     # noqa: F811
    """a line that is grey does nothing, one with an arrow opens the next window"""
    open_menu(browse, called="MY SETTINGS")
    shows(browse, *window_lines(browse, look))
    grey = [r for r in range(1, 8) if text(browse, r, 1) and browse.u32(CELL + 0x110C + 0x220 * r - 0x18) == 1]
    assert grey and words(browse, grey[0]) == "LOAD"  # there are none on this stick
    browse.touch(600, line(grey[0])[1], 120)
    time.sleep(1)
    assert window(browse) and words(browse, 0) == "MY SETTINGS" and not browse.u32(MESSAGE)
    in_window(browse, "BACKGROUND COLOR", "BACKGROUND COLOR")
    shows(browse, *window_lines(browse, look))
    browse.touch(200, 300, 120)                         # beside it
    browse.wait(lambda: not window(browse), "no window", 4)
    time.sleep(.5)
    shows(browse, look.list_title("USB", USB))


def test_the_colour_of_the_stick(plain, look, layout):  # noqa: F811
    """seen while it is chosen, kept, over every list, and as a line on the playing screen"""
    open_menu(plain)
    in_window(plain, "BACKGROUND COLOR", "BACKGROUND COLOR")
    turn(plain, 2)
    plain.wait(lambda: plain.u32(COLOUR) == 2, "red", 3)
    shows(plain, look.list_title("USB", USB, colour=2), *window_lines(plain, look))
    drag(plain, (600, 380), (600, 330), (600, 280), (600, 230))
    plain.wait(lambda: plain.u32(CELL + 0x110C - 0x20) == 2, "the last colours", 4)
    time.sleep(.6)
    shows(plain, *window_lines(plain, look))
    assert [words(plain, r) for r in range(1, 8)] == COLOURS[2:]
    in_window(plain, "BLUE")
    assert plain.u32(COLOUR) == 7 and plain.u32(MESSAGE) == SAVED
    plain.wait(lambda: box(plain), "that it was saved", 2)
    no_message(plain)
    open_tracks(plain)
    shows(plain, look.list_title("TRACK", SONGS, colour=7), *tracks(plain, look, 1))
    plain.touch(*WAVEFORM)
    plain.wait(lambda: plain.u32(MODEW) == 1, "the playing screen", 4)
    time.sleep(.6)
    s = plain.screen()
    assert (s[53:55] == TINT[7]).all()
    assert not (s != layout.background)[52].any() or (s[52] != TINT[7]).any()
    plain.shortcut()                                    # a page of ours is over it, and gone
    time.sleep(1)
    assert not (plain.screen()[53:55] == TINT[7]).all()
    plain.shortcut()
    plain.wait(lambda: (plain.screen()[53:55] == TINT[7]).all(), "the line", 4)


def test_a_message_can_be_seen_and_is_closed_by_a_finger(plain):
    """which does nothing else: on the original it is lost for the button too, but there one sees why"""
    for spot in (WAVEFORM, category(SONGS), line(2)):
        first_level(plain)
        open_menu(plain)
        in_window(plain, "BACKGROUND COLOR", "BACKGROUND COLOR")
        in_window(plain, "ORANGE")
        plain.wait(lambda: box(plain), "the message", 2)
        was = plain.u32(MODEW), name(plain), cursor(plain)
        assert plain.u32(MESSAGE) == SAVED
        plain.touch(*spot, 150)
        plain.wait(lambda: not plain.u32(MESSAGE), "no message", 1.5)
        time.sleep(1)
        assert not box(plain) and (plain.u32(MODEW), name(plain), cursor(plain)) == was
    plain.touch(*WAVEFORM)
    plain.wait(lambda: plain.u32(MODEW) == 1, "the playing screen", 4)


def test_a_message_over_the_playing_screen(player):
    """as large as its text, in the middle, on the original and here"""
    if player.u32(MODEW) != 1:
        player.touch(*WAVEFORM)
        player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 4)
    player.d.write(MESSAGE, FOUND.to_bytes(4, "little"))
    try:
        player.wait(lambda: box(player), "the message", 3)
    finally:
        player.d.write(MESSAGE, bytes(4))
    player.wait(lambda: not box(player), "no message", 3)


def test_ok_wants_a_second_touch(browse, look):         # noqa: F811
    """all other lines do what they say at once, but this one empties the tag list"""
    open_tracks(browse)
    browse.key("0x13:0x08")                             # TAG TRACK
    browse.touch(*TAG_LIST, 150)
    browse.wait(lambda: browse.u32(MODEW) == 3 and browse.u32(TOTAL) == 1 and text(browse, 1) == TITLES[0], "the tag list", 5)
    time.sleep(.5)

    def remove_all():
        open_menu(browse, called="LIST MENU")
        shows(browse, *window_lines(browse, look))
        in_window(browse, "TAGLIST MENU", "TAGLIST MENU")
        shows(browse, *window_lines(browse, look))
        browse.touch(600, line(named(browse, "REMOVE ALL TRACKS"))[1], 120)
        browse.wait(lambda: browse.u16(CELL + 0x110C + 0x220 - 0x14) in (CANCEL, OK), "CANCEL and OK", 4)
        time.sleep(.5)
        shows(browse, *window_lines(browse, look))
        at = {browse.u16(CELL + 0x110C + 0x220 * r - 0x14): r for r in (1, 2)}
        assert set(at) == {CANCEL, OK}
        return at
    at = remove_all()
    browse.touch(600, line(at[CANCEL])[1], 120)
    browse.wait(lambda: not window(browse), "no window", 4)
    time.sleep(1)
    assert browse.u32(TOTAL) == 1
    at = remove_all()
    browse.touch(600, line(at[OK])[1], 120)
    browse.wait(lambda: browse.u32(CELL + 0x110C + 0x220 * at[OK] - 0x1C) & 8, "the cursor on OK", 3)
    time.sleep(1)
    assert window(browse) and browse.u32(TOTAL) == 1
    browse.touch(600, line(at[OK])[1], 120)
    browse.wait(lambda: browse.u32(TOTAL) == 0, "an empty list", 5)
    shows(browse, look.list_title("TAG LIST", TICK))
    browse.touch(*WAVEFORM)
    time.sleep(1)
