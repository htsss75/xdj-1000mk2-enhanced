"""Start the emulator's launcher so that every deck finds the same saved points.

The launcher names a saved point after its QEMU options too. Ours differ from
deck to deck (socket paths, a counting plugin, a file for the sound) without
changing the machine, so the name is made from the options in DECK_POINT_ARGS
instead. deck.py runs this with the emulator's folder as the current one.

DECK_MAIN=FILE boots this image of the main processor's program in place of the
original one. Only without a saved point: those have the original in them.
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
sys.argv = ["launcher", "start"]
runpy.run_module("launcher", run_name="__main__")
