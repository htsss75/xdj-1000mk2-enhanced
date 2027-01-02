"""BROWSE and TAG LIST: what is on the display, line for line, and a finger on it. With the stick that has keys and covers."""
import os
import socket
import time

import coverstick
import numpy as np
import pytest
from conftest import CELL, LENMS, MODEW, POSMS, TRACK
from layout import BROWSE, Layout, PERFORM, PLAYHEAD, written
from test_header import has_cover
from test_page import CLOSE, PAGE
from test_screen import lamp

MASTER = 0x0E341408                                     # who else is the tempo master, 0 nobody
TOTAL, TOP, POPUP, KIND, KEYBOARD = 0x0DA77DE8, 0x0DA77DEC, 0x0DA77D90, 0x0DA77D94, 0x0DA77DB0
ARTIST, ALBUM, SONGS, KEYS, PLAYLIST, HISTORY, SEARCH = 0x81, 0x82, 0x83, 0x8B, 0x84, 0x95, 0x91       # the categories of this stick
CATEGORIES, MATCHING = [PLAYLIST, ARTIST, SONGS, SEARCH, ALBUM, KEYS, HISTORY], 0xAA             # the first four are put there by us; the stick has ARTIST, ALBUM, TRACK, KEY, PLAYLIST, HISTORY, SEARCH
H_NOTE, FOLDER, KEY, PERSON, USB, TICK, RATING = 0x2F, 0x35, 0x0F, 0x07, 0x54, 0x5E, 0x3B
TITLES = ["Glass Harbour", "Midnight Drive", "Night Bus", "Slow Burner With A Rather Long Title"]
ON_STICK = {"Glass Harbour": ("134.0", "8A"), "Midnight Drive": ("128.0", "F#m"), "Night Bus": ("140.0", "12B"), "Slow Burner With A Rather Long Title": ("122.0", "Eb")}
LENGTH = {"Glass Harbour": "02:52", "Midnight Drive": "03:01", "Night Bus": "02:45", "Slow Burner With A Rather Long Title": "02:54"}
STICK, WAVEFORM, TAG_LIST, INFO, MENU, BACK = (27, 26), (173, 26), (397, 26), (624, 26), (770, 26), (37, 74)
OPEN_INFO = 630, 26                                     # on the playing screen
HELD = 1000                                             # ms on MENU: the original's menu of a list


def line(r):
    return 420, 139 + 39 * (r - 1)


def category(n):
    return 38, 117 + 42.5 * CATEGORIES.index(n)


@pytest.fixture(scope="module")
def look(built):
    return Layout(os.path.join(built, "ui.blob"), 1)


@pytest.fixture(scope="module")
def lists(player, tmp_path_factory):
    image = str(tmp_path_factory.mktemp("stick") / "cover.img")
    coverstick.make(image)
    player.change_stick(image)
    yield player
    os.remove(image)


@pytest.fixture
def browse(lists):
    """the first level of the stick, on our screen"""
    def there():
        if lists.u32(MODEW) == 2 and name(lists) == "USB" and lists.u32(TOTAL) >= 7:
            return True
        lists.touch(*STICK, 150)
        time.sleep(1)
    if lists.u32(MODEW) == 1 and lists.u32(lists.u32(PAGE)):
        lists.touch(*PERFORM)
        time.sleep(1)
    lists.wait(there, "the stick's first level", 20)
    yield lists
    if lists.u32(KEYBOARD) == 1:
        lists.touch(51, 262)
        time.sleep(1)
    for _ in range(5):
        if lists.u32(MODEW) == 1:
            break
        lists.touch(*WAVEFORM)                              # from TAG LIST it leads to BROWSE first
        time.sleep(1)
    assert lists.alive()


def text(player, r, c=0):
    return player.bytes(CELL + 0x110C * c + 0x220 * r + 2, 220).decode("utf-16-le", "replace").split("\0")[0]


def name(player):
    return text(player, 0).strip("\u3010\u3011")


def cursor(player):
    """the line of the whole list it is on, from 0"""
    r = player.chosen()
    return player.u32(TOP) + r[0] - 1 if len(r) == 1 else None


def shows(player, *parts, timeout=5):
    """does all of this come to be on the display? A part: rows, columns, how it has to look"""
    seen = {}

    def there():
        s = player.screen()
        seen["wrong"] = [(i, int((s[y, x] != want).sum())) for i, (y, x, want) in enumerate(parts) if not np.array_equal(s[y, x], want)]
        return not seen["wrong"]
    t = time.time()
    while time.time() - t < timeout:
        if there():
            return True
        time.sleep(.1)
    raise AssertionError(f"part, wrong pixels: {seen['wrong']}")


def first_level(player):
    """this player's stick, from any list"""
    def there():
        if player.u32(MODEW) == 2 and name(player) == "USB" and player.u32(TOTAL) >= 5 and player.chosen():
            return True
        player.touch(*STICK, 150)
        time.sleep(1.5)
    player.wait(there, "the stick's first level", 30)


def hour(key):
    """8A, F#m .. as (its place on the wheel, its letter)"""
    if key[-1] in "AB" and key[:-1].isdigit():
        return int(key[:-1]), key[-1]
    minor, name = key.endswith("m"), key.rstrip("m")
    at = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"].index(name) + 3 * minor
    return (at * 7 + 7) % 12 + 1, "A" if minor else "B"


def goes(player, r, key=None):
    """does the key of line r go with the loaded track's? By the rule, if that one is known. Else its picture says it, or what the task that reads the lists has"""
    if key and player.title() in ON_STICK and not player.u32(MASTER):
        (a, major), (b, other) = hour(ON_STICK[player.title()][1]), hour(key)
        return a == b or (major == other and (a - b) % 12 in (1, 11))
    if player.u32(KIND) == 4 and text(player, 0, 1).strip("\u3010\u3011") in ("BPM", "KEY"):
        return player.u16(CELL + 0x110C + 0x220 * r - 0x14) == 0x34
    o = player.u32(0x0B2158C8)
    table = 0x178D4 if player.u32(MODEW) == 3 else 0x12498 + 0x9B8 * player.u32(o + 4)
    return player.bytes(o + table + 4 + 276 * (r - 1) + 0x11, 1) != b"\0"


def played(player, r):
    return player.u32(CELL + 0x220 * r - 0x18) == 3


def tracks(player, look, chosen, loaded=None, titles=TITLES, key=lambda k: k, tagged=(), wide=None, short=False, time=False):
    """a list of tracks as it has to look, but for the covers: see test_covers(). wide: what else stands beside a title; short: the panel is beside it; time: with that column"""
    out, loaded = [], loaded or next((text(player, r) for r in range(1, 8) if player.u32(CELL + 0x220 * r - 0x18) == 2), None)
    for r in range(1, 8):
        t = titles[r - 1] if r <= len(titles) else ""
        bpm, k = ON_STICK[t] if t and not short else (None, "")
        y, x, want = look.list_line(r, t, TICK if t in tagged else H_NOTE, r == chosen, t == loaded, bpm=bpm, key=key(k), goes=bool(t) and not short and goes(player, r, k), played=bool(t) and played(player, r),
                                  wide=wide(t) if wide and t else None, short=short, time=LENGTH[t] if time and t else None)
        out.append((y, slice(x.start + 40, x.stop), want[:, 40:]))
    return out


def open_tracks(player):
    player.touch(*category(SONGS), 150)
    player.wait(lambda: name(player) == "TRACK" and player.u32(TOTAL) == 4 and player.chosen(), "the tracks", 6)
    time.sleep(.5)


def no_panel(player):
    """INFO stays on from one list to the next, until it is touched again"""
    if player.u32(KIND) in (6, 7):
        player.touch(*INFO)
        player.wait(lambda: player.u32(KIND) not in (6, 7), "no panel", 4)
        time.sleep(.5)


def drag(player, *points, ms=60):
    """a finger along these places"""
    def at(x, y):
        return [{"type": "abs", "data": {"axis": a, "value": round(v * 32767 / m)}} for a, v, m in (("x", x, 799), ("y", y, 479))]
    q = player.d.Qmp()
    try:
        q("input-send-event", events=at(*points[0]) + [{"type": "btn", "data": {"down": True, "button": "left"}}])
        for p in points:
            q("input-send-event", events=at(*p))
            time.sleep(ms / 1000)
        time.sleep(.3)
    finally:
        q("input-send-event", events=[{"type": "btn", "data": {"down": False, "button": "left"}}])
        q.close()


def turn(player, n):
    for _ in range(abs(n)):
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:%d:0:rot" % (1 if n > 0 else 255), ("127.0.0.1", player.d.KEYPORT))
        time.sleep(.15)


def test_the_first_level(browse, look):
    """the categories are the list then, and what is in the one the cursor is on is seen beside them"""
    turn(browse, -10)
    browse.wait(lambda: cursor(browse) == 0, "the first category", 5)
    assert [browse.u16(CELL + 0x220 * r - 0x14) for r in range(1, 8)] == CATEGORIES         # the firmware's own list is in this order: so the selector is too
    turn(browse, 1)
    browse.wait(lambda: cursor(browse) == 1 and "Test Artist One" in [text(browse, r, 1) for r in range(1, 4)], "ARTIST", 5)
    artists = [text(browse, r, 1) for r in range(1, 4)]
    assert set(artists) == {"Test Artist One", *coverstick.ARTIST.values()}
    shows(browse, look.categories(CATEGORIES, ARTIST, True), look.list_title("USB", USB), look.list_head("Artist"), look.list_bar(0, 0),
          *[look.list_line(r, written(artists[r - 1]) if r < 4 else "", PERSON, tracks=False, dim=True) for r in range(1, 8)])
    s = browse.screen()
    m = look.still()
    m[56:394, :] = False                                    # the lists' own part
    m[56:96, :80] = m[56:96, 791:] = True
    assert not (s != look.background)[m].any()
    assert lamp(s, look, "browsing") and not lamp(s, look, "tag list")


def test_a_list_of_tracks(browse, look):
    open_tracks(browse)
    shows(browse, look.categories(CATEGORIES, SONGS), look.list_title("TRACK", SONGS), look.list_head("Track   1 / 4", "bpm"), *tracks(browse, look, 1))
    turn(browse, 1)
    shows(browse, look.list_head("Track   2 / 4", "bpm"), *tracks(browse, look, 2))


def test_covers(browse, look):
    if "sh7724.jpu-tables" not in browse.monitor("info mtree"):
        pytest.skip("this emulator does not decode covers (see tools/emulator-covers.patch)")
    open_tracks(browse)

    def there():
        s = browse.screen()
        return [has_cover(s[120 + 39 * i:158 + 39 * i, 72:110], t, (38, 38), (0, 0, 109, 116)) for i, t in enumerate(TITLES) if t in coverstick.COVER] == [True] * 3
    browse.wait(there, "the covers", 6)
    s = browse.screen()
    assert len(np.unique(s[200:234, 74:108])) < 20          # the one without: a note on a plain square
    assert not any(s[158 + 39 * i, 72:110].any() for i, t in enumerate(TITLES) if t in coverstick.COVER)        # nothing is left of what was there before


def test_a_finger_chooses_and_then_loads(browse, look):
    """and the line of the loaded track is green"""
    open_tracks(browse)
    browse.touch(*line(3), 120)
    browse.wait(lambda: cursor(browse) == 2, "the third line", 3)
    time.sleep(.6)
    assert browse.u32(MODEW) == 2, "one touch is not to load a track"
    old = browse.u32(TRACK)
    browse.touch(*line(3), 120)
    browse.wait(lambda: browse.u32(MODEW) == 1 and browse.u32(TRACK) not in (0, old) and browse.title() == TITLES[2], "the track", 8)
    browse.wait(lambda: 0 < browse.u32(LENMS) < 6000000 and browse.u32(POSMS) > 0, "it to play", 8)
    browse.touch(*BROWSE)
    browse.wait(lambda: browse.u32(MODEW) == 2, "the list again", 4)
    time.sleep(1.5)                                         # which keys go with this one is worked out anew
    shows(browse, *tracks(browse, look, 3, loaded=TITLES[2]))


def test_tracks_played_already(browse, look):
    """green, but softer than the loaded one, and tracks like the others. The firmware needs half a minute for that: here it is told so,
    in the two places its list is copied from"""
    open_tracks(browse)
    r = next(r for r in (1, 2, 3) if browse.u32(CELL + 0x220 * r - 0x18) != 2 and r != 1)
    for at in (0x0DA71884, 0x0DA74C60):
        browse.d.write(at + 0x220 * r - 0x18, (3).to_bytes(4, "little"))
        browse.d.write(at + 0x220 * r - 0x14, b"\x60\0")
    browse.wait(lambda: played(browse, r), "it to be played", 3)
    shows(browse, *tracks(browse, look, 1))
    marks = look.geometry()[4]                              # what the firmware itself takes for a track: the list at 0x092BBB42
    assert {marks[n][0] < 32 + 3 for n in (4, 0x5A, 0x5D, 0x5B, 0x5C, 0x0C, 0x2F, 0x60, 0x31, 0x61, 0x65, 0x66, 0x68, 0x69, 0x6B, 0x6C, 0x6E, 0x6F)} == {True}


def test_a_track_key_over_a_list(browse, look):
    """the firmware then opens the list that one is in, and says in another way where it is: BPM and key are there as ever"""
    open_tracks(browse)
    old = browse.u32(TRACK)
    browse.key("0x12:0x02")
    browse.wait(lambda: browse.u32(TRACK) not in (0, old) and browse.u32(MODEW) == 2, "another track", 8)
    time.sleep(1.5)
    n, at = browse.u32(TOTAL), next(r for r in range(1, 5) if browse.u32(CELL + 0x220 * r - 0x18) == 2)      # its album, or the list it was loaded from
    shows(browse, look.list_head(f"Track   {cursor(browse) + 1} / {n}", "bpm"), *tracks(browse, look, cursor(browse) + 1, titles=[text(browse, r) for r in range(1, n + 1)]))
    assert cursor(browse) + 1 == at


def test_sorted_by_bpm_and_key(browse, look, layout):
    """the three lines, held, open the window; a touch on them or beside it closes it, one in it chooses. Keys are written as set"""
    open_tracks(browse)
    for close in (MENU, line(2)):
        browse.touch(*MENU, HELD)
        browse.wait(lambda: browse.u32(POPUP) & 8, "the window", 4)
        time.sleep(.5)
        assert (browse.screen()[121:157, 445:453] == look.geometry()[3]["lit"]).all()
        browse.touch(close[0] if close == MENU else 200, close[1], 150)
        browse.wait(lambda: not browse.u32(POPUP) & 8, "no window", 4)
        time.sleep(.5)
        shows(browse, *tracks(browse, look, 1))
    for by, column, order in (("BPM", "BPM", lambda t: float(ON_STICK[t][0])), ("KEY", "Key", None)):
        browse.touch(*MENU, HELD)
        browse.wait(lambda: browse.u32(POPUP) & 8, "the window", 4)
        time.sleep(.5)
        r = next(r for r in range(1, 8) if text(browse, r, 1).strip("\u3010\u3011") == by)
        browse.touch(600, line(r)[1], 150)
        browse.wait(lambda: not browse.u32(POPUP) & 8 and text(browse, 0, 1).strip("\u3010\u3011") == by, f"by {by}", 6)
        time.sleep(.8)
        titles = [text(browse, r) for r in range(1, 5)]
        assert sorted(titles) == TITLES and (not order or titles == sorted(TITLES, key=order))
        at = cursor(browse) + 1
        shows(browse, look.list_head(f"Track   {at} / 4", "bpm", by=column), *tracks(browse, look, at, titles=titles))
    from test_wave import choose
    choose(browse, layout, 2, "key")                        # 8A
    time.sleep(.5)
    shows(browse, *tracks(browse, look, at, titles=titles, key=lambda k: {"F#m": "11A", "Eb": "5B"}.get(k, k)))
    choose(browse, layout, 0, "key")


def sort_by(player, what):
    player.touch(*MENU, HELD)
    player.wait(lambda: player.u32(POPUP) & 8, "the window", 4)
    time.sleep(.5)
    r = next(r for r in range(1, 8) if text(player, r, 1).strip("\u3010\u3011") == what)
    player.touch(600, line(r)[1], 150)
    player.wait(lambda: not player.u32(POPUP) & 8, f"by {what}", 6)
    time.sleep(.8)


def test_sorted_by_artist(browse, look):
    """the artist between title and BPM"""
    open_tracks(browse)
    try:
        sort_by(browse, "ARTIST")
        titles = [text(browse, r) for r in range(1, 5)]
        artist = {t: written(text(browse, r, 1)) for r, t in enumerate(titles, 1)}
        assert sorted(titles) == TITLES and all(artist.values())
        at = cursor(browse) + 1
        shows(browse, look.list_head(f"Track   {at} / 4", "all", names=("Artist", "BPM", "Key"), by="Artist"), *tracks(browse, look, at, titles=titles, wide=artist.get))
    finally:
        sort_by(browse, "DEFAULT")


def test_artist_and_time(browse, look, layout):
    """two more columns, if they are wanted: a choice on our page of settings"""
    from test_wave import choose
    open_tracks(browse)
    sort_by(browse, "ARTIST")
    artist = {text(browse, r): written(text(browse, r, 1)) for r in range(1, 5)}
    sort_by(browse, "DEFAULT")
    try:
        choose(browse, layout, 1, "times")
        at = cursor(browse) + 1
        shows(browse, look.list_head(f"Track   {at} / 4", "bpm", time=True), *tracks(browse, look, at, time=True))
        choose(browse, layout, 1, "artists")
        shows(browse, look.list_head(f"Track   {at} / 4", "all", names=("Artist", "BPM", "Key"), time=True), *tracks(browse, look, at, wide=artist.get, time=True))
        turn(browse, 1 if at < 4 else -1)
        at = cursor(browse) + 1
        shows(browse, *tracks(browse, look, at, wide=artist.get, time=True))
        for by, column in (("BPM", "BPM"), ("ARTIST", "Artist")):               # then the firmware has some of it as well
            sort_by(browse, by)
            at, titles = cursor(browse) + 1, [text(browse, r) for r in range(1, 5)]
            shows(browse, look.list_head(f"Track   {at} / 4", "all", names=("Artist", "BPM", "Key"), by=column, time=True), *tracks(browse, look, at, titles=titles, wide=artist.get, time=True))
        choose(browse, layout, 0, "times")
        shows(browse, *tracks(browse, look, at, titles=titles, wide=artist.get))
    finally:
        sort_by(browse, "DEFAULT")
        choose(browse, layout, 0, "times")
        choose(browse, layout, 0, "artists")


@pytest.mark.parametrize("close", [INFO, BACK], ids=["info", "back"])
def test_info_where_no_track_is_chosen(browse, look, close):
    """on a category or a playlist INFO is that of the loaded track, and leads back to the same line; the playing screen on the way is not seen"""
    assert browse.u32(LENMS)
    turn(browse, 2 - cursor(browse))
    time.sleep(.6)
    was, seen = (name(browse), cursor(browse)), []

    def goes_to(mode, spot):
        browse.touch(*spot, 100)
        t = time.time()
        while time.time() - t < 6:
            s = browse.screen()
            seen.append((s[look.wave[1]:look.wave[3], PLAYHEAD - 1:PLAYHEAD + 1] == 0xFFFF).all())        # the playhead
            if browse.u32(MODEW) == mode and time.time() - t > 1:
                return
        pytest.fail(f"not {mode}: {browse.u32(MODEW)}")
    goes_to(4, INFO)
    browse.wait(lambda: browse.u32(KIND) == 8 and text(browse, 1) in TITLES, "INFO of the loaded track", 4)
    time.sleep(.5)
    assert lamp(browse.screen(), look, "info")
    goes_to(2, close)
    browse.wait(lambda: (name(browse), cursor(browse)) == was, "the list as it was", 4)
    time.sleep(.5)
    assert not any(seen) and len(seen) > 8 and not lamp(browse.screen(), look, "info")
    if close == INFO:                                       # a list of playlists; and the second time as the first
        browse.touch(*category(PLAYLIST), 150)
        browse.wait(lambda: name(browse) == "PLAYLIST", "the playlists", 5)
        time.sleep(.6)
        goes_to(4, INFO)
        goes_to(2, INFO)
        browse.wait(lambda: name(browse) == "PLAYLIST", "the playlists again", 4)
        assert not any(seen)


def test_more_about_a_track(browse, look):
    """INFO: a panel about the chosen track, over the columns. It goes along with the cursor, and a finger on it does nothing"""
    open_tracks(browse)
    for close in (INFO, BACK):
        browse.touch(*INFO, 150)
        browse.wait(lambda: browse.u32(KIND) == 6, "the panel", 4)
        for at in (0, 1, 3):
            turn(browse, at - cursor(browse))
            browse.wait(lambda: cursor(browse) == at, "the line", 3)
            time.sleep(.6)
            t = TITLES[at]
            number, told = [browse.u16(CELL + 0x110C + 0x220 * r - 0x14) for r in range(1, 8)], [text(browse, r, 1) for r in range(1, 8)]
            assert told[0] == coverstick.ARTIST.get(t, told[0]) and told[2:4] == [ON_STICK[t][0] + " bpm", ON_STICK[t][1]] and number[3] in (0x0F, 0x34)
            parts = [look.list_head(f"Track   {at + 1} / 4", "info"), *tracks(browse, look, at + 1, short=True)] if at < 3 else []      # the last one's name moves
            shows(browse, *parts, *[look.info_row(r, written(told[r - 1]), number[r - 1]) for r in range(1, 8)])
        assert lamp(browse.screen(), look, "info")
        browse.touch(600, line(1)[1], 150)
        time.sleep(1)
        assert cursor(browse) == 3 and browse.u32(MODEW) == 2
        browse.touch(*close, 150)
        browse.wait(lambda: browse.u32(KIND) != 6, "no panel", 4)
        time.sleep(.6)
        assert not lamp(browse.screen(), look, "info")
        if close == INFO:
            turn(browse, -3)
            shows(browse, look.list_head("Track   1 / 4", "bpm"), *tracks(browse, look, 1))


@pytest.fixture
def card(browse):
    """INFO of the loaded track, opened from the playing screen"""
    if browse.title() != "Midnight Drive":
        open_tracks(browse)
        turn(browse, 1 - cursor(browse))
        browse.wait(lambda: cursor(browse) == 1, "its line", 3)
        browse.key("0x11:0x01")
        browse.wait(lambda: browse.title() == "Midnight Drive", "the track", 10)
        time.sleep(1)
    for _ in range(5):
        if browse.u32(MODEW) == 1:
            break
        browse.touch(*WAVEFORM)
        time.sleep(1)
    open_card(browse)
    return browse


def open_card(player):
    player.touch(*OPEN_INFO, 150)
    player.wait(lambda: player.u32(MODEW) == 4 and text(player, 1), "INFO", 5)
    time.sleep(.6)


def card_lines(player, look, stars=False):
    """its seven lines, as they have to look with what the firmware has there"""
    at = [CELL + 0x220 * r for r in range(1, 8)]
    return [look.list_line(r, written(text(player, r)), player.u16(t - 0x14), bool(player.u32(t - 0x1C) & 8), card=True, stars=stars and bool(player.u32(t - 0x1C) & 0x80))
            for r, t in enumerate(at, 1)]


def cover_there(player):
    """the picture the firmware has for it, without its frame"""
    if player.u32(CELL - 0x0C) != 1:
        return None
    return np.frombuffer(player.bytes(player.u32(CELL - 4), 2 * 113 * 121), "<u2").reshape(121, 113)[2:119, 2:111]


def large_cover(player, look, title):
    """the large one of the stick is there. Its colours nearly: another decoder than ours has made them here"""
    y, x, box = look.info_art(None)
    from PIL import Image
    import io
    want = Image.open(io.BytesIO(coverstick.jpeg(coverstick.cover(coverstick.COVER[title], 240)))).convert("RGB")
    top, left = (box.shape[0] - 234) // 2, box.shape[1] - 218 - 8
    want = np.asarray(want.resize((218, 234), Image.BILINEAR), int)

    def there():
        s = player.screen()[y, x][top:top + 234, left:left + 218].astype(int)
        rgb = np.dstack([(s >> 11) * 255 // 31, (s >> 5 & 63) * 255 // 63, (s & 31) * 255 // 31])
        return np.abs(rgb - want).mean() < 6
    player.wait(there, "the large cover", 6)


def test_all_about_the_loaded_track(card, look):
    assert [text(card, r) for r in range(1, 7)] == ["Midnight Drive", "Test Artist One", "Lab Tests", "03:01", "128.0 bpm", "F#m"]
    shows(card, look.list_title("USB@PLAYER1", USB), look.info_head(text(card, 0, 1)), *card_lines(card, look), look.list_bar(0, 10), look.categories(CATEGORIES))
    large_cover(card, look, "Midnight Drive")
    s = card.screen()
    assert lamp(s, look, "info") and not lamp(s, look, "browsing") and not lamp(s, look, "tag list")
    if "sh7724.jpu-tables" in card.monitor("info mtree"):
        assert cover_there(card) is not None
    turn(card, 12)                                          # more than there are: one may get lost
    card.wait(lambda: card.u32(TOP) == 3, "its end", 5)
    time.sleep(.5)
    shows(card, *card_lines(card, look), look.list_bar(3, 10))
    large_cover(card, look, "Midnight Drive")
    marks, seen, t = look.geometry()[4], set(), time.time()             # while it moves the firmware gives some lines another picture for a moment, the stars above all
    for step in (-12, 12):
        turn(card, step)
        while time.time() - t < 2:
            seen |= {card.u16(CELL + 0x220 * r - 0x14) & 0xFF for r in range(1, 8) if text(card, r)}
        t = time.time()
    assert all(marks[n][0] < 32 + 30 for n in seen) and marks[RATING][0] == marks[0x0A][0]


def test_without_a_large_cover(start, look, tmp_path):
    """rekordbox may not have written one, or the stick was pulled out while it did: then what the firmware has is there, as large"""
    from pyfatfs.PyFatFS import PyFatFS
    image = str(tmp_path / "small.img")
    coverstick.make(image)
    files, name = PyFatFS(image, offset=63 * 512), "/PIONEER/Artwork/00001/a%d_m.jpg"
    whole = files.readbytes(name % 1)
    for i in (1, 2):
        files.remove(name % i)
    files.writebytes(name % 1, whole[:len(whole) // 2])
    files.close()
    player = start()
    player.change_stick(image)
    for title in ("Glass Harbour", "Midnight Drive"):
        assert player.title() == title
        open_card(player)
        assert cover_there(player) is not None
        shows(player, look.info_art(cover_there(player)))
        player.touch(*INFO)
        player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 4)
        player.next_track()
    open_card(player)
    if player.title() in coverstick.COVER:
        large_cover(player, look, player.title())
    assert player.mistakes()[0] == 0


@pytest.mark.parametrize("how", ["info", "back", "key"])
def test_it_closes(card, how):
    """on the original only INFO does that, and BACK nothing"""
    for _ in range(2):
        card.touch(*(INFO if how == "info" else BACK), 400) if how != "key" else card.key("0x13:0x04")
        card.wait(lambda: card.u32(MODEW) == 1, "the playing screen", 4)
        time.sleep(1)
        assert card.u32(MODEW) == 1
        open_card(card)


def test_a_finger_on_it(card, look):
    """the first touch chooses, the second opens, as a push of the selector does"""
    card.touch(*line(2), 120)
    card.wait(lambda: cursor(card) == 1, "the artist's line", 3)
    time.sleep(1)
    card.touch(660, 260, 120)                               # the cover is no line
    time.sleep(.8)
    assert card.u32(MODEW) == 4 and cursor(card) == 1
    card.touch(*line(2), 120)
    card.wait(lambda: card.u32(MODEW) == 2 and name(card) == "Test Artist One", "the artist's albums", 5)
    time.sleep(.6)
    shows(card, look.categories(CATEGORIES, ARTIST), look.list_title("Test Artist One", PERSON, above="ARTIST"))
    first_level(card)                                       # ARTIST is the firmware's first line now, PLAYLIST above it: the column begins with that one all the same
    time.sleep(.6)
    assert card.u32(TOP) == CATEGORIES.index(ARTIST) == 1
    shows(card, look.categories(CATEGORIES, ARTIST, True))
    for by, at in ((6, 7), (-4, 3)):                        # further down it goes with the cursor, and back
        turn(card, by)
        card.wait(lambda: cursor(card) == at, "the cursor there", 4)
        time.sleep(.6)
        seen = CATEGORIES if at < 7 else [*CATEGORIES, MATCHING][1:]
        shows(card, look.categories(seen, [*CATEGORIES, MATCHING][at], True))
    open_tracks(card)
    shows(card, look.categories(CATEGORIES, SONGS))


def test_the_stars(card, look):
    """the selector held changes them, as on the original. A finger does not get between"""
    def stars():
        return next(text(card, r) for r in range(1, 8) if card.u16(CELL + 0x220 * r - 0x14) in (0x0A, RATING))
    before = stars()
    turn(card, 6)
    card.wait(lambda: cursor(card) == 6, "the stars", 4)
    card.d.key("0x11:0x01:1500")
    card.wait(lambda: any(card.u32(CELL + 0x220 * r - 0x1C) & 0x80 for r in range(1, 8)), "a pencil", 5)
    time.sleep(1)
    turn(card, 3 if before.count("\u2605") < 3 else -3)
    card.wait(lambda: stars() != before, "other stars", 4)
    time.sleep(.6)
    now = stars()
    shows(card, *card_lines(card, look, True))
    card.touch(*line(2), 120)
    time.sleep(1)
    drag(card, line(6), line(3), line(1))
    time.sleep(1)
    assert stars() == now and cursor(card) == 6 and card.u32(MODEW) == 4
    card.key("0x11:0x01")
    card.wait(lambda: not card.u32(CELL + 0x220 * 7 - 0x1C) & 0x80, "done", 4)
    time.sleep(.6)
    assert stars() == now
    shows(card, *card_lines(card, look))


def test_a_long_list_follows_the_finger(browse, look):
    browse.touch(*category(KEYS), 150)
    browse.wait(lambda: name(browse) == "KEY" and browse.u32(TOTAL) > 7 and browse.chosen(), "the keys", 6)
    n = browse.u32(TOTAL)
    assert n == 24                                          # all there are, whatever the tracks have
    time.sleep(.6)
    shows(browse, look.list_bar(0, n), look.list_head(f"Key   1 / {n}"))
    drag(browse, *[(400, 380 - 10 * i) for i in range(13)])                     # up by 120 pixels: three lines
    browse.wait(lambda: browse.u32(TOP) == 3, "three lines further", 3)
    time.sleep(.4)
    shows(browse, look.list_bar(3, n), *[look.list_line(r, text(browse, r), KEY, r == 7, tracks=False) for r in range(1, 8)
                                          if browse.u16(CELL + 0x220 * r - 0x14) == KEY])
    drag(browse, *[(400, 200 + 10 * i) for i in range(9)])
    browse.wait(lambda: browse.u32(TOP) == 1, "two lines back", 3)
    browse.touch(785, 389, 200)                                                 # the bar: its end
    browse.wait(lambda: browse.u32(TOP) == n - 7, "the end", 3)
    drag(browse, *[(785, 390 - 27 * i) for i in range(11)])
    browse.wait(lambda: browse.u32(TOP) == 0, "the start", 3)


def test_letters_beyond_ascii_and_a_long_name(browse, look):
    """what does not fit is cut; chosen, it moves until its end was seen"""
    browse.touch(*category(ARTIST), 150)
    browse.wait(lambda: name(browse) == "ARTIST" and browse.chosen(), "the artists", 6)
    time.sleep(.5)
    names = {text(browse, r): r for r in range(1, browse.u32(TOTAL) + 1)}
    for s in ("Test Artist One", *coverstick.ARTIST.values()):                  # the long one is the last
        turn(browse, names[s] - browse.chosen()[0])
        browse.wait(lambda: browse.chosen() == [names[s]], s, 3)
        shows(browse, *[look.list_line(r, written(t), PERSON, t == s, tracks=False) for t, r in names.items() if t in ("Test Artist One", *coverstick.ARTIST.values())])
    start, end = (look.list_line(names[s], s, PERSON, True, tracks=False, rolled=k) for k in (None, True))
    assert not np.array_equal(start[2], end[2])
    shows(browse, end, timeout=20)
    shows(browse, start, timeout=8)
    shows(browse, end, timeout=20)


def test_a_category_from_anywhere(browse, look):
    """two levels down a finger on another category goes there; the buttons at the top too"""
    browse.touch(*category(ALBUM), 150)
    browse.wait(lambda: name(browse) == "ALBUM" and browse.chosen(), "the albums", 6)
    time.sleep(.5)
    browse.touch(*line(2), 120)                                                 # no track: one touch opens it
    browse.wait(lambda: name(browse) == "Second Lab" and browse.chosen(), "the album", 4)
    shows(browse, look.list_title("Second Lab", 2, above="ALBUM"), look.categories(CATEGORIES, ALBUM))
    for spot, what in ((category(KEYS), "KEY"), (category(PLAYLIST), "PLAYLIST"), (category(SONGS), "TRACK")):
        browse.touch(*spot, 150)
        browse.wait(lambda: name(browse) == what, what, 5)
        time.sleep(.6)
    browse.touch(*BACK, 150)
    browse.wait(lambda: name(browse) == "USB", "the first level", 4)
    assert cursor(browse) == CATEGORIES.index(SONGS)


BY_BPM = sorted(TITLES, key=lambda t: float(ON_STICK[t][0]))


def sorted_by_finger(browse, look, x):
    """a touch on a column's name. Did that open the original's window? It is never seen"""
    browse.touch(x, 108, 120)
    t, opened = time.time(), False
    while time.time() - t < 2.5:
        s, opened = browse.screen(), opened or bool(browse.bytes(POPUP, 1)[0] & 8)
        for r in (0, 1):
            y, over, picture = look.window_line(r, *(("SORT",) if not r else ("DEFAULT",)))
            assert not np.array_equal(s[y, over], picture), "the window is seen"
    assert not browse.bytes(POPUP, 1)[0] & 8
    return opened


def test_a_finger_on_a_columns_name(browse, look):
    """the list is sorted by it, and touched again it is as it was: all tracks by their names. The original's window for that is used and never seen"""
    open_tracks(browse)
    no_panel(browse)
    orders = {}
    for x, by in ((110, None), (650, "BPM"), (740, "Key"), (740, None), (740, "Key"), (650, "BPM"), (650, None), (740, "Key"), (110, "Track"), (110, None)):
        assert sorted_by_finger(browse, look, x) == (x != 110 or len(orders) > 1)          # at first there is nothing to do
        titles, at = [text(browse, r) for r in range(1, 5)], cursor(browse)
        assert sorted(titles) == sorted(TITLES) and orders.setdefault(by, titles) == titles
        shows(browse, look.list_head(f"Track   {at + 1} / 4", "bpm", by=by or "Track"), *tracks(browse, look, at + 1, titles=titles))
    assert orders[None] == orders["Track"] == TITLES and orders["BPM"] == BY_BPM != orders["Key"]


def test_a_finger_on_a_columns_name_in_a_playlist(browse, look):
    """it has an order of its own, no name is blue then. And its menu has a line for the window"""
    browse.touch(*category(PLAYLIST), 150)
    browse.wait(lambda: name(browse) == "PLAYLIST" and browse.chosen(), "the playlists", 6)
    time.sleep(.5)
    browse.touch(*line(1), 120)
    browse.wait(lambda: name(browse) != "PLAYLIST" and browse.u32(KIND) == 3 and browse.chosen(), "one of them", 5)
    time.sleep(.5)
    for x, by in ((None, None), (110, "Track"), (110, None), (650, "BPM"), (740, "Key"), (110, "Track"), (650, "BPM"), (650, None)):
        assert not x or sorted_by_finger(browse, look, x)
        titles = [text(browse, r) for r in range(1, 5)]
        assert bool(text(browse, 0, 1)) == bool(by) and (titles == BY_BPM if by == "BPM" else by == "Key" or titles == TITLES)
        shows(browse, look.list_head(f"Track   {cursor(browse) + 1} / 4", "bpm", by=by))


def test_no_order_where_there_is_none(browse):
    """names have no such columns; the tag list has them, and no window for it that we would use"""
    browse.touch(*category(ALBUM), 150)
    browse.wait(lambda: name(browse) == "ALBUM" and browse.chosen(), "the albums", 6)
    for x in (650, 740):
        browse.touch(x, 108, 120)
        time.sleep(.8)
        assert not browse.bytes(POPUP, 1)[0] & 8 and name(browse) == "ALBUM"
    browse.touch(*line(1), 120)
    browse.wait(lambda: name(browse) == "Lab Tests" and browse.chosen(), "the album", 4)       # and a finger counts as before


def test_keys_that_go_without_a_master(browse, look):
    """the firmware compares with the tempo master's key only, and a player alone may never have been one: then we say it"""
    open_tracks(browse)
    no_panel(browse)
    if not any(browse.u32(CELL + 0x220 * r - 0x18) == 2 for r in range(1, 5)):          # none of these is loaded
        browse.key("0x11:0x01")
        browse.wait(lambda: browse.u32(MODEW) == 1 and browse.title() in TITLES, "a track", 10)
        browse.touch(*BROWSE)
        browse.wait(lambda: browse.u32(MODEW) == 2 and browse.u32(TOTAL) == 4, "the list again", 6)
        time.sleep(1)
    o = browse.u32(0x0B2158C8)
    table, want = o + 0x12498 + 0x9B8 * browse.u32(o + 4), [goes(browse, r, ON_STICK[t][1]) for r, t in enumerate(TITLES, 1)]
    assert True in want
    for r in range(1, 5):
        browse.d.write(table + 4 + 276 * (r - 1) + 0x11, bytes(1))
    time.sleep(1)
    turn(browse, 1)
    browse.wait(lambda: cursor(browse) is not None, "the cursor", 3)
    time.sleep(.5)
    at = cursor(browse)
    assert not any(goes(browse, r) for r in range(1, 5))
    parts = [look.list_line(r, t, H_NOTE, r == at + 1, browse.u32(CELL + 0x220 * r - 0x18) == 2, bpm=ON_STICK[t][0], key=ON_STICK[t][1], goes=want[r - 1], played=played(browse, r))
             for r, t in enumerate(TITLES, 1)]
    shows(browse, *[(y, slice(x.start + 40, x.stop), p[:, 40:]) for y, x, p in parts])


def test_tag_list(browse, look):
    open_tracks(browse)
    turn(browse, 1)
    browse.key("0x13:0x08")                                                     # TAG TRACK
    browse.wait(lambda: browse.u16(CELL + 0x440 - 0x14) != H_NOTE, "a mark", 4)
    browse.touch(*TAG_LIST, 150)
    browse.wait(lambda: browse.u32(MODEW) == 3 and browse.u32(TOTAL) == 1 and text(browse, 1) == TITLES[1], "the tag list", 5)
    time.sleep(.5)
    shows(browse, look.list_title("TAG LIST", TICK), look.categories(CATEGORIES), look.list_head("Track   1 / 1", "bpm", sorts=False), *tracks(browse, look, 1, titles=TITLES[1:2]))
    s = browse.screen()
    assert lamp(s, look, "tag list") and not lamp(s, look, "browsing")
    browse.d.key("0x13:0x08:1600")                                              # held, it takes the track out
    browse.wait(lambda: browse.u32(TOTAL) == 0, "an empty list", 5)
    browse.touch(*category(SONGS), 150)
    browse.wait(lambda: browse.u32(MODEW) == 2 and name(browse) == "TRACK", "the tracks", 5)


def test_the_page_over_a_list(browse, look):
    open_tracks(browse)
    before = browse.screen()
    browse.shortcut()
    browse.wait(lambda: browse.u32(browse.u32(PAGE)) == 1, "the page", 3)
    time.sleep(.4)
    assert (browse.screen()[332:394] == look.tones["body"]).all()
    browse.touch(*line(6), 150)                                                 # under the page there is nothing to touch
    time.sleep(.8)
    assert cursor(browse) == 0
    browse.touch(*CLOSE, 150)
    browse.wait(lambda: browse.u32(browse.u32(PAGE)) == 0, "no page", 3)
    browse.wait(lambda: np.array_equal(browse.screen()[:394], before[:394]), "the list as it was", 3)


def test_the_pads_wait_under_a_list(browse, look):
    browse.touch(*WAVEFORM)
    browse.wait(lambda: browse.u32(MODEW) == 1, "the playing screen", 4)
    time.sleep(.5)
    browse.touch(*PERFORM)
    browse.wait(lambda: browse.u32(browse.u32(PAGE)) >= 3, "the pads", 3)
    browse.touch(*BROWSE)
    browse.wait(lambda: browse.u32(MODEW) == 2 and browse.u32(browse.u32(PAGE)) == 0, "the list", 4)
    time.sleep(.5)
    shows(browse, look.categories(CATEGORIES, CATEGORIES[cursor(browse)], True))
    browse.touch(*WAVEFORM)
    browse.wait(lambda: browse.u32(MODEW) == 1 and browse.u32(browse.u32(PAGE)) >= 3, "the pads again", 4)
    browse.touch(*PERFORM)
    browse.wait(lambda: browse.u32(browse.u32(PAGE)) == 0, "no pads", 3)


def test_a_finger_on_the_time(browse, look):
    """under a list as well"""
    for _ in range(2):
        was = lamp(browse.screen(), look, "time played")
        browse.touch(110, 440, 150)
        browse.wait(lambda: lamp(browse.screen(), look, "time played") != was, "the other time", 4)
        time.sleep(.5)


def test_search(browse, look):
    """what is found looks as in every list, five lines of it, always with the artist; the keyboard under it is the original's, and so is what it does"""
    def found(*titles, at):
        """these are the lines, from the first that is seen"""
        out = []
        for i in range(5):
            t = titles[i] if i < len(titles) else ""
            bpm, k = ON_STICK.get(t, ("", ""))
            r = next((r for r in range(1, 8) if text(browse, r) == t), 0) if t else 0
            y, x, want = look.list_line(i + 1, written(t), H_NOTE if t in ON_STICK else PERSON, t == at, bpm=bpm if t else None, key=k, goes=t in ON_STICK and goes(browse, r, k),
                                        wide=None if not t else "Test Artist One" if t in ON_STICK else "",
                                        loaded=bool(r) and browse.u32(CELL + 0x220 * r - 0x18) == 2, played=bool(r) and played(browse, r))
            out.append((y, slice(x.start + 40, x.stop), want[:, 40:]))
        return out

    def typed(keys, n):
        for x, y in keys:
            browse.touch(x, y, 150)
            time.sleep(.6)
        browse.wait(lambda: browse.u32(TOTAL) == n, f"{n} results", 5)
        time.sleep(.5)
    columns = "all", ("Artist", "BPM", "Key"), None, False, False            # no column sorts what was found
    N, I, G, H, A, CLEAR = (466, 438), (532, 350), (367, 394), (433, 394), (103, 394), (737, 394)
    browse.touch(*category(SEARCH), 150)
    browse.wait(lambda: browse.u32(KEYBOARD) == 1, "the keyboard", 6)
    time.sleep(1)
    shows(browse, look.categories(CATEGORIES[:5], SEARCH, rows=5), look.list_bar(0, 0, 5))
    keyboard = browse.screen()[325:]
    typed([N, I, G, H], 2)
    shows(browse, look.list_title("NIGH|", SEARCH), look.list_head("Results   1 / 2", *columns), look.list_bar(0, 2, 5), *found("Midnight Drive", "Night Bus", at="Midnight Drive"))
    assert np.array_equal(browse.screen()[325:], keyboard)
    turn(browse, 1)
    shows(browse, look.list_head("Results   2 / 2", *columns), *found("Midnight Drive", "Night Bus", at="Night Bus"))
    typed([CLEAR], 0)
    browse.touch(*A, 150)
    browse.wait(lambda: browse.u32(TOTAL) > 5, "many results", 5)
    time.sleep(.6)
    n = browse.u32(TOTAL)
    turn(browse, 5)                                                             # the sixth: the lines move by one
    browse.wait(lambda: cursor(browse) == 5, "the sixth line", 3)
    names = [text(browse, r) for r in range(1, min(n, 7) + 1)]
    first = browse.u32(TOP)
    shows(browse, look.list_bar(1, n, 5), look.list_head(f"Results   6 / {n}", *columns))
    assert names[5 - first] and not browse.u32(browse.u32(PAGE))
    browse.shortcut()                                                # there is no room for a page
    time.sleep(.8)
    assert not browse.u32(browse.u32(PAGE)) and browse.u32(KEYBOARD) == 1
    drag(browse, *[(400, 200 + 10 * i) for i in range(11)])                     # and back down with a finger
    browse.wait(lambda: cursor(browse) == 0, "the first line", 3)
    typed([CLEAR], 0)
    typed([N, I, G, H], 2)
    browse.touch(*line(2), 120)
    browse.wait(lambda: cursor(browse) == 1, "the second result", 3)
    time.sleep(.6)
    browse.touch(*line(2), 120)
    browse.wait(lambda: browse.u32(MODEW) == 1 and browse.title() == "Night Bus", "the track that was found", 8)
    browse.touch(*BROWSE)
    browse.wait(lambda: browse.u32(MODEW) == 2, "the list again", 4)


def test_out_of_a_search(browse, look, layout):
    """by a category, by BACK and by the buttons at the top"""
    for spot, there in ((category(PLAYLIST), lambda: browse.u32(MODEW) == 2 and browse.u32(KEYBOARD) != 1), (BACK, lambda: browse.u32(KEYBOARD) != 1), (WAVEFORM, lambda: browse.u32(MODEW) == 1)):
        browse.wait(lambda: browse.u32(MODEW) == 2, "a list", 4)
        browse.touch(*category(SEARCH), 150)
        browse.wait(lambda: browse.u32(KEYBOARD) == 1, "the keyboard", 6)
        time.sleep(1)
        browse.touch(*spot, 150)
        browse.wait(there, "to be out", 6)
        time.sleep(.8)
        if browse.u32(MODEW) == 2:                                              # all seven categories, where the keyboard was
            shows(browse, look.categories(CATEGORIES, PLAYLIST if spot != BACK else SEARCH, spot == BACK))
        else:
            browse.wait(lambda: np.array_equal(browse.screen()[477:], layout.background[477:]), "the playing screen down to its last row", 3)
            browse.touch(*BROWSE)


def test_a_stick_that_is_pulled_out(start, look):
    """in the middle of its list. The player goes on, and takes the next one"""
    player = start()
    player.key("0x13:0x04")
    first_level(player)
    for _ in range(2):
        player.touch(*category(SONGS), 150)
        player.wait(lambda: name(player) == "TRACK" and player.chosen(), "the tracks", 6)
        player.touch(785, 389, 200)
        player.d.unplug()
        time.sleep(1)
        for spot in (line(2), line(2), category(ALBUM), (785, 300), MENU, TAG_LIST):
            player.touch(*spot, 120)
            time.sleep(.3)
        time.sleep(4)
        assert player.alive()
        from conftest import STICK as IMAGE
        player.d.plug(IMAGE)
        time.sleep(4)

        first_level(player)
    assert player.alive()


def test_a_list_costs_little(start, tmp_path):
    """no waveform moves then, so a long name may cost what that does. The original's own costs 560,000, and goes on under ours"""
    import cost
    player, image = start(args=cost.args()), str(tmp_path / "cover.img")
    coverstick.make(image)
    player.change_stick(image)
    first_level(player)

    def measured(limit, uncached_limit):
        n, s = player.count("frames"), cost.span(4)
        n, (ours, uncached) = player.count("frames") - n, cost.ours(s)
        print(f"{n} pictures, {cost.work(s) / n:,.0f} instructions each; ours {ours / n:,.0f}, {uncached / n:,.0f} past the cache")
        assert n > 20 and cost.work(s) / n < 4_000_000 and ours / n < limit and uncached / n < uncached_limit
    open_tracks(player)
    time.sleep(1.5)
    measured(47_000, 1_200)
    player.touch(*category(ARTIST), 150)
    player.wait(lambda: name(player) == "ARTIST" and player.chosen(), "the artists", 6)
    line_of = lambda s: next(r for r in range(1, 8) if text(player, r) == s)
    turn(player, line_of("Test Artist One") - player.chosen()[0])
    time.sleep(1.5)
    measured(47_000, 1_200)
    turn(player, line_of(coverstick.ARTIST["Test Artist Three"]) - player.chosen()[0])
    time.sleep(2)
    measured(87_000, 1_600)
    player.touch(*WAVEFORM, 150)
    player.wait(lambda: player.u32(MODEW) == 1, "the playing screen", 5)
    player.next_track()
    open_card(player)
    time.sleep(1.5)
    measured(47_000, 1_200)
    first_level(player)
    player.touch(*category(SEARCH), 150)                              # a search, with the original's keyboard drawing as it always did
    player.wait(lambda: player.u32(KEYBOARD) == 1, "the keyboard", 6)
    time.sleep(1)
    player.touch(532, 350, 150)
    player.wait(lambda: player.u32(TOTAL), "results", 5)
    time.sleep(2)
    measured(47_000, 1_200)
