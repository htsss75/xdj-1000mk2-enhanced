"""Start the emulator's launcher so that every deck finds the same saved points.

The launcher names a saved point after its QEMU options too. Ours differ from
deck to deck (socket paths, a counting plugin, a file for the sound) without
changing the machine, so the name is made from the options in DECK_POINT_ARGS
instead. deck.py runs this with the emulator's folder as the current one.

DECK_MAIN=FILE boots this image of the main processor's program in place of the
original one. It has saved points of its own.

DECK_FLASH=FILE is what the player's flash memory holds, and nothing else is put in its place: Pioneer's own boot
loader unpacks the program and starts it, like in a real player. See image.py. With DECK_FLASH_KEEP=1 what the player
writes there stays in the file.
"""
import os
import runpy
import sys

sys.path.insert(0, os.getcwd())
from launcher import deck  # noqa: E402

point_dir = deck.point_dir


def same_point(tmp, argv, env, *a, **k):
    argv = list(argv)
    while "-audio" in argv:
        i = argv.index("-audio")
        del argv[i:i + 2]
    return point_dir(tmp, argv, dict(env, MAIN_ARGS=os.environ["DECK_POINT_ARGS"]), *a, **k)


deck.point_dir = same_point
if os.environ.get("DECK_MAIN"):
    deck.patched_kernel = lambda *a: os.environ["DECK_MAIN"]
    plan = deck.plan_snapshot

    def without_back(lay, m, *a, **k):
        m.load_steps = m.load_steps.replace("key 0x13:0x04:300; wait 12; ", "")         # ours opens the stick's lists by itself
        return plan(lay, m, *a, **k)

    deck.plan_snapshot = without_back
if os.environ.get("DECK_FLASH"):
    command = deck.command

    def from_flash(*a, **k):
        argv, env = command(*a, **k)
        i = argv.index("-kernel")
        argv[i:i + 2] = "-drive", "if=pflash,format=raw,file=%s,snapshot=%s" % (
            os.environ["DECK_FLASH"], "off" if os.environ.get("DECK_FLASH_KEEP") else "on")
        return argv, dict(env, MAIN_IMAGE=os.environ["DECK_FLASH"])

    deck.command = from_flash
sys.argv = ["launcher", "start"]
runpy.run_module("launcher", run_name="__main__")
