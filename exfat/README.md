# exFAT layer

Lets the XDJ-1000MK2 read exFAT sticks and save hot cues and memory points to them. The official firmware only knows FAT.

This folder is **GPL-2.0-only** ([LICENSE](LICENSE)), unlike the rest of the repository. A firmware image that contains it can only be passed on under the terms of that licence.

## Where it comes from

| Files | Origin |
|---|---|
| `src/`, `shinc/`, `LICENSE` | [xdj-1000mk2-plus](https://github.com/spotdgtl/xdj-1000mk2-plus), folder `exfat-layer`, commit `4d1fc46` (1.3.4), **not changed** |
| `entry.S`, `build.sh`, this file | written for this repository |

The layer was written by Audi Étoffe for the [XDJ-1000MK2 Firmware Patcher](https://github.com/AudiEtoffe/xdj-1000mk2-firmware-patcher) and extended by spotdgtl, among other things with the saving. Each source file says at its top who changed what, and when.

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

`build.sh` makes one block of 38 KB. It and its spare memory go to `0x0A050000`–`0x0A080000`, which is free in the emulator; that is not checked on a player yet. Memory for folders comes from the firmware's heap, 256 KB at most.

## Cost

In the emulator, on the same tracks: about 600 instructions per picture while playing (of 2.9 million), and 1.1 to 1.4 million more to load a track (of 400 million). A stick whose files are whole needs no more reads than the same one in FAT32.

## Limits

- Firmware updates still need a FAT stick, says the project it comes from.
- Files of 4 GB and more are not shown.
- New files can only have plain ASCII names; saving under another name fails.
- As with any stick: do not pull it out while the player is saving.
