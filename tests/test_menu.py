"""The three lines at the top right: they turn into a cross, and the menu hangs under it, over the waveform or a list."""
import time

import numpy as np
import pytest
from conftest import LENMS, MODEW, POSMS
from layout import LINK, MENU, PERFORM, PREVIOUS, REKORDBOX, UTILITY
from test_lists import HELD, INFO, OPEN_INFO, POPUP, SEARCH, STICK, TAG_LIST, WAVEFORM, browse, category, line, lists, look, name, open_tracks, shows, text, tracks, turn      # noqa: F401
from test_page import CLOSE, PAGE

BESIDE = 300, 200                                       # on the waveform; on a line of a list


def finger(q, down, x, y):
    q("input-send-event", events=[{"type": "abs", "data": {"axis": "x", "value": round(x * 32767 / 799)}},
                                  {"type": "abs", "data": {"axis": "y", "value": round(y * 32767 / 479)}},
                                  {"type": "btn", "data": {"down": down, "button": "left"}}])


def is_open(player, look, lit=0):                       # noqa: F811
    s = player.screen()
    return all(np.array_equal(s[y, x], want) for y, x, want in look.menu_parts(lit))


def is_closed(player, look):                            # noqa: F811
    """nothing is left of it: the square is as in the picture, and none of the frame's corners"""
    s, (x0, y0, x1, y1) = player.screen(), look.menu_lines[0]
    rim = look.menu[look.drop[1], look.drop[0]]
    return np.array_equal(s[y0:y1, x0:x1], look.background[y0:y1, x0:x1]) and (s[look.drop[3] - 1, look.drop[0]:look.drop[2]] != rim).any()


def around(player, look, before):                      # noqa: F811
    """is all as before that the menu is not over? Right of it are three columns where nothing is while it is up"""
    now, (x0, y0, x1, y1), (a, b, c, d) = player.screen(), look.menu_lines[0], look.drop
    for s in (now, before := before.copy()):
        s[y0:y1, x0:x1] = s[b:d, a:] = 0
    assert np.array_equal(now, before), np.argwhere(now != before)[[0, -1]].tolist()
    return True


def open_it(player, look):                              # noqa: F811
    player.touch(*MENU, 150)
    player.wait(lambda: is_open(player, look), "the menu", 3)


def closes(player, look, how="it"):                     # noqa: F811
    player.wait(lambda: is_closed(player, look), f"no menu after {how}", 3)


def playing(player):
    if player.u32(MODEW) != 1:
        player.touch(*{2: WAVEFORM, 3: TAG_LIST, 4: INFO}[player.u32(MODEW)])
        player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 5)
    time.sleep(.6)


def moves(player):
    a = player.u32(POSMS)
    time.sleep(.3)
    return player.u32(POSMS) != a


def plays(player, on=True):
    if moves(player) != on:
        player.key("0x10:0x01")
        player.wait(lambda: moves(player) == on, "play" if on else "pause", 4)


def test_over_the_waveform(player, layout):
    """it is there in every picture, whatever moves behind it, and what is around it goes on"""
    plays(player)
    assert is_closed(player, layout)
    open_it(player, layout)
    x0, y0, x1, y1 = layout.drop
    beside, before = set(), player.u32(POSMS)
    for _ in range(12):
        s = player.screen()
        assert all(np.array_equal(s[y, x], want) for y, x, want in layout.menu_parts())
        beside.add((s[layout.wave[1]:y1, :x0].tobytes(), s[y1:layout.wave[3], x0:].tobytes()))
        assert (s[y1:layout.wave[3], x0:x1] != 0).any()
        time.sleep(.11)
    assert len({a for a, _ in beside}) > 8 and len({b for _, b in beside}) > 8 and player.u32(POSMS) > before
    player.touch(*MENU, 150)
    closes(player, layout)


def test_nothing_is_left_of_it(player, layout):
    """stopped, the display is the same before and after"""
    plays(player, False)
    time.sleep(.5)
    before = player.screen()
    for close in (MENU, BESIDE, (30, 90), PERFORM):   # the cross, the waveform, CALL and PERFORM: these do nothing else then
        open_it(player, layout)
        assert around(player, layout, before)
        player.touch(*close, 150)
        closes(player, layout, close)
        time.sleep(.4)
        now = player.screen()
        assert not (now != before).any(), (close, np.argwhere(now != before)[:3])
        assert player.u32(MODEW) == 1
    open_it(player, layout)
    player.key("0x13:0x04")                             # BACK, which does no more than that either
    closes(player, layout, "BACK")
    time.sleep(.5)
    assert player.u32(MODEW) == 1
    open_it(player, layout)
    player.shortcut()
    player.wait(lambda: player.u32(player.u32(PAGE)) == 1, "the page of settings", 3)
    player.touch(*CLOSE)
    closes(player, layout, "SHORTCUT")
    time.sleep(.4)
    assert not (player.screen() != before).any()


def test_a_finger_on_a_line(player, layout):
    """it is lit, and does nothing when the finger slides off it"""
    open_it(player, layout)
    for lit, (x, y) in enumerate((UTILITY, LINK, REKORDBOX, PREVIOUS), 1):
        q = player.d.Qmp()
        finger(q, True, x, y)
        time.sleep(.4)
        q.close()
        assert is_open(player, layout, lit)
        q = player.d.Qmp()
        finger(q, True, 300, 250)
        time.sleep(.2)
        finger(q, False, 300, 250)
        q.close()
        time.sleep(.8)
        assert is_open(player, layout) and player.u32(MODEW) == 1 and not player.u32(POPUP) & 8
    player.touch(*MENU, 150)
    closes(player, layout)


def test_the_track_goes_on(player, layout):
    """into UTILITY, which is our page of settings, from there into the original's, and back"""
    plays(player)
    open_it(player, layout)
    player.touch(*UTILITY, 100)
    player.wait(lambda: player.u32(player.u32(PAGE)) == 1, "the page of settings", 2)
    time.sleep(1.2)
    assert player.u32(MODEW) == 1 and player.u32(player.u32(PAGE)) == 1 and moves(player)
    player.touch(*CLOSE)
    closes(player, layout, "the page of settings")
    player.utility(layout)
    time.sleep(1.2)                                     # MENU is let go by now, and did nothing more
    assert player.u32(MODEW) == 6 and moves(player)
    player.touch(567, 37, 150)
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 4)
    closes(player, layout, "UTILITY")
    assert moves(player)


def test_over_the_pads(player, layout):
    """they stay where they are"""
    plays(player, False)
    player.touch(*PERFORM)
    player.wait(lambda: player.u32(player.u32(PAGE)) == 3, "the pads", 3)
    time.sleep(.6)
    before = player.screen()
    open_it(player, layout)
    assert around(player, layout, before)
    player.touch(*BESIDE, 150)
    time.sleep(.5)
    assert not (player.screen() != before).any()
    player.previous()
    player.touch(*MENU, 150)
    player.wait(lambda: not player.u32(POPUP) & 8, "the playing screen", 4)
    time.sleep(.6)
    assert not (player.screen() != before).any()
    player.touch(*PERFORM)
    player.wait(lambda: not player.u32(player.u32(PAGE)), "no pads", 3)


def test_over_a_list(browse, look):                     # noqa: F811
    """the list stands still under it; the selector closes it and moves the list"""
    open_tracks(browse)
    plays(browse, False)
    before = browse.screen()
    open_it(browse, look)
    assert around(browse, look, before)
    browse.touch(*line(3), 150)                         # beside it: closes it, and chooses nothing
    closes(browse, look)
    shows(browse, *tracks(browse, look, 1))
    open_it(browse, look)
    turn(browse, 1)
    closes(browse, look, "the selector")
    shows(browse, *tracks(browse, look, 2), look.filter_button(False))
    open_it(browse, look)
    browse.key("0x13:0x04")
    closes(browse, look, "BACK")
    time.sleep(.5)
    assert name(browse) == "TRACK"
    turn(browse, -1)
    shows(browse, *tracks(browse, look, 1))


def test_held_over_a_list(browse, look):                # noqa: F811
    """the original's menu, for what is on no line of ours; the three lines close it"""
    open_tracks(browse)
    browse.touch(*MENU, HELD)
    browse.wait(lambda: browse.u32(POPUP) & 8 and text(browse, 0, 1).strip("\u3010\u3011") == "SORT", "the window", 4)
    time.sleep(.5)
    assert not is_open(browse, look)
    browse.touch(*MENU, 150)
    browse.wait(lambda: not browse.u32(POPUP) & 8, "no window", 4)
    time.sleep(.5)
    assert not is_open(browse, look)
    shows(browse, *tracks(browse, look, 1))


@pytest.mark.parametrize("where", ["first level", "tracks", "tag list", "info", "search"])
def test_the_lines_from_everywhere(browse, look, where):        # noqa: F811
    """UTILITY, our page and the original's, and back to where it was opened; the tracks loaded before, on the playing screen"""
    def go():
        if where == "tracks":
            open_tracks(browse)
        elif where == "tag list":
            browse.touch(*TAG_LIST, 150)
            browse.wait(lambda: browse.u32(MODEW) == 3, "the tag list", 5)
        elif where == "info":
            playing(browse)
            browse.touch(*OPEN_INFO)
            browse.wait(lambda: browse.u32(MODEW) == 4, "INFO", 5)
        elif where == "search":
            browse.touch(*category(SEARCH), 150)
            browse.wait(lambda: browse.u32(0x0DA77DB0) == 1, "the keyboard", 6)
        time.sleep(1)
    go()
    was = browse.u32(MODEW)
    open_it(browse, look)
    browse.touch(*UTILITY, 150)
    browse.wait(lambda: browse.u32(browse.u32(PAGE)) == 1, "the page of settings", 4)
    if where == "search":                               # there is no room for it over the keyboard
        was = 1
    time.sleep(.8)
    assert browse.u32(MODEW) == was and browse.u32(browse.u32(PAGE)) == 1
    browse.touch(*CLOSE)
    browse.wait(lambda: not browse.u32(browse.u32(PAGE)), "no page", 3)
    time.sleep(.5)
    assert browse.u32(MODEW) == was and is_closed(browse, look)
    browse.utility(look)
    time.sleep(.8)
    browse.touch(567, 37, 150)
    browse.wait(lambda: browse.u32(MODEW) == was, "the list again", 4)
    time.sleep(1)
    open_it(browse, look)
    browse.touch(*PREVIOUS, 150)
    browse.wait(lambda: browse.u32(MODEW) == 1 and browse.u32(POPUP) & 8, "the tracks loaded before", 6)
    time.sleep(.8)
    assert not is_open(browse, look) and text(browse, 0, 1).strip("\u3010\u3011") == "LOAD PREVIOUS TRACK"
    browse.touch(*MENU, 150)
    browse.wait(lambda: browse.u32(MODEW) == 1 and not browse.u32(POPUP) & 8, "the playing screen", 4)
    time.sleep(1.2)
    assert browse.u32(MODEW) == 1 and not browse.u32(POPUP) & 8 and browse.alive()


def test_with_no_track(start, layout):
    """behind it is only the original's own, empty waveform then, which is copied in another way"""
    player = start()
    plays(player, False)                                # else it would go on in an emergency loop
    player.d.unplug()
    player.wait(lambda: not player.u32(LENMS), "no track", 10)
    if player.u32(MODEW) != 1:
        player.touch(*WAVEFORM)
        player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 5)
    time.sleep(1)
    before = player.screen()
    open_it(player, layout)
    assert around(player, layout, before)
    for _ in range(5):
        assert is_open(player, layout)
    player.touch(*MENU, 150)
    closes(player, layout)
    time.sleep(.4)
    assert not (player.screen() != before).any()


@pytest.mark.parametrize("line,title", [(LINK, "LINK"), (REKORDBOX, "rekordbox")], ids=["link", "rekordbox"])
def test_the_sources(browse, look, line, title):        # noqa: F811
    """from a list and from the playing screen: what the firmware's own button opens. Its lists are empty here"""
    for leave in (lambda: open_tracks(browse), lambda: playing(browse)):
        leave()
        browse.menu(line)
        browse.wait(lambda: browse.u32(MODEW) == 2 and name(browse).endswith(title), title, 5)
        time.sleep(.6)
        assert is_closed(browse, look) and not browse.u32(POPUP) & 8
        rows, columns, none = look.categories([0] * 7)      # those of the stick would lead back to it
        assert np.array_equal(browse.screen()[rows, columns], none)
        browse.touch(*category(0x83), 150)
        time.sleep(1.2)
        assert name(browse).endswith(title)
        browse.touch(*STICK, 150)
        browse.wait(lambda: name(browse) != title and browse.u32(MODEW) == 2, "the stick's own lists", 5)
        time.sleep(.6)
