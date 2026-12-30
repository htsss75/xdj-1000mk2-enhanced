"""TRACK FILTER: the button on the right of a list's name and the page behind it. Which tracks are left is worked out here once more, from the stick's own database."""
import os
import struct
import sys
import time

import coverstick
import demostick
import pytest
from conftest import LENMS, MODEW, POSMS, TRACK
from layout import BROWSE, FUNNEL
from test_lists import (ARTIST, HELD, KEYS, MENU, PLAYLIST, POPUP, SONGS, TOP, TOTAL, browse, category, cursor, first_level, line, look, name, shows, text, turn)      # noqa: F401
from test_page import CLOSE, is_up

WANTED = 0x0DA76F68                                     # what the firmware's database was told
SETTINGS = "PIONEER/rekordbox/RBFLTR.DAT"              # and where that keeps it
OPEN = 8                                                # ui_page, while the page is up
ON, CHECK, BPM, RANGE, KEY, RATING, COLOUR, MASTER = (2, 0), 3, 4, 5, 6, 7, 8, (9, 0)      # the parts of the page
BIT = {"bpm": 16, "key": 8, "rating": 4, "colour": 2, "master": 1}
BUTTON = 750, 80
FIRST = "After The Ferry"                               # what change_stick() loads: 8A, and like all the made-up tracks it plays the file of another, at 128 BPM
PLAYBPM = 0x0E3413CC


def stock_of(image):
    """{title: (BPM, key, stars, colour)}, as the stick's database has it"""
    from pyfatfs.PyFatFS import PyFatFS
    fs = PyFatFS(image, offset=63 * 512, read_only=True)
    d = fs.readbytes("/PIONEER/rekordbox/export.pdb")
    fs.close()
    title, keys = coverstick.strings(d), {}
    for r in coverstick.rows(d, coverstick.KEYS):
        n = d[r + 8] >> 1
        keys[struct.unpack_from("<I", d, r)[0]] = d[r + 9:r + 8 + n].decode()
    return {title(r, 17): (struct.unpack_from("<I", d, r + 0x38)[0] / 100, keys[struct.unpack_from("<I", d, r + 0x20)[0]], d[r + 0x59], d[r + 0x58])
            for r in coverstick.rows(d, coverstick.TRACKS)}


@pytest.fixture(scope="module")
def image(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("stick") / "demo.img")
    demostick.make(path)
    yield path
    os.remove(path)


@pytest.fixture(scope="module")
def stock(image):
    return stock_of(image)


@pytest.fixture(scope="module")
def lists(player, stock, image):                        # what browse() of test_lists.py goes by
    player.change_stick(image, keep=True, first=FIRST)
    yield player


def wheel(n):
    """the firmware's number of a key, as it is written: 1 = 1A, 2 = 1B .. 24"""
    return f"{(n - 1) // 2 + 1}{'AB'[(n - 1) % 2]}"


def number(key):
    return 2 * int(key[:-1]) - (key[-1] == "A")


def relatives(n):
    """an hour less, an hour more, the other side"""
    return [wheel((n - 1 + d) % 24 + 1) for d in (-2, 2)] + [wheel((n - 1 ^ 1) + 1)]


def wanted(player):
    """what the firmware's database was told last: that memory is emptied with every other screen"""
    b = player.bytes(WANTED, 32)
    if b[18:20] != b"\0\0":
        player.told = told(b)
    return getattr(player, "told", told(bytes(32)))


def told(b):
    return dict(by={n for n, bit in BIT.items() if b[16] & bit}, bpm=int.from_bytes(b[18:20], "little"), spread=b[20], key=b[8], rating=b[21],
                colours=[i for i in range(1, 9) if b[30] >> i - 1 & 1])


def by_title(titles):
    """as the firmware does it: a space comes after the letters"""
    return sorted(titles, key=lambda t: t.lower().replace(" ", "~"))


def left(stock, w):
    """the tracks that are to be in the list"""
    out = []
    for title in by_title(stock):
        bpm, key, stars, colour = stock[title]
        if ("bpm" not in w["by"] or abs(bpm - w["bpm"]) <= w["bpm"] * w["spread"] / 100) and ("key" not in w["by"] or key in [wheel(w["key"]), *relatives(w["key"])]) \
                and ("rating" not in w["by"] or stars == w["rating"]) and ("colour" not in w["by"] or colour in w["colours"]):
            out.append(title)
    return out


def has(player, titles):
    """is that the list, as far as it is seen? The cursor stays on its track, so it can start further down"""
    top = player.u32(TOP)
    return player.u32(TOTAL) == len(titles) and [text(player, r) for r in range(1, 8)] == (titles[top:] + [""] * 7)[:7]


def on_page(player):
    return is_up(player) == OPEN


def part(look, which, value=0):                         # noqa: F811
    return look.filter_parts[which if isinstance(which, tuple) else (which, value)]


def touch(player, look, *which, ms=150):                # noqa: F811
    player.touch(*part(look, *which), ms)
    time.sleep(.3)


def agrees(player, look, stock, on=True, **values):     # noqa: F811
    """the firmware was told that, the list has the tracks for it, and the page shows both. What it was told"""
    player.wait(lambda: values.items() <= wanted(player).items(), f"{values}, not {wanted(player)}", 5)
    w = wanted(player)
    titles = left(stock, w) if on else by_title(stock)
    player.wait(lambda: has(player, titles), f"{len(titles)} tracks for {w}", 5)
    shows(player, look.filter_page(on, len(titles), w["bpm"], wheel(w["key"]), relatives(w["key"]), w["spread"], w["rating"], w["colours"], w["by"] - {"master"}, "master" in w["by"]))
    return w


def open_tracks(player):
    player.touch(*category(SONGS), 150)
    player.wait(lambda: name(player) == "TRACK" and player.u32(TOTAL) and player.chosen(), "the tracks", 6)
    time.sleep(.6)


def open_page(player, look):                            # noqa: F811
    player.touch(*BUTTON, 1000)
    player.wait(lambda: on_page(player), "the page", 4)
    x0, y0, x1, y1 = look.filter_fields[50][0]["box"]   # the BPM
    player.wait(lambda: (player.screen()[y0:y1, x0:x1] != look.filter[y0:y1, x0:x1]).any(), "what is kept", 6)
    time.sleep(.6)


def close_page(player):
    player.touch(*CLOSE, 150)
    player.wait(lambda: not is_up(player), "the list", 4)
    time.sleep(.4)


def lit(player, look, lamp):                            # noqa: F811
    from layout import LAMPS
    x, y, w, h, picture = look.filter_lamps[LAMPS[lamp]]
    return (player.screen()[y:y + h, x:x + w] == picture).all()


@pytest.fixture
def page(browse, look, stock):                          # noqa: F811
    """over the list of all tracks, with nothing chosen"""
    open_tracks(browse)
    open_page(browse, look)
    for name_, which in (("follows", MASTER), ("by bpm", (CHECK, 16)), ("by key", (CHECK, 8)), ("by rating", (CHECK, 4)), ("by colour", (CHECK, 2))):
        if lit(browse, look, name_):
            touch(browse, look, which)
    browse.wait(lambda: browse.u32(TOTAL) == len(stock), "all tracks", 6)
    yield browse
    if is_up(browse):
        close_page(browse)


def test_where_the_button_is(browse, look):             # noqa: F811
    """in lists of tracks, and nowhere else"""
    def none():
        s = browse.screen()
        return (s[62:100, FUNNEL:798] == s[62, 790]).all()
    assert none()
    for what, title in ((ARTIST, "ARTIST"), (PLAYLIST, "PLAYLIST"), (KEYS, "KEY")):
        browse.touch(*category(what), 150)
        browse.wait(lambda: name(browse) == title and browse.chosen(), title, 6)
        time.sleep(.6)
        assert none(), title
        browse.touch(*BUTTON, 150)                      # and there is nothing to be touched
        time.sleep(.6)
        assert name(browse) == title and not is_up(browse)
        first_level(browse)
    open_tracks(browse)
    shows(browse, look.filter_button(False), look.list_title("TRACK", SONGS))
    browse.touch(*MENU, HELD)
    browse.wait(lambda: browse.u32(POPUP) & 8, "the window", 4)
    browse.wait(none, "no button beside it", 3)
    browse.touch(*MENU, 150)
    browse.wait(lambda: not browse.u32(POPUP) & 8, "no window", 4)
    shows(browse, look.filter_button(False))


def test_a_touch_and_a_long_one(page, look, stock):     # noqa: F811
    """the first is on or off, the second opens the page. That is over the list, and three ways lead out of it"""
    touch(page, look, RATING, 4)
    agrees(page, look, stock, by={"rating"}, rating=4)
    few = left(stock, wanted(page))
    assert 0 < len(few) < len(stock)
    close_page(page)
    shows(page, look.filter_button(True))
    for on in (False, True, False, True):
        page.touch(*BUTTON, 150)
        page.wait(lambda: page.u32(TOTAL) == (len(few) if on else len(stock)), "the filter " + ("on" if on else "off"), 6)
        shows(page, look.filter_button(on))
        assert not is_up(page)
    for way in (lambda: page.key("0x13:0x04"), lambda: page.touch(*CLOSE), page.shortcut):
        open_page(page, look)
        page.wait(lambda: page.u32(TOTAL) == len(few), "the filter still on", 4)
        way()
        page.wait(lambda: not on_page(page), "the page gone", 4)
        assert name(page) == "TRACK" and page.u32(TOTAL) == len(few), "BACK is not to leave the list as well"
    page.shortcut()                                     # its page came instead: the third way
    page.wait(lambda: not is_up(page), "the list", 4)
    open_page(page, look)
    touch(page, look, ON)
    agrees(page, look, stock, on=False)
    touch(page, look, ON)
    agrees(page, look, stock)


def test_by_bpm(page, look, stock):                     # noqa: F811
    was = wanted(page)
    touch(page, look, CHECK, 16)
    w = agrees(page, look, stock, by={"bpm"})
    touch(page, look, BPM, 1)
    agrees(page, look, stock, bpm=w["bpm"] + 1, by={"bpm"})
    touch(page, look, BPM, 0)
    touch(page, look, BPM, 0)
    agrees(page, look, stock, bpm=w["bpm"] - 1)
    for _ in range(4):
        touch(page, look, RANGE, 0)
    few = left(stock, agrees(page, look, stock, spread=was["spread"] - 4))
    assert 0 < len(few) < len(stock)
    for _ in range(4):
        touch(page, look, RANGE, 1)
    agrees(page, look, stock, spread=was["spread"])
    touch(page, look, BPM, 1, ms=2500)                  # held, it goes on by itself
    page.wait(lambda: wanted(page)["bpm"] > w["bpm"] + 12, "a faster one", 3)
    agrees(page, look, stock)
    touch(page, look, BPM, 0, ms=2500)
    touch(page, look, CHECK, 16)
    agrees(page, look, stock, by=set())


def test_by_key(page, look, stock):                     # noqa: F811
    """with those that go with it"""
    touch(page, look, CHECK, 8)
    w = agrees(page, look, stock, by={"key"})
    seen = set()
    for i in range(1, 4):
        touch(page, look, KEY, 1)
        seen.add(tuple(left(stock, agrees(page, look, stock, key=(w["key"] - 1 + i) % 24 + 1))))
    assert len(seen) > 1
    for _ in range(3):
        touch(page, look, KEY, 0)
    agrees(page, look, stock, key=w["key"])


def test_by_rating_and_colour(page, look, stock):       # noqa: F811
    """so many stars, no more either; any of these colours. The same star again: any rating"""
    for n in (5, 3, 1):
        touch(page, look, RATING, n)
        agrees(page, look, stock, by={"rating"}, rating=n)
    touch(page, look, RATING, 1)
    agrees(page, look, stock, by=set())
    touch(page, look, COLOUR, 1 << 4)                   # that one alone, whatever was chosen some time ago
    agrees(page, look, stock, by={"colour"}, colours=[5])
    touch(page, look, COLOUR, 1 << 1)
    agrees(page, look, stock, by={"colour"}, colours=[2, 5])
    touch(page, look, RATING, 4)
    few = left(stock, agrees(page, look, stock, by={"rating", "colour"}, rating=4, colours=[2, 5]))
    assert few
    touch(page, look, COLOUR, 1 << 4)
    touch(page, look, COLOUR, 1 << 1)
    agrees(page, look, stock, by={"rating"})


def test_nothing_is_left(page, look, stock):            # noqa: F811
    """the list says why it is empty"""
    touch(page, look, COLOUR, 1 << 5)
    assert not left(stock, agrees(page, look, stock, by={"colour"}, colours=[6]))
    close_page(page)
    shows(page, look.filter_button(True), look.list_head("No track matches the filter", "bpm"), look.list_line(1, "", 0, tracks=False))
    page.touch(*line(2), 150)
    page.key("0x11:0x01")
    time.sleep(1)
    assert page.u32(MODEW) == 2 and page.alive()
    page.touch(*BUTTON, 150)
    page.wait(lambda: page.u32(TOTAL) == len(stock), "all of them", 6)


def test_the_list_under_the_page_stands_still(page):
    """nobody sees what the selector would choose or load there"""
    at, track = cursor(page), page.u32(TRACK)
    turn(page, 3)
    page.key("0x11:0x01")
    time.sleep(1.5)
    assert on_page(page) and page.u32(MODEW) == 2 and page.u32(TRACK) == track and cursor(page) == at
    close_page(page)
    time.sleep(.5)
    assert cursor(page) == at, "nor afterwards"
    turn(page, 1)
    page.wait(lambda: cursor(page) == at + 1, "the next line", 3)
    turn(page, -1)


def test_the_menu_over_a_filtered_list(page, look, stock):      # noqa: F811
    """sorted another way, it is filtered as before"""
    touch(page, look, CHECK, 8)
    few = left(stock, agrees(page, look, stock, by={"key"}))
    close_page(page)
    for by in ("BPM", "DEFAULT"):
        page.touch(*MENU, HELD)
        page.wait(lambda: page.u32(POPUP) & 8, "the window", 4)
        time.sleep(.5)
        r = next(r for r in range(1, 8) if text(page, r, 1).strip("\u3010\u3011") == by)
        page.touch(600, line(r)[1], 150)
        page.wait(lambda: not page.u32(POPUP) & 8, "no window", 4)
        order = sorted(few, key=lambda t: stock[t][0])      # tracks with the same BPM: in any order
        page.wait(lambda: has(page, few) if by != "BPM" else page.u32(TOTAL) == len(few) and
                  [stock.get(text(page, r), (0,))[0] for r in range(1, 8)] == ([stock[t][0] for t in order[page.u32(TOP):]] + [0] * 7)[:7], f"the few, by {by}", 6)
        shows(page, look.filter_button(True))


def test_as_the_master_plays(page, look, stock):        # noqa: F811
    """its BPM and its key, and what comes after"""
    try:
        touch(page, look, MASTER)
        w = agrees(page, look, stock, by={"bpm", "key", "master"})
        assert w["bpm"] == round(page.u32(PLAYBPM) / 10)
        page.slider(.5)
        page.wait(lambda: abs(page.u32(PLAYBPM) / 10 - w["bpm"]) > 2, "another tempo", 5)
        page.wait(lambda: abs(10 * wanted(page)["bpm"] - page.u32(PLAYBPM)) <= 8, "the page with that tempo", 6)     # the slider wanders a little
        agrees(page, look, stock, by={"bpm", "key", "master"})
        page.slider(0)
        page.wait(lambda: wanted(page)["bpm"] == w["bpm"], "the tempo of before", 6)
        agrees(page, look, stock)
        close_page(page)                                # the filter follows a new track with the page closed, too
        r = next(r for r in range(1, 8) if stock[text(page, r)][1] != wheel(w["key"]))
        other = text(page, r)
        page.touch(*line(r), 120)
        page.wait(lambda: page.chosen() == [r], "its line", 3)
        time.sleep(.6)
        page.touch(*line(r), 120)
        page.wait(lambda: page.u32(MODEW) == 1 and page.title() == other and page.u32(TRACK), "the track", 8)
        page.wait(lambda: 0 < page.u32(LENMS) < 6000000 and page.u32(POSMS) > 0, "it to play", 8)
        page.touch(*BROWSE)
        page.wait(lambda: page.u32(MODEW) == 2, "the list again", 4)
        want = dict(w, bpm=round(page.u32(PLAYBPM) / 10), key=number(stock[other][1]))
        page.wait(lambda: has(page, left(stock, want)), f"what goes with {other}", 8)
        open_page(page, look)
        agrees(page, look, stock, bpm=want["bpm"], key=want["key"], by={"bpm", "key", "master"})
        touch(page, look, BPM, 1)                       # a hand is stronger
        agrees(page, look, stock, bpm=want["bpm"] + 1, by={"bpm", "key"})
        time.sleep(2.5)
        agrees(page, look, stock, bpm=want["bpm"] + 1, by={"bpm", "key"})
    finally:
        page.slider(0)


def test_after_a_track_was_loaded(page, look, stock):   # noqa: F811
    """the list is as it was left. Another list is a whole one, until the button is touched"""
    touch(page, look, RATING, 4)
    few = left(stock, agrees(page, look, stock, by={"rating"}, rating=4))
    close_page(page)
    turn(page, 2 - cursor(page))
    page.wait(lambda: cursor(page) == 2, "the third line", 3)
    page.key("0x11:0x01")
    page.wait(lambda: page.u32(MODEW) == 1 and page.title() == few[2], "the track", 8)
    time.sleep(1)
    page.touch(*BROWSE)
    page.wait(lambda: page.u32(MODEW) == 2 and page.u32(TOTAL) == len(few), "the few again", 5)
    shows(page, look.filter_button(True))
    assert cursor(page) == 2
    first_level(page)
    open_tracks(page)
    assert page.u32(TOTAL) == len(stock)
    shows(page, look.filter_button(False))
    page.touch(*BUTTON, 150)
    page.wait(lambda: page.u32(TOTAL) == len(few), "the same few", 6)
    open_page(page, look)
    agrees(page, look, stock, by={"rating"}, rating=4)


def content(image, exfat, folder):
    """the files on it. An exFAT stick has to be in order, too"""
    if not exfat:
        from test_exfat import fat_contents
        return fat_contents(image)
    import exfatstick
    from test_exfat import contents
    code, said = exfatstick.read(image, str(folder))
    assert code == 0 and "appears to be OK" in said, said
    return contents(folder)


@pytest.mark.parametrize("exfat", [False, pytest.param(True, marks=pytest.mark.skipif(sys.platform != "darwin", reason="hdiutil makes and checks the exFAT images"))], ids=["FAT", "exFAT"])
def test_another_stick(player, look, stock, tmp_path, exfat):   # noqa: F811
    """one that was never filtered: the page has what is played. Chosen once, it is there with the next set, and rekordbox's own files are as they were"""
    image = str(tmp_path / "new.img")
    demostick.make(image)
    if exfat:
        import exfatstick
        exfatstick.make(str(tmp_path / "exfat.img"), stick=image)
        image = str(tmp_path / "exfat.img")
    before = content(image, exfat, tmp_path / "before")
    assert before and SETTINGS not in before
    try:
        player.change_stick(image, keep=True, first=FIRST)
        first_level(player)
        open_tracks(player)
        open_page(player, look)
        shows(player, look.filter_page(True, len(stock), 128, "8A", relatives(number("8A")), rating=0))
        touch(player, look, CHECK, 8)
        touch(player, look, RATING, 3)
        w = agrees(player, look, stock, by={"key", "rating"}, rating=3, key=number("8A"), bpm=128)
        assert left(stock, w)
        time.sleep(10)                                  # the firmware writes it 4 to 5 s later
        player.d.unplug()                               # with the page up
        player.wait(lambda: not on_page(player), "no page", 10)
        assert player.alive()
        after = content(image, exfat, tmp_path / "after")
        assert SETTINGS in after
        changed = {p for p, b in before.items() if after.get(p) != b}
        assert not {p for p in changed if p.startswith("PIONEER/rekordbox/export") or "ANLZ" in p or p.startswith("Contents")}, changed
        player.change_stick(image, keep=True, first=FIRST)
        first_level(player)
        open_tracks(player)
        assert player.u32(TOTAL) == len(stock), "it is off with a new stick"
        open_page(player, look)
        assert agrees(player, look, stock, by={"key", "rating"}, rating=3) == w
        close_page(player)
    finally:
        if player.u32(MODEW) == 2:
            player.touch(110, 26)
            time.sleep(1)
    assert player.alive()


def test_it_costs_little(start, look, stock, tmp_path):   # noqa: F811
    """instructions of our code per picture, over a list that stands still: no more with the filter on and following, and less under the page"""
    import cost
    path = str(tmp_path / "demo.img")
    demostick.make(path)
    player = start(args=cost.args())
    player.change_stick(path, first=FIRST)

    def measured():
        n = player.count("frames")
        s = cost.span(4)
        n = player.count("frames") - n
        each = cost.ours(s)[0] / n, cost.work(s) / n
        print(f"{n} pictures: ours {each[0]:,.0f}, of {each[1]:,.0f}")
        assert n > 20
        return each
    first_level(player)
    open_tracks(player)
    time.sleep(3)
    plain = measured()
    open_page(player, look)
    touch(player, look, MASTER)
    agrees(player, look, stock, by={"bpm", "key", "master"})
    time.sleep(2)
    page_up = measured()
    close_page(player)
    time.sleep(3)
    follows = measured()
    assert plain[0] < 52_000 and follows[0] < plain[0] + 5_000 and page_up[0] < plain[0]      # 49,000, 51,700, 40,900
    assert max(plain[1], page_up[1], follows[1]) < 3_600_000
