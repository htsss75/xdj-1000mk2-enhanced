"""WAV files that say "plain samples" in the newer way. The original refuses them, though it can play what is in them"""
import time

from conftest import POSMS
from wavstick import KIND, make


def plays(player):
    a = player.u32(POSMS)
    player.wait(lambda: player.u32(POSMS) > a + 500, "it to play", 5)


def test_a_wav_file_in_the_newer_way_plays(start, tmp_path):
    img = str(tmp_path / "wav.img")
    make(img)
    player = start()
    player.change_stick(img)                    # waits until its first track plays
    seen = {player.title()}
    plays(player)
    player.next_track()
    plays(player)
    seen.add(player.title())
    assert seen == {"Glass Harbour", "Midnight Drive"} and KIND["Glass Harbour"][0] and not KIND["Midnight Drive"][0]


def test_more_bits_play_and_floating_point_is_refused(start, tmp_path):
    img, kind = str(tmp_path / "wav.img"), dict(KIND)
    kind["Glass Harbour"], kind["Midnight Drive"] = (True, 1, 24, 48000), (True, 3, 32, 44100)
    make(img, kind)
    player = start()
    player.change_stick(img)
    assert player.title() == "Glass Harbour"
    plays(player)
    player.key("0x12:0x02")
    time.sleep(4)
    stands = player.u32(POSMS)
    time.sleep(1)
    assert player.u32(POSMS) == stands
    assert player.alive()
