"""Power-on with everything that is changed in the main processor's image itself: the white logo, and the sound processor's program."""
import os
import subprocess
import sys
import time

import bootlogo
import deck
import fw
import numpy as np
import pytest
from conftest import MODEW, ROOT

MAIN = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
LOGO = slice(116, 216), slice(100, 700)


def image():
    with open(MAIN, "rb") as f:
        return f.read()


def test_only_the_logo_changes():
    old = image()
    new = bootlogo.white(old)
    changed = np.flatnonzero(np.frombuffer(old, np.uint8) != np.frombuffer(new, np.uint8))
    places = [bootlogo.place(old, n) for n, _ in bootlogo.LOGO]
    assert len(new) == len(old) and len(changed) > 30000
    assert all(any(p <= i < p + 120000 for p in places) for i in changed[::50])
    for p, (_, light) in zip(places, bootlogo.LOGO):
        was, now = (np.frombuffer(b, "<u2", 60000, p) for b in (old, new))
        assert ((was >> 11 == 0) <= (now >> 11 <= 4 * light)).all()             # black stays black, but for what was too dark to be seen
        assert abs((now >> 11).max() - 31 * light) <= 1 and set(now >> 11) == set(now & 31)      # no colour
    with pytest.raises(AssertionError):
        bootlogo.white(new)


def test_power_on(start, built, tmp_path):
    """the logo fades in, white, and the player comes up"""
    main, logo = str(tmp_path / "logo"), str(tmp_path / "main")
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "bootlogo.py"), MAIN, logo], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "keyshift", "patch.py"), logo, os.path.join(built, "keyshift.bin"), main], check=True)
    want = [np.frombuffer(open(main, "rb").read(), "<u2", 60000, bootlogo.place(fw.D, n)).reshape(100, 600) for n, _ in bootlogo.LOGO]
    seen = set()
    deck.start("", {"DECK_MAIN": main})
    try:
        t, a = time.time(), np.zeros((480, 800, 3), np.uint16)
        while time.time() - t < 40 and not a[:80].any():            # nothing is there before the playing screen
            a = np.asarray(deck.shot(os.path.join(deck.RUN, "boot.png")).convert("RGB"), np.uint16)
            now = ((a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3)[LOGO]
            seen |= {i for i, w in enumerate(want) if np.array_equal(now, w)}
        assert 2 in seen, "the logo was not there"
        assert a[:80].any(), "the playing screen never came"
        time.sleep(3)
        assert deck.peek(MODEW)[0] == 1 and "running" in deck.Qmp().hmp("info status")
    finally:
        deck.stop()
