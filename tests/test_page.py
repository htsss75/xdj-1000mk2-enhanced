"""SHORTCUT, the page of settings: each choice has to be the player's own setting, shown, applied and kept."""
import socket
import struct
import time

import pytest
from conftest import LENMS, MODEW, PACKED, POSMS
from layout import INFO, LIGHT, OWN, SETTINGS, SOON, near, own, themed
from test_screen import NAV, clock, lamp, shows

PAGE, CLOSE = 0x0A000028, (27, 26)                          # the address of the flag that it is up; the cross
SLIP, QUANTIZE, TOLD = 0x0D5AE8DC, 0x0C7A485C, 0x0DA45848     # the last: which of its messages the firmware shows
WORDS = {"time": 0x0E341338, "lock": 0x0C7A48C0, "hotload": 0x0C7A48CC, "hotcolour": 0x0C7A48D0, "quantize": 0x0C7A48C8,
         "slipflash": 0x0C7A48A4, "light": 0x0C7A4854,
         "playmode": 0x0C7A48C4, "cuelevel": 0x0C7A4860, "onair": 0x0C7A4850, "player": 0x0C7A484C, "midi": 0x0C7A4888, "digital": 0x0C7A48A0, "power": 0x0C7A4890, "saver": 0x0C7A4858}
CHOICES = {"time": (0, 1), "autocue": (1, 0), "key": (1, 2, 0), "lock": (1, 0), "hotload": (0, 1, 2), "hotcolour": (1, 0),
           "quantize": (3, 2, 1, 0), "slipflash": (0, 1), "light": (1, 2, 4, 5, 3),
           "wave": (1, 2, 0), "phase": (1, 2, 0), "vinyl": (1, 0), "times": (1, 0), "artists": (1, 0),
           "cuelevel": (*range(8), 8), "onair": (0, 1), "midi": (*range(1, 16), 0), "digital": (0, 1), "saver": (0, 1), "theme": (1 - LIGHT, LIGHT)}       # the last: as the player comes
# in the 8 packed bytes: byte, mask, and what is there for each value
KEPT = {"theme": (6, 0x10, (0, 0x10)), "lock": (5, 0x01, (0, 1)), "hotload": (5, 0xC0, (0x00, 0x40, 0x80)), "quantize": (5, 0x18, (0x00, 0x08, 0x10, 0x18)),
        "hotcolour": (6, 0x80, (0, 0x80)), "slipflash": (2, 0x04, (0, 4)), "light": (0, 0xE0, (None, 0x20, 0x40, 0x60, 0x80, 0xA0))}


def value(player, name):
    if name == "autocue":
        return player.bytes(0x0D5B0E51, 1)[0]
    if name in OWN:
        return own(player.bytes(PACKED + 7, 1)[0], name)
    if name == "theme":
        return themed(player.bytes(PACKED, 8))
    if name in ("tab", "utility"):
        return player.u32(player.ours("tab")) if name == "tab" else 0
    v = player.u32(WORDS[name])
    return v - 1 if name == "midi" else 7 - v if name == "cuelevel" and v < 8 else v          # as UTILITY has them in its line


def moves(player):
    a = player.u32(POSMS)
    time.sleep(.6)
    return player.u32(POSMS) != a


def words(player, at):
    """a text of the firmware's lists"""
    return player.bytes(at + 2, 60).decode("utf-16-le", "replace").split("\0")[0].strip()


def values(player):
    return {number: value(player, name) for name, number in SETTINGS.items()}


def is_up(player):
    return player.u32(player.u32(PAGE))


def shown(player, layout):
    """all of the page, as it has to be with the settings of now"""
    now = values(player)
    got, want = player.screen()[:layout.rows], layout.in_theme(now[SETTINGS["theme"]]).page(now)
    got[1, 1] = want[1, 1]                                  # black in some pictures, page or not, and by none of the drawing lists
    return near(got, want)


def show(player, layout):
    if not is_up(player):
        player.shortcut()
    player.wait(lambda: is_up(player) and shown(player, layout), "the page", 4)


def ours(player, layout):
    """the playing screen, with nothing left of the page"""
    return not (player.screen() != layout.background)[layout.still()].any()


@pytest.fixture(autouse=True)
def closed(player, layout):
    yield
    if is_up(player):
        player.touch(*CLOSE)
    player.wait(lambda: not is_up(player) and ours(player, layout), "the playing screen", 4)


@pytest.mark.parametrize("button", [CLOSE, None], ids=["cross", "key"])
def test_opens_and_closes(player, layout, button):
    show(player, layout)
    time.sleep(.5)                                          # and stays: nothing of the waveform comes through
    assert shown(player, layout)
    player.touch(*button) if button else player.shortcut()
    player.wait(lambda: not is_up(player) and ours(player, layout), "the playing screen", 4)
    x0, y0, x1, y1 = layout.wave
    a = player.screen()
    time.sleep(.3)
    b = player.screen()
    assert shows(b, layout, "title", player.title()) and shows(b, layout, "length", clock(player.u32(LENMS)))
    assert (a != b)[y0:y1, x0:x1].any() and (b[y0:y1, x0:x1] != 0).mean() > .02, "the waveform has to be back"


@pytest.mark.parametrize("name", CHOICES)
def test_each_choice_is_the_players_own(player, layout, name):
    show(player, layout)
    others = [n for n in (*OWN, "theme") if n != name]
    came, there = value(player, name), [value(player, n) for n in others]
    for v in CHOICES[name]:
        player.choose(layout, name, v)
        player.wait(lambda: value(player, name) == v and shown(player, layout), f"{name} = {v}", 4)
        if name in KEPT:
            byte, mask, want = KEPT[name]
            player.wait(lambda: want[v] in [player.bytes(PACKED + at + byte, 1)[0] & mask for at in (0, 40)], f"{name} = {v} to be kept", 4)
        if name in OWN:                                     # both copies
            assert [own(player.bytes(PACKED + at + 7, 1)[0], name) for at in (0, 40)] == [v, v]
        assert [value(player, n) for n in others] == there, "nothing else of ours changes"
    assert came in (CHOICES[name][-1], value(player, name))


def test_the_tabs(player, layout):
    """each is there at once, and the one that was seen last comes again"""
    show(player, layout)
    for tab in (1, 2, 0, 2):
        player.touch(*layout.spot("tab", tab)[1], 150)
        player.wait(lambda: value(player, "tab") == tab and shown(player, layout), f"tab {tab}", 3)
    player.touch(*CLOSE)
    player.wait(lambda: not is_up(player), "no page", 3)
    show(player, layout)
    assert value(player, "tab") == 2
    player.touch(*layout.spot("tab", 0)[1], 150)
    player.wait(lambda: value(player, "tab") == 0 and shown(player, layout), "the first tab", 3)


def message(player):
    """the firmware says something. A finger closes it"""
    player.wait(lambda: player.u32(TOLD), "a message", 3)
    time.sleep(.5)
    player.touch(400, 300, 120)
    player.wait(lambda: not player.u32(TOLD), "no message", 3)
    time.sleep(.3)


def test_play_mode(player, layout):
    """not while it plays: then the player says so, as in UTILITY. SINGLE stands where TRACK does, as on the original"""
    show(player, layout)
    if not moves(player):
        player.key("0x10:0x01")
        player.wait(lambda: moves(player), "it to play", 5)
    player.choose(layout, "playmode", 1)
    message(player)
    assert value(player, "playmode") == 0 and is_up(player)
    player.wait(lambda: shown(player, layout), "the page, whole", 3)
    player.key("0x10:0x01")
    player.wait(lambda: not moves(player), "it to stop", 5)
    for v in (1, 0):
        player.choose(layout, "playmode", v)
        player.wait(lambda: value(player, "playmode") == v and shown(player, layout) and lamp(player.screen(), layout, "single") == v, f"play mode {v}", 4)
    player.key("0x10:0x01")
    player.wait(lambda: moves(player), "it to play", 5)


def test_player_number_and_power(player, layout):
    """the first cannot be changed with a stick in: a message. For NEVER there is one too, once it is chosen"""
    show(player, layout)
    was = value(player, "player")
    player.choose(layout, "player", 3)
    message(player)
    assert value(player, "player") == was
    player.choose(layout, "power", 0)
    player.wait(lambda: value(player, "power") == 0, "never", 3)
    message(player)
    player.choose(layout, "power", 1)
    player.wait(lambda: value(player, "power") == 1 and shown(player, layout), "20 min", 3)


def test_utility_has_the_same(player, layout):
    """our button opens it, and what was chosen here stands there"""
    show(player, layout)
    for name, v in (("cuelevel", 2), ("onair", 0), ("midi", 6), ("digital", 0), ("saver", 0)):
        player.choose(layout, name, v)
        player.wait(lambda: value(player, name) == v, f"{name} = {v}", 3)
    player.choose(layout, "utility", 1)
    player.wait(lambda: player.u32(MODEW) == 6, "UTILITY", 4)
    time.sleep(1)
    lines = {}
    for _ in range(5):
        for r in range(1, 8):
            lines[words(player, 0x0DA77E0C + 0x220 * r)] = words(player, 0x0DA77E0C + 0x110C + 0x220 * r)
        for _ in range(5):
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:1:0:rot", ("127.0.0.1", player.d.KEYPORT))
            time.sleep(.15)
        time.sleep(.4)
    want = {"AUTO CUE LEVEL": "-66dB", "ON AIR DISPLAY": "OFF", "MIDI CHANNEL": "7", "DIGITAL OUT": "16bit", "SCREEN SAVER": "OFF"}
    assert {k: lines.get(k) for k in want} == want
    player.touch(567, 37, 150)                              # its own name, on the original's screen: closes it
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 5)
    show(player, layout)
    for name, v in (("cuelevel", 8), ("onair", 1), ("midi", 0), ("digital", 1), ("saver", 1)):
        player.choose(layout, name, v)
        player.wait(lambda: value(player, name) == v, f"{name} = {v}", 3)


def test_what_is_set_elsewhere_shows(player, layout):
    """the TIME MODE key: short, the time played or left; long, AUTO CUE"""
    show(player, layout)
    for _ in range(2):
        for spec, name, wait in (("0x13:0x02:150", "time", .5), ("0x13:0x02:2000", "autocue", 2.6)):
            was = value(player, name)
            player.d.key(spec)
            time.sleep(wait)
            player.wait(lambda: value(player, name) != was and shown(player, layout), name, 4)


def test_time_played(player, layout):
    for v, left in ((0, False), (1, True)):
        show(player, layout)
        player.choose(layout, "time", v)
        for _ in range(2):                                  # under the page, and without it
            def right():
                a, s, b = player.u32(POSMS), player.screen(), player.u32(POSMS)
                times = {clock(max(0, player.u32(LENMS) - p) if left else p) for p in range(max(a - 200, 0), b + 200, 50)}
                return any(shows(s, layout, "remain", t, colour=c) for t in times for c in (None, SOON)) and lamp(s, layout, "time played") != left
            player.wait(right, f"the time, left={left}", 4)
            if is_up(player):
                player.touch(*CLOSE)
                player.wait(lambda: not is_up(player), "the playing screen", 4)


def test_a_finger_on_the_time(player, layout):
    """the other of the two, once, however long it stays there: AUTO CUE is only on the key"""
    for ms in (150, 2500):
        was, auto = value(player, "time"), value(player, "autocue")
        player.touch(320, 372, ms)
        player.wait(lambda: value(player, "time") == 1 - was, "the other time", 4)
        player.wait(lambda: lamp(player.screen(), layout, "time played") == was, "its name", 4)
        time.sleep(.6)
        assert value(player, "time") == 1 - was and value(player, "autocue") == auto


def test_quantize_says_its_beat(player, layout):
    lit = struct.unpack_from("<H", layout.b, layout.look + 38)[0]
    show(player, layout)
    for on in (1, 0):
        if player.bytes(QUANTIZE, 1)[0] != on:
            player.key("0x13:0x01")
        for v, text in ((3, "1/8"), (2, "1/4"), (1, "1/2"), (0, "1")):
            player.choose(layout, "quantize", v)
            player.wait(lambda: shows(player.screen(), layout, "beatvalue", text, colour=lit if on else None), f"{text}, on={on}", 4)
            assert lamp(player.screen(), layout, "quantize") == on
    player.key("0x13:0x01")


def test_the_lower_part_goes_on(player, layout):
    show(player, layout)
    was = player.bytes(SLIP, 1)
    a = player.screen()[layout.rows:]
    for _ in range(2):
        player.touch(29, 466)                               # SLIP
        time.sleep(.6)
        now = player.bytes(SLIP, 1)
        assert now != was and shown(player, layout)
        was = now
    b = player.screen()[layout.rows:]
    assert (a != b).any(), "the time stands still"


def test_what_is_under_the_page_is_dead(player, layout):
    """CALL, SLIP's old place, the firmware's buttons in their own places, and the space between ours"""
    show(player, layout)
    before = values(player)
    for spot in ((300, 26), (400, 26), (165, 57), (380, 57), (700, 57)):
        player.touch(*spot, 150)
        time.sleep(.3)
        assert is_up(player) and player.u32(MODEW) == 1 and values(player) == before, spot


def test_back_closes_it(player, layout):
    """and only the next press opens the list, as without the page"""
    show(player, layout)
    player.key("0x13:0x04")
    player.wait(lambda: not is_up(player) and ours(player, layout), "the playing screen", 4)
    time.sleep(1)
    assert player.u32(MODEW) == 1
    player.key("0x13:0x04")
    player.wait(lambda: player.u32(MODEW) == 2, "the list", 4)
    player.touch(*NAV["browse"][1])
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 5)


def test_another_screen_closes_it(player, layout):
    show(player, layout)
    player.original(165, 37)                                # BROWSE, where only the firmware has it
    player.wait(lambda: player.u32(MODEW) == 2, "the list", 4)
    player.touch(*NAV["browse"][1])
    player.wait(lambda: player.u32(MODEW) == 1 and not is_up(player) and ours(player, layout), "the playing screen", 5)
    player.touch(*NAV["info"][0])                           # the buttons at the top are there again
    player.wait(lambda: player.u32(MODEW) == 4, "INFO", 4)
    player.touch(*NAV["info"][1])
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 4)


def test_a_new_track_does_not_come_through(player, layout):
    show(player, layout)
    title = player.title()
    player.next_track()
    assert player.title() != title and is_up(player)
    for _ in range(4):
        assert shown(player, layout)
        time.sleep(.3)
    player.touch(*CLOSE)
    player.wait(lambda: not is_up(player) and shows(player.screen(), layout, "title", player.title()), "the new title", 4)


def test_settings_outlive_the_power(start, layout):
    """switched off and on: the firmware starts anew, from what it has in its flash"""
    player = start()
    want = {"quantize": 2, "light": 4, "lock": 1, "hotcolour": 1, "wave": 1, "key": 2, "times": 1, "artists": 1, "cuelevel": 3, "onair": 0, "midi": 11, "digital": 0, "saver": 0, "theme": 1 - LIGHT}       # those of ours share a byte, but for the theme
    show(player, layout)
    for name, v in want.items():
        player.choose(layout, name, v)
        player.wait(lambda: value(player, name) == v, f"{name} = {v}", 4)
        time.sleep(.3)
    time.sleep(1.5)
    player.d.write(PACKED, bytes(80))                       # the memory may survive this: nothing in it may pass for a setting
    for name in WORDS:
        player.d.write(WORDS[name], b"\xEE" * 4)
    player.d.Qmp()("system_reset")
    time.sleep(3)
    player.wait(lambda: [value(player, name) for name in want] == list(want.values()), "the settings", 70)


def test_link_info_without_another_player(player, layout):
    """INFO held. With another player: test_link.py"""
    player.touch(*INFO, ms=1100)
    player.wait(lambda: is_up(player) == 2, "the page", 3)

    def right():
        got, want = player.screen()[:layout.rows], layout.link_info([])
        got[1, 1] = want[1, 1]
        return near(got, want)
    player.wait(right, "that nobody is there", 3)
    assert player.u32(MODEW) == 1
