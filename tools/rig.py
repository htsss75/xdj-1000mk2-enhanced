"""Start the emulator's launcher so that every deck finds the same saved points.

The launcher names a saved point after its QEMU options too. Ours differ from
deck to deck (socket paths, a counting plugin) without changing the machine, so
the name is made from the options in DECK_POINT_ARGS instead. deck.py runs this
with the emulator's folder as the current one.
"""
import os
import runpy
import sys

sys.path.insert(0, os.getcwd())
from launcher import deck  # noqa: E402

point_dir = deck.point_dir
deck.point_dir = lambda tmp, argv, env, *a, **k: point_dir(
    tmp, argv, dict(env, MAIN_ARGS=os.environ["DECK_POINT_ARGS"]), *a, **k)
sys.argv = ["launcher", "start"]
runpy.run_module("launcher", run_name="__main__")
