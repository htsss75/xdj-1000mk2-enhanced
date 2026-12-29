# exFAT layer

Lets the XDJ-1000MK2 read exFAT sticks and save hot cues and memory points to them. The official firmware only knows FAT.

This folder is **GPL-2.0-only** ([LICENSE](LICENSE)), unlike the rest of the repository. A firmware image that contains it can only be passed on under the terms of that licence.

## Where it comes from

| Files | Origin |
|---|---|
| `src/`, `shinc/`, `LICENSE` | [xdj-1000mk2-plus](https://github.com/spotdgtl/xdj-1000mk2-plus), folder `exfat-layer`, commit `4d1fc46` (1.3.4). **Changed here**: `x2f.c`, `x2f.h`, `x2w.c` and `xdj_exfat.c`, see [below](#what-was-changed-here) |
| `entry.S`, `build.sh`, `test/`, this file | written for this repository |

The layer was written by Audi Étoffe for the [XDJ-1000MK2 Firmware Patcher](https://github.com/AudiEtoffe/xdj-1000mk2-firmware-patcher) and extended by spotdgtl, among other things with the saving. Each source file says at its top who changed what, and when.

## What was changed here

What happens when a read fails, memory is refused or the stick is pulled out. `test/faults.c` makes all of that happen on purpose, thousands of times, on this computer; it found these:

- **A wild pointer.** When the memory for a folder was refused, its place in the table kept whatever was there before, and that was used, and freed, later.
- **Zeros over a file.** After a failed read, a place in an existing file could pass for a new one: it was filled with zeros, and the player was told that all was saved.
- **A second file of the same name.** When the read failed inside a name, the file counted as not found, and a new one was made beside it.
- **Free space that was not free.** Short of memory, a sector of the FAT could say "free" for clusters in use.
- **A file cut short.** After one failed read, a file in pieces ended there until the stick was taken out.
- Memory that was read just after it had been freed.

The writer now says "failed" when it could not find something out, and leaves the stick as it is.

**A stack of its own.** The layer ran on the stack of whichever task of the player was reading, and needs up to 1,600 bytes of it. Those stacks were made for the original driver: the task that reads the music ahead had 212 of its 3,072 bytes left, in the emulator. One that runs over writes into its neighbour, and the player crashes at some moment that has nothing to do with it. `xdj_io` now moves to 8 KB of its own for the time of the call (6,500 of them were never used in our runs), and the same task has 660 left. Reads come one at a time, under the driver's lock; should a second one come all the same, it stays on its own stack, as before. FAT sticks do not go through any of this.

**A way out.** When the processor cannot go on in the layer (a bad address), the firmware stops the whole player. `entry.S` now says where the caller's stack is and where to go on: [deck/rescue.c](../deck/rescue.c) goes there, the read has failed, and from then on the layer writes nothing to the stick.

## How it works

The firmware keeps its own FAT driver. Below it, `xdj_io` takes the place of the function that reads and writes sectors: it looks at each new stick, and if that is exFAT, it answers with the sectors of a FAT32 stick that does not exist, made up from the exFAT one as they are asked for. The sound itself goes through as it is. What the firmware writes is turned into the same change on the exFAT stick. On a FAT stick everything goes straight to the original function.

Six words of firmware 1.45 change:

| Address | Was | Now |
|---|---|---|
| `0x09280D60` | `0x09281694` | `xdj_io`: every read and write |
| `0x09281708` | `0x093A52D2` | `xdj_ident`: what is in sector 0? |
| `0x09281714` | `0x093A503C` | `xdj_ident2`: the boot sector |
| `0x0928171C` | `0x093A5008` | `xdj_ident3`: the free space. Also counts it faster on large FAT32 sticks that do not say how much they have |
| `0x09281C70` | `0x092825EC` | `xdj_speed_read`: the speed check at the end of the stick |
| `0x0809B9E0` | `BSD  4.4` | `EXFAT   `: sticks without a partition table |

`build.sh` makes one block of 38 KB. It, its spare memory and its stack go to `0x0A050000`–`0x0A080000`. The firmware leaves that free, see [DEVELOPMENT.md](../docs/DEVELOPMENT.md#in-the-program-itself). Memory for folders comes from the firmware's heap, 256 KB at most.

## Cost

In the emulator, on the same tracks: about 600 instructions per picture while playing (of 2.9 million), and 1.1 to 1.4 million more to load a track (of 400 million). A stick whose files are whole needs no more reads than the same one in FAT32.

## Limits

- Firmware updates still need a FAT stick, says the project it comes from.
- Files of 4 GB and more are not shown.
- New files can only have plain ASCII names; saving under another name fails.
- As with any stick: do not pull it out while the player is saving.
