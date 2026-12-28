# Key shift

Plays a track up to 12 semitones higher or lower at the same tempo. The firmware has no such function; its sound processor, a TI C6747, gets a little code of ours.

This folder is under the **GPL, version 2 or later** ([LICENSE](LICENSE)), unlike the rest of the repository. A firmware image that contains it can only be passed on under the terms of that licence.

## Where it comes from

The way it is done is that of the mod `key_shift` for the XDJ-700 in [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu) (commit `ce2169e`, folder `mods/key_shift/xdj700`): which places in the program to change, and what to do there. The places in the XDJ-1000MK2's program, the code and the tests are written for this repository.

| File | What it is |
|---|---|
| `shift.c`, `hooks.S`, `keyshift.ld`, `build.sh` | the code for the sound processor |
| `patch.py` | the words of its program that change, and a firmware image with them |
| `step.c` | runs this part of the program on a computer, on the emulator's core, for the tests |
| `inflight.py` | looks for places where an interrupt would do harm |

## How it works

MASTER TEMPO makes a track faster or slower without changing its key. With a shift of *n* semitones it is always on, and the sound it gets is read at 2^(n/12) of its speed. That moves key and tempo; MASTER TEMPO then makes up for the tempo. So with a shift the tempo slider does not move the key, whether MASTER TEMPO is lit or not.

The main processor sends the shift in the low half of the sixth word of the block with the tempo, where the original always has 0 ([deck/shift.c](../deck/shift.c)). At 0, what goes to MASTER TEMPO is the same as with the original program, bit for bit.

MASTER TEMPO can make a track twice as fast at most. Beyond that, 12 semitones down at +6 % for example, the tempo stays right and the shift is a little smaller.

Five words of the program change, and 1.7 KB go where it has nothing (`0xC0059080`):

| Address | Was | Now |
|---|---|---|
| `0xC0003470`, `0xC0004230` | branch to the function that turns MASTER TEMPO on or off | first: is there a shift? |
| `0xC001CD5C` | load of the speed | the speed for MASTER TEMPO |
| `0xC001CE54` | load of the number of frames | how many frames of the track it takes; works some of them out |
| `0xC001CD58` | call that hands the frames on | the last of them, then the call |

The sound processor reads its program through a cache, so on a player the words have to be right before the main processor sends the program, at power-on: `patch.py` puts them into the image. In the emulator, [tools/tryui.py](../tools/tryui.py) changes them while it runs. The memory it works in, 24 KB from `0xC0900000`, is used by nothing in the program; that is not checked on a player yet.

## Cost

A step of MASTER TEMPO is 16 frames of sound, 0.36 ms or 109,000 cycles. Without a shift, ours takes about 150 of them at most. With one it takes 400 to 2,100 on average, 9,200 in the worst step. To these comes MASTER TEMPO itself when it is not on anyway. These are cycles on the emulator's core, which does not simulate the cache or the memory's speed.
