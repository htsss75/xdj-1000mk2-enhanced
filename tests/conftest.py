"""End-to-end tests: the real 1.45 firmware in the emulator, with our code in it.

They need the setup described in the README (the firmware is Pioneer's and is
not in this repository); without it they are skipped.

  python -m pytest tests -n 4 --dist worksteal     one emulator per worker

DECK_IMAGE=1 starts the players with our code inside the program itself (tools/image.py) instead of putting it into one that runs.

DECK_THEME=light runs all of them in the light theme; without it that has test_theme.py.

DECK_SRC=FOLDER tests another copy of deck/, EXFAT_SRC of exfat/, KEYSHIFT_SRC of keyshift/ (to see a test fail on purpose).
"""
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.dirname(os.path.abspath(__file__))]

# set, not setdefault: the workers inherit the main process's environment
os.environ["DECK_RUN"] = tempfile.mkdtemp(prefix="deck-", dir="/tmp")       # short: it holds sockets


def free_port():
    """for the keys: so decks and whole runs can go side by side"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


os.environ["DECK_PORT"] = str(free_port())

NEEDED = {"the emulator": "work/cdj-nxs2-qemu/start.sh", "the emulator's build": "work/qemu-build/qemu-system-sh4",
          "the unpacked firmware": "work/cdj-nxs2-qemu/extract/xdj1000mk2/main_unpacked.bin",
          "the update to 1.45": "official-firmwares/XDJ1KMK2.UPD",
          "the test stick": "work/cdj-nxs2-qemu/extract/usbmedia3.img", "the sh-elf compiler": "work/sh-tools/bin/sh-elf-gcc",
          "the tic6x compiler": "work/tic6x-tools/bin/tic6x-elf-gcc"}
STICK = os.path.join(ROOT, NEEDED["the test stick"])
MODEW, POSMS, LENMS, BPM100, TITLE, TRACK = 0x13BCB740, 0x0E3413DC, 0x0E3413E0, 0x0D5B0E98, 0x0DA77E0E, 0x0DA7B920
PACKED = 0x0D737C88                         # the settings as they go to the flash, twice: 40 bytes apart
CELL = 0x0DA77E0C                           # the list's texts: this + 0x110C * column + 0x220 * line


def pytest_configure():
    """a run that is killed ends like one that is interrupted: its emulators are stopped"""
    try:
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    except ValueError:                          # not in the main thread
        pass


def pytest_unconfigure():
    shutil.rmtree(os.environ["DECK_RUN"], ignore_errors=True)


def pytest_collection_modifyitems(items):
    missing = [k for k, p in NEEDED.items() if not os.path.exists(os.path.join(ROOT, p))]
    if missing:
        for i in items:
            i.add_marker(pytest.mark.skip(reason="missing: " + ", ".join(missing) + " (see README)"))


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """the code and the layout, built from the sources as they are now"""
    out, src = str(tmp_path_factory.mktemp("deck")), os.environ.get("DECK_SRC", os.path.join(ROOT, "deck"))
    subprocess.run(["sh", os.path.join(src, "build.sh"), out], check=True, capture_output=True, text=True)
    subprocess.run([sys.executable, os.path.join(src, "design.py"), os.path.join(out, "ui.blob")],
                   check=True, capture_output=True, text=True)
    for part in ("exfat", "keyshift"):
        subprocess.run(["sh", os.path.join(os.environ.get(f"{part.upper()}_SRC", os.path.join(ROOT, part)), "build.sh"), out],
                       env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True, text=True)
    if os.environ.get("DECK_IMAGE"):
        saved_point(out)
    return out


def saved_point(built):
    """the program with ours in it, and an emulator's state with it: the first track plays. One worker makes it for all"""
    import fcntl

    import deck
    import image
    main = os.path.join(built, "main")
    with open(main, "wb") as f:
        f.write(image.image(built))
    with open("/tmp/deck-image.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        deck.start("loaded", {"DECK_MAIN": main})
        try:
            for _ in range(300):
                with open(os.path.join(deck.RUN, "start.log")) as f:
                    said = f.read()
                if "starting from the saved" in said or "'loaded' saved" in said:
                    return
                time.sleep(1)
            pytest.exit("no saved point: " + said[-300:])
        finally:
            deck.stop()
            time.sleep(1)


@pytest.fixture(scope="session")
def layout(built):
    from layout import Layout
    return Layout(os.path.join(built, "ui.blob"))


class Deck:
    """a running emulated player"""
    patience = .2                           # standing still for so many seconds, it does not play
    mistaken = False                        # a test that makes a mistake on purpose says so

    def __init__(self, built=None, before=None, args="", env=None):
        import deck
        self.d, self.counters, self.built, self.names = deck, None, built, None
        deck.stop()
        time.sleep(.5)
        if built and os.environ.get("DECK_IMAGE"):
            env = dict(env or {}, DECK_MAIN=os.path.join(built, "main"))
        deck.start("loaded", env, args)
        try:
            self.wait(lambda: self.u32(MODEW) == 1, "the playing screen", 60)      # long only while the sound processor catches up, see test_the_sound
            time.sleep(.5)
            if before:
                before(self)
            if built:
                import tryui
                if os.environ.get("DECK_THEME") == "light":
                    self.theme(1)
                self.counters = tryui.install(built)
                self.wait(lambda: self.count("full paints"), "our screen", 10)
                time.sleep(.4)
        except BaseException:
            deck.stop()
            raise

    COUNTS = ("frames", "full paints", "stock lists not sent", "pictures moved", "texts off", "values drawn", "tracks loaded",
              "columns", "whole waveforms", "stock waveforms saved")

    def count(self, name):
        return self.u32(self.counters + 4 * self.COUNTS.index(name))

    def mistakes(self):
        """how often the processor could not go on and we got out of it, then about the last one: see deck/rescue.c"""
        return self.d.peek(self.u32(0x0A000050), 6)

    def ours(self, name):
        """where a variable of our own code is"""
        if not self.names:
            nm = subprocess.run([os.path.join(ROOT, "work", "sh-tools", "bin", "sh-elf-nm"), os.path.join(self.built, "ui.elf")], capture_output=True, text=True, check=True)
            self.names = {n.split()[-1].split(".")[0]: int(n.split()[0], 16) for n in nm.stdout.splitlines()}
        return self.names["_" + name]

    def bytes(self, a, n):
        return self.d.dump(a, n)

    def u32(self, a):
        return self.d.peek(a)[0]

    def u16(self, a):
        return int.from_bytes(self.bytes(a, 2), "little")

    def title(self):
        return self.bytes(TITLE, 180).decode("utf-16-le", "replace").split("\0")[0]

    def key(self, spec):
        """press and release; the next press has to come after the release"""
        self.d.key(spec + ":150")
        time.sleep(.4)

    def theme(self, light):
        """as if it had been chosen: a bit of the last byte but one, and the last says that it is ours"""
        for at in (PACKED, PACKED + 40):
            byte, last = self.bytes(at + 6, 2)
            self.d.write(at + 6, bytes((byte & ~0x10 | light << 4, last if 20 <= last < 236 else 20)))

    def shortcut(self):
        """the key that opens our page of settings, and closes it"""
        self.key("0x13:0x10")

    def choose(self, layout, setting, value, ms=250):
        """on that page, which is up: its tab, then the button"""
        tab, spot = layout.spot(setting, value)
        at = self.ours("tab")
        if self.u32(at) != tab:
            self.touch(*layout.spot("tab", tab)[1], 150)
            self.wait(lambda: self.u32(at) == tab, "the other tab", 3)
            time.sleep(.3)
        self.touch(*spot, ms)

    def utility(self, layout):
        """the original's screen of that name: by the line of the menu, which opens our page of settings, and the button there"""
        from layout import UTILITY
        self.menu(UTILITY)
        self.wait(lambda: self.u32(self.u32(0x0A000028)) == 1, "the page of settings", 3)
        time.sleep(.3)
        self.choose(layout, "utility", 1)
        self.wait(lambda: self.u32(MODEW) == 6, "UTILITY", 4)

    def menu(self, line):
        """a line of the menu under the three lines"""
        from layout import MENU
        self.touch(*MENU, 150)
        time.sleep(.3)
        self.touch(*line, 150)

    def previous(self):
        """the list LOAD PREVIOUS TRACK"""
        from layout import PREVIOUS
        self.menu(PREVIOUS)
        self.wait(lambda: self.u32(MODEW) == 1 and self.u32(0x0DA77D90) & 8, "the tracks loaded before", 5)
        time.sleep(.5)

    def touch(self, x, y, ms=250):
        self.d.touch(x, y, ms)

    def slider(self, part):
        """the tempo slider: -1 the top end, 0 the middle, 1 the bottom end. The panel sends its place and its middle"""
        at = min(0x8000 + round(part * 0x8000), 0xFFFF)
        for byte, v in ((6, 0x80), (7, 0), (4, at >> 8), (5, at & 255)):
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x%x:%d:0:lvl" % (byte, v), ("127.0.0.1", self.d.KEYPORT))
            time.sleep(.05)

    def percent(self):
        """where the firmware has the slider, 0.01 %. It wanders a little, like a real one"""
        return int.from_bytes(self.bytes(0x0D5AEE84, 4), "little", signed=True)

    def original(self, x, y):
        """touch the original playing screen, for the buttons ours does not have"""
        import tryui
        tryui.original(x, y)

    def monitor(self, line):
        return self.d.Qmp().hmp(line).strip()

    def alive(self):
        """still running, and still composing frames"""
        n = self.count("frames")
        return "running" in self.monitor("info status") and self.wait(lambda: self.count("frames") > n, "new frames", 5)

    def screen(self):
        """what the player shows, RGB565 like its own memory"""
        a = np.asarray(self.d.shot(os.path.join(self.d.RUN, "test.png")).convert("RGB"), np.uint16)
        return (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3

    def hold(self, values, shows, pictures=40):
        """does the screen come to show this (shows(screen)), with these words ({address: value}) in the firmware's
        variables? The firmware writes them again for every picture, so they are put back each time our code is about
        to run. For what one player alone never shows. The display can be some pictures behind"""
        at, seen = b"0,%x,2" % self.u32(0x0A000004), None
        g = self.d.Gdb()
        try:
            assert g.cmd(b"Z" + at) == b"OK"
            while pictures:
                assert g.cont(5), "our code is not called"
                now = g.read(self.counters, 4)
                if now != seen:
                    if seen and shows(self.screen()):
                        return True
                    seen, pictures = now, pictures - 1
                for a, v in values.items():
                    g.write(a, (v & 0xFFFFFFFF).to_bytes(4, "little"))
                g.cmd(b"z" + at)                            # one step past the breakpoint
                g.s.sendall(b"$s#73")
                g.packet()
                g.cmd(b"Z" + at)
            return False
        finally:
            g.cmd(b"z" + at)
            g.close()

    def wait(self, what, name, timeout=8):
        t = time.time()
        while time.time() - t < timeout:
            try:
                v = what()
                if v:
                    return v
            except (OSError, ValueError):
                pass
            time.sleep(.1)
        pytest.fail(f"waited {timeout} s for {name}")

    def change_stick(self, image, keep=False, first="Glass Harbour"):
        """another stick in, and the first track of its first album, which has this name. keep: what the player writes stays in the file"""
        self.d.unplug()
        time.sleep(2)
        self.d.plug(image, keep)
        time.sleep(3)
        if not self.u32(0x0D5B0E34):                        # no track is loaded: our screen opens the list by itself then, and BACK at that moment would lead out of it
            t = time.time()
            while time.time() - t < 6 and self.u32(MODEW) != 2:
                time.sleep(.1)
            time.sleep(.6)

        def press(key, done, name, patience=2.0):
            for _ in range(5):
                self.key(key)
                t = time.time()
                while time.time() - t < patience:
                    if done():
                        return time.sleep(.6)
                    time.sleep(.1)
            pytest.fail(f"no {name}: {self.title()!r}")

        if not (self.u32(MODEW) == 2 and self.title() == "USB"):        # a list was open: it is there already, BROWSE closes it
            press("0x13:0x04", lambda: self.title() == "USB", "list of the stick", 5)
        for _ in range(16):                                 # to ALBUM: the original has it elsewhere than we. While the list fills, turns are lost
            at, album = self.chosen(), [r for r in range(1, 8) if self.u16(CELL + 0x220 * r - 0x14) == 0x82]
            if at and at == album and (time.sleep(.5) or self.chosen() == at):
                break
            if at and album:
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"0x0e:%d:0:rot" % (1 if at < album else 255), ("127.0.0.1", self.d.KEYPORT))
            time.sleep(.6)
        press("0x11:0x01", lambda: self.title() == "\u3010ALBUM\u3011", "albums")
        press("0x11:0x01", lambda: self.title() == "Lab Tests", "tracks")
        press("0x11:0x01", lambda: self.u32(MODEW) == 1, "track")
        self.wait(lambda: self.u32(TRACK) and 100 < self.u32(POSMS) < 8000, "it to play", 12)       # the old one is further on
        assert self.title() == first

    def chosen(self):
        """the line of the list the cursor is on, 1..7"""
        return [r for r in range(1, 8) if self.u32(CELL + 0x220 * r - 0x1C) & 8]

    def next_track(self, key="0x12:0x02"):
        # TRACK - goes to the start of the track; only a second press within 2 s goes to the one before
        old, pressed, again = self.title(), 0, 1.2 if key == "0x12:0x01" else 3

        def other():
            nonlocal pressed
            if self.title() not in ("", old):
                return 0 < self.u32(LENMS) < 6000000 and self.u32(TRACK)
            if time.time() - pressed > again:
                pressed = time.time()
                self.key(key)
        self.wait(other, "another track", 10)
        time.sleep(1)
        return self.title()


def ends(d):
    """the player goes; and nothing went wrong in it that nobody has noticed"""
    try:
        wrong = d.counters and not d.mistaken and d.mistakes()
    except (OSError, ValueError):               # it is gone already
        wrong = None
    d.d.stop()
    assert not wrong or not wrong[0], "a mistake, and the way out of it: " + " ".join(map(hex, wrong))


@pytest.fixture(scope="module")
def player(built):
    """one deck for the tests of a file: each leaves it on the playing screen"""
    d = Deck(built)
    yield d
    ends(d)


@pytest.fixture
def start(built, monkeypatch):
    """start(before=...): a deck of its own for a test that breaks things. The one its file shares, if it runs, waits"""
    import deck
    made, shared = [], True
    try:
        deck.Qmp()("stop")
    except (OSError, ValueError):
        shared = False

    def go(before=None, ours=True, args="", env=None):
        if made:
            ends(made.pop())
        made.append(Deck(built if ours else None, before, args, env))
        return made[-1]
    try:
        with monkeypatch.context() as m:
            run = tempfile.mkdtemp(prefix="own-", dir=os.environ["DECK_RUN"])
            for name, value in (("RUN", run), ("QMP", os.path.join(run, "qmp.sock")), ("GDB", os.path.join(run, "gdb.sock")), ("KEYPORT", free_port())):
                m.setattr(deck, name, value)
            yield go
            for d in made:
                ends(d)
    finally:
        if shared:
            deck.Qmp()("cont")


def analyses(image):
    """the analysis files on a stick: {folder: {extension: bytes}}"""
    from pyfatfs.PyFatFS import PyFatFS
    fs, out = PyFatFS(image, offset=63 * 512, read_only=True), {}
    for p in fs.walk.files("/"):
        folder, name = p.rsplit("/", 1)
        if name.upper().startswith("ANLZ0000."):
            out.setdefault(folder, {})[name[-3:].upper()] = fs.readbytes(p)
    fs.close()
    return out


@pytest.fixture(scope="session")
def stick():
    return analyses(STICK)
