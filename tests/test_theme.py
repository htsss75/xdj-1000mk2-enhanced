"""The light theme: how it is chosen, and tests of the other files once more in it. The lists: test_theme_lists.py.
All tests in it: DECK_THEME=light."""
import os

import pytest
from conftest import Deck, PACKED, ends
from layout import Layout
from test_pads import closed, test_a_pressed_pad_lights_up, test_hot_cues, test_loops, track        # noqa: F401
from test_page import CLOSE, is_up, ours, show, shown, test_link_info_without_another_player, test_quantize_says_its_beat, value       # noqa: F401
from test_screen import shows


@pytest.fixture(scope="module")
def layout(built):
    return Layout(os.path.join(built, "ui.blob"), 0, 1)


@pytest.fixture(scope="module")
def player(built):
    d = Deck(built, lambda d: d.theme(1))
    yield d
    ends(d)


def choose(player, layout, light):
    show(player, layout)
    n = player.count("full paints")
    player.touch(*layout.spot("theme", light))
    player.wait(lambda: value(player, "theme") == light and shown(player, layout), "the page in the other theme", 4)
    assert is_up(player) and player.count("full paints") == n + 1
    player.touch(*CLOSE)


def test_there_and_back(player, layout):
    """nothing of the one is left in the other. The byte it is in has bits of the firmware's, and some that nobody uses: they stay"""
    before = [player.bytes(PACKED + at + 6, 2) for at in (0, 40)]
    for at, (byte, last) in zip((0, 40), before):
        player.d.write(PACKED + at + 6, bytes((byte | 0x60, last)))
    try:
        for light in (0, 1, 0, 1):
            choose(player, layout, light)
            now = layout.in_theme(light)
            player.wait(lambda: ours(player, now) and shows(player.screen(), now, "title", player.title()), "the playing screen", 4)
            assert [player.bytes(PACKED + at + 6, 2) for at in (0, 40)] == [bytes((byte & ~0x10 | 0x60 | light << 4, last)) for byte, last in before]
    finally:
        for at, (byte, last) in zip((0, 40), before):
            player.d.write(PACKED + at + 6, bytes((byte, last)))


def test_a_byte_that_is_not_ours(player, layout):
    """on a player that never had our settings that bit means nothing"""
    before = [player.bytes(PACKED + at + 6, 2) for at in (0, 40)]
    try:
        for at in (0, 40):
            player.d.write(PACKED + at + 6, b"\x10\0")
        player.wait(lambda: ours(player, layout.in_theme(0)), "the dark theme", 4)
    finally:
        for at, b in zip((0, 40), before):
            player.d.write(PACKED + at + 6, b)
