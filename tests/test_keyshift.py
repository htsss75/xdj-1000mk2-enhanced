"""Another key at the same tempo: the sound processor's part (keyshift/) on a bench, the buttons, and what comes out of the player."""
import os
import re
import shutil
import subprocess
import sys

import fw
import numpy as np
import pytest
from conftest import MODEW, ROOT, TRACK
from layout import KEY, KEY_DOWN, KEY_SYNC, KEY_UP, KEY_ZERO, ORANGE
from test_screen import NAV, lamp, shows

sys.path.append(os.path.join(ROOT, "keyshift"))
import inflight  # noqa: E402
import patch  # noqa: E402

ONE, STEPS, HOP = 1 << 20, 32, 512
STEP_CYCLES = 109_000                       # a step is 16 frames of sound, 0.36 ms at 300 MHz
SRC = os.environ.get("KEYSHIFT_SRC", os.path.join(ROOT, "keyshift"))


# ------------------------------------------------------------------ the sound processor's program, on the emulator's core

@pytest.fixture(scope="module")
def bench(built, tmp_path_factory):
    """bench(script, ours=True): the frames MASTER TEMPO is given and, per step: step, frames taken, cycles, ours of them"""
    if not shutil.which("cc") or not shutil.which("pkg-config"):
        pytest.skip("no C compiler here")
    out = str(tmp_path_factory.mktemp("bench"))
    core = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "hw", "cdj", "c6x")
    glib = subprocess.run(["pkg-config", "--cflags", "--libs", "gmodule-2.0"], capture_output=True, text=True, check=True).stdout.split()
    subprocess.run(["cc", "-O1", "-std=gnu11", "-ffp-contract=off", "-frounding-math", "-I", core, "-o", out + "/step", os.path.join(ROOT, "keyshift", "step.c"),
                    *(os.path.join(core, f) for f in sorted(os.listdir(core)) if re.match(r"c66x_.*\.c$", f)), "-lm", "-pthread", *glib],
                   check=True, capture_output=True, text=True)
    program = patch.program_of(fw.D)
    open(out + "/original", "wb").write(program)
    open(out + "/ours", "wb").write(patch.patched(program, open(os.path.join(built, "keyshift.bin"), "rb").read()))
    source().astype("<f4").tofile(out + "/source")

    def go(script, ours=True):
        r = subprocess.run([out + "/step", out + ("/ours" if ours else "/original"), out + "/source", out + "/out"], input=script, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-300:] + r.stderr[-300:]
        return np.fromfile(out + "/out", "<f4").reshape(-1, 2), np.array([[int(v) for v in line.split()] for line in r.stdout.splitlines()])
    return go


def source():
    t, noise = np.arange(200_000) / 44100, np.random.default_rng(1).standard_normal(200_000)
    return np.stack([.5 * np.sin(2 * np.pi * 441 * t) + .3 * np.sin(2 * np.pi * 3000 * t), .4 * np.sin(2 * np.pi * 1000 * t) + .05 * noise], 1)


def moved(n, count):
    """the source read at 2^(n/12) of its speed, from its start: a cubic through four frames"""
    x = np.concatenate([np.zeros((5, 2)), source().astype("<f4").astype(float)])
    at = (2 << 20) + int(np.float32(2 ** (n / 12)) * ONE) * np.arange(count, dtype=np.int64)
    k, f = at >> 20, ((at & ONE - 1) / ONE)[:, None]
    a, b, c, d = (x[k + i] for i in (-1, 0, 1, 2))
    return b + .5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))


def test_without_a_shift_nothing_changes(bench):
    script = f"320 {ONE} 0\n320 {int(1.3 * ONE)} 0\n"
    (was, _), (now, steps) = bench(script, ours=False), bench(script)
    assert len(was) > 15 * HOP and np.array_equal(was, now)
    assert steps[:, 3].max() < 300


@pytest.mark.parametrize("speed", [.5, 1, 1.06, 1.9])
@pytest.mark.parametrize("n", [1, -1, 2, -5, 7, 12, -12])
def test_the_frames_are_read_faster_or_slower(bench, speed, n):
    if speed / 2 ** (n / 12) > 2:
        pytest.skip("more than MASTER TEMPO can do")
    out, steps = bench(f"320 {int(speed * ONE)} {n}\n")
    taken = steps[:, 1].reshape(-1, STEPS).sum(1)               # of the track, per hop: the tempo stays what it was
    assert abs(taken[1:-1].mean() - HOP * speed) < 1
    want = moved(n, len(out))
    start = next(i for i in range(2 * HOP) if np.abs(out[i + 20:i + 300] - want[20:300]).max() < 1e-3)
    assert np.abs(out[start:] - want[:len(out) - start]).max() < 1e-6
    assert steps[:, 3].mean() < .025 * STEP_CYCLES and steps[:, 3].max() < .1 * STEP_CYCLES


def test_more_than_it_can_do_is_less_of_a_shift(bench):
    """twice as fast through MASTER TEMPO is the most: the tempo stays right"""
    _, steps = bench(f"320 {int(1.9 * ONE)} -12\n")
    assert abs(steps[:, 1].reshape(-1, STEPS).sum(1)[1:-1].mean() - HOP * 1.9) < 1


def test_the_shift_changes_while_it_plays(bench):
    out, steps = bench("".join(f"50 {int(s * ONE)} {n}\n" for s, n in ((1, 0), (1, 3), (1.05, 3), (1.05, -12), (.94, 12), (1, 0), (1, 1))))
    assert np.isfinite(out).all() and np.abs(out).max() < 1.3
    assert steps[:, 3].max() < .1 * STEP_CYCLES


def test_an_interrupt_may_come_anywhere(built, tmp_path):
    bad, states = inflight.places(os.path.join(built, "keyshift.elf"))
    assert states > 200 and not bad
    broken = tmp_path / "keyshift"                              # and the check would see it
    shutil.copytree(SRC, broken)
    hooks = (broken / "hooks.S").read_text()
    right = "        ldh     .d1t1   *a16, a16\n        nop     4\n"
    assert hooks.count(right) == 1
    (broken / "hooks.S").write_text(hooks.replace(right, "        ldh     .d1t1   *a16, a16\n        mv      .s1     a16, a17\n        nop     3\n"))
    subprocess.run(["sh", str(broken / "build.sh"), str(tmp_path)], env=dict(os.environ, ROOT=ROOT), check=True, capture_output=True)
    assert [r for _, r in inflight.places(str(tmp_path / "keyshift.elf"))[0]] == ["a16"]


def test_what_changes_in_the_firmware(built, tmp_path):
    """the new code goes where nothing was, and five words lead to it"""
    image, new = fw.D, str(tmp_path / "main")
    main = os.path.join(ROOT, "work", "cdj-nxs2-qemu", "extract", "xdj1000mk2", "main_unpacked.bin")
    subprocess.run([sys.executable, os.path.join(ROOT, "keyshift", "patch.py"), main, os.path.join(built, "keyshift.bin"), new], check=True)
    a, b = np.frombuffer(open(main, "rb").read(), np.uint8), np.fromfile(new, np.uint8)
    assert len(a) == len(b) and a.tobytes()[:1000] == image[:1000]
    other = np.flatnonzero(a != b) - patch.IN_IMAGE + patch.LOAD
    size = os.path.getsize(os.path.join(built, "keyshift.bin"))
    words = {int(v) & ~3 for v in other if not patch.CODE <= v < patch.CODE + size}
    assert words == {at for at, *_ in patch.PLACES}


# ------------------------------------------------------------------ the buttons

def key_sync(screen, layout, look):
    """it has three: none (nothing to go by), off, on"""
    place, lit, free = layout.lamp(f"key sync {look}")
    return not (screen[place] != lit)[free].any()


def closed(player, layout):
    """no row of buttons, no shift"""
    s = player.screen()
    return not lamp(s, layout, "keys") and shows(s, layout, "key", "") and shows(s, layout, "shift", "")


def opened(player, layout, n, sync="none"):
    s, text = player.screen(), f"{n:+}" if n else "0"      # one stands on black in both themes, the other on a panel
    return lamp(s, layout, "keys") and shows(s, layout, "shift", text, colour=ORANGE if n else None) \
        and shows(s, layout, "key", text if n else "", colour=layout.tones["orange"] if n else None) \
        and key_sync(s, layout, sync)


def test_the_row_of_buttons(player, layout):
    """a finger on the key opens it. The test track has none: only the shift is there"""
    def see(n):
        player.wait(lambda: opened(player, layout, n), f"a shift of {n}", 3)
    assert closed(player, layout)
    player.touch(*KEY, 120)
    see(0)
    for button, want in ((KEY_UP, 1), (KEY_UP, 2), (KEY_DOWN, 1), (KEY_DOWN, 0), (KEY_DOWN, -1), (KEY_SYNC, -1), (KEY_ZERO, 0)):
        player.touch(*button, 120)
        see(want)
    for button, n in ((KEY_UP, 12), (KEY_DOWN, -12)):           # an octave is the most
        player.touch(*KEY_ZERO, 120)
        see(0)
        for i in range(12):
            player.touch(*button, 100)
            see((i + 1) * n // 12)
        player.touch(*button, 100)
        see(n)
    player.touch(*KEY, 120)                                     # closed, the shift stays
    player.wait(lambda: not lamp(player.screen(), layout, "keys") and shows(player.screen(), layout, "key", "-12", colour=layout.tones["orange"]), "only the shift", 3)
    there, back, mode = NAV["browse"]
    player.touch(*there)
    player.wait(lambda: player.u32(MODEW) == mode, "the list", 4)
    player.touch(*back)
    player.wait(lambda: player.u32(MODEW) == 1 and shows(player.screen(), layout, "key", "-12", colour=layout.tones["orange"]), "the shift is still there", 5)
    player.next_track()                                         # the next one starts with its own key
    player.wait(lambda: closed(player, layout), "no shift", 3)


def test_the_buttons_are_only_there_when_they_show(player, layout):
    assert closed(player, layout) and player.u32(TRACK)
    for button in (KEY_UP, KEY_DOWN, KEY_SYNC):
        player.touch(*button, 120)
    player.touch(*KEY, 120)
    player.wait(lambda: opened(player, layout, 0), "no shift", 3)
    player.touch(*KEY, 120)
    player.wait(lambda: closed(player, layout), "the row closed", 3)


# ------------------------------------------------------------------ what comes out

def log_spectrum(x, size=16384, step=.05):
    """over 7 octaves from 55 Hz, `step` semitones a place; only what stands out"""
    window = np.hanning(size)
    m = np.sqrt(sum(np.abs(np.fft.rfft(x[i:i + size] * window)) ** 2 for i in range(0, len(x) - size, size // 4)))
    v = np.log(np.interp(55 * 2 ** (np.arange(0, 84, step) / 12), np.fft.rfftfreq(size, 1 / 44100), m) + 1)
    return (v - np.convolve(v, np.ones(241) / 241, "same"))[120:-120]


def interval(a, b, step=.05):
    """(semitones from sound a to sound b, how alike they are then: 1 = the same)"""
    a, b, best = log_spectrum(a), log_spectrum(b), (-1, 0)
    for d in range(-280, 281):
        u, v = a[max(0, -d):len(a) - max(0, d)], b[max(0, d):len(b) + min(0, d)]
        best = max(best, (float((u * v).sum() / np.sqrt((u ** 2).sum() * (v ** 2).sum())), d * step))
    return best[1], best[0]


def beat(x, ms):
    """how long a beat is, looked for around `ms`: from four, MASTER TEMPO moves a single one by some ms"""
    level = np.log(1 + np.abs(x[:len(x) // 88 * 88]).reshape(-1, 88).mean(1))
    rise = np.convolve(np.maximum(np.diff(level), 0), np.hanning(9), "same")
    rise -= rise.mean()
    at = np.correlate(rise, rise, "full")[len(rise) - 1:]
    places = np.arange(round(4 * ms * .441 / .88 * .93), round(4 * ms * .441 / .88 * 1.07))
    return float(places[at[places].argmax()]) * 88 / 44.1 / 4


def test_the_sound(start, layout, tmp_path):
    """recorded, with the two processors kept in step: slower than the real thing, without gaps"""
    wav = str(tmp_path / "out.wav")
    player = start(args=f" -icount shift=2 -audio driver=wav,path={wav}",
                   env={"CDJ_DSP_AUDIO": "1:400:100:0", "CDJ_DSP_AUDIO_LOOP": "0", "CDJ_DSP_AUDIO_ASRC": "0", "CDJ_C6747_SLACK_US": "2000"})

    def recorded():
        return max(os.path.getsize(wav) - 44, 0) // 4

    def sound(seconds=3.5):
        first = recorded() + 66_000                             # what is on its way, and MASTER TEMPO's hops
        player.wait(lambda: recorded() > first + seconds * 44100, "sound", 40)
        return np.fromfile(wav, "<i2", offset=44 + 4 * first, count=2 * int(seconds * 44100)).reshape(-1, 2).mean(1)

    def shift(now, to):
        for n in range(now, to, 1 if to > now else -1):
            n += 1 if to > now else -1
            player.touch(*(KEY_UP if to > now else KEY_DOWN), 300)
            player.wait(lambda: opened(player, layout, n), f"a shift of {n}", 8)
    player.touch(*KEY, 300)
    player.wait(lambda: opened(player, layout, 0), "the buttons", 8)
    own, seen = sound(), []
    four = beat(own, 60_000 / 134)                              # it is in an EMERGENCY LOOP, a little longer than its beats
    assert np.sqrt((own ** 2).mean()) > 1000 and abs(four * 134 / 60_000 - 1) < .01

    def check(name, semitones, tempo):
        x = sound()
        by, alike = interval(own, x)
        long = beat(x, four / tempo) * tempo / four
        seen.append(f"{name}: {by:+.2f} semitones, likeness {alike:.2f}, its beats {long:.3f} of what they should be, level {np.sqrt((x ** 2).mean() / (own ** 2).mean()):.2f}")
        print(seen[-1])
        assert abs(by - semitones) < .11 and alike > .45, seen
        assert abs(long - 1) < .01, seen
        assert .6 < np.sqrt((x ** 2).mean() / (own ** 2).mean()) < 1.4, seen
    shift(0, 2)
    check("+2", 2, 1)
    shift(2, -3)
    check("-3", -3, 1)
    player.slider(.6)
    player.wait(lambda: abs(player.percent()) > 400, "the slider", 8)
    faster = 1 + player.percent() / 10_000
    check("-3, faster", -3, faster)                             # the slider does not change the key now
    shift(-3, 0)
    check("faster", 12 * np.log2(faster), faster)               # and now it does again
