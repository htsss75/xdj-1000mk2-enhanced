"""The lists in the light theme: tests of the other files once more in it."""
import os
import time

import pytest
from conftest import MODEW
from layout import Layout
# in the order of that file: one leaves the list sorted, the next puts that right
from test_lists import (INFO, KIND, browse, lists, open_tracks, shows, sort_by, tracks, test_the_first_level, test_a_list_of_tracks,        # noqa: F401
                        test_sorted_by_bpm_and_key, test_sorted_by_artist, test_more_about_a_track)
from test_theme import choose, layout, player                   # noqa: F401
from test_windows import test_what_is_done_with_one_touch       # noqa: F401


@pytest.fixture(scope="module")
def look(built):
    return Layout(os.path.join(built, "ui.blob"), 1, 1)


def test_under_a_list(browse, look, layout):            # noqa: F811
    """chosen while a list is up"""
    open_tracks(browse)
    if browse.u32(KIND) == 6:                           # the firmware opens the panel again if it was there the last time
        browse.touch(*INFO, 150)
        browse.wait(lambda: browse.u32(KIND) != 6, "no panel", 4)
    sort_by(browse, "DEFAULT")
    try:
        for light in (0, 1):
            choose(browse, layout, light)
            now = look.in_theme(light)
            shows(browse, now.list_title("TRACK", 0x83), now.list_head("Track   1 / 4", "bpm"), *tracks(browse, now, 1))
            assert browse.u32(MODEW) == 2
    finally:
        browse.theme(1)
        time.sleep(.5)
