"""What a picture costs the player: instructions, counted by a QEMU plugin."""
import os
import time

from layout import SHORTCUT
from test_wave import choose

PICTURE = 3_300_000             # with our screen it is 2,800,000 to 3,000,000, with the firmware's own 5,300,000 to 6,000,000
OURS, UNCACHED = 50_000, 1_200  # our code alone (46,000 and 1,040): instructions, memory accesses past the cache


def test_a_picture_stays_cheap(start, layout):
    import cost
    def measured():
        s = cost.span(4)
        n = cost.runs(s, cost.PAINTER)
        total, (ours, uncached) = cost.work(s) / n, cost.ours(s)
        print(f"{n} pictures, {total:,.0f} instructions each; ours {ours / n:,.0f}, {uncached / n:,.0f} past the cache")
        assert n > 20
        assert total < PICTURE and ours / n < OURS and uncached / n < UNCACHED
        return ours / n
    player = start(args=cost.args())
    player.wait(lambda: os.path.exists(cost.out()), "the counter", 5)
    player.next_track()
    time.sleep(2.5)                             # loading a track costs too, once
    playing = measured()
    for look in (1, 2, 0):                      # RGB and BLUE are not to cost more than three bands. The same look twice: up to 3 % apart
        choose(player, layout, look)
        time.sleep(1)
        assert not look or measured() < playing * 1.05
    player.touch(*SHORTCUT)                     # with the page of settings up it has to be less
    time.sleep(1)
    page = measured()
    assert player.u32(player.u32(0x0A000028)) and page < playing
