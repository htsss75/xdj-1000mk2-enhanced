# XDJ-1000MK2 enhanced

A new playing screen for the Pioneer DJ XDJ-1000MK2, in the style of the CDJ-1500X, built feature by feature on top of the official 1.45 firmware.

![The new playing screen, in the emulator](docs/screen.png)

> [!WARNING]
> Early work, emulator only. Nothing here has run on a real player, and there is no update file to install.

## State

| Works | Not yet |
|---|---|
| Title, length, track number, remaining time, tempo, tempo range, BPM as played | Touch: the drawn buttons do nothing, the original (now invisible) touch areas still answer |
| QUANTIZE, SLIP, SYNC and MASTER TEMPO lamps | MASTER lamp, player number, key, "Bars" counters, cover |
| Messages from the firmware, such as "SYNC ON" | 3-band waveforms: the original blue ones are moved and stretched |
| Other screens (BROWSE, INFO, PERFORM) keep their original look | A patched `.UPD` for a real player |

The tempo readout was checked through SYNC only, because the emulator does not simulate the tempo slider.

## How it works

The firmware draws its screens with command lists for the SH7724's 2D engine. Two pointers in the firmware are changed to go through our code ([deck/entry.S](deck/entry.S)). On the playing screen, [deck/ui.c](deck/ui.c) then:

1. removes the commands that draw the original buttons and labels;
2. paints our picture once, then only the values that changed;
3. moves the live waveforms into our layout.

[deck/design.py](deck/design.py) draws the layout and packs it, with its fonts, into one file for the deck.

## Try it

There is no one-step setup yet. You need:

- the official 1.45 update from Pioneer DJ. **It is not included here, and must not be added to this repository**;
- [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu) in `work/cdj-nxs2-qemu`, set up for the XDJ-1000MK2, with a Python environment in `.venv` (numpy, pillow, capstone) and a saved point named `loaded` with a track playing;
- GCC for `sh-elf`, with its libgcc, in `work/sh-tools`;
- macOS, for Helvetica Neue. On another system, change `HN` and `FACE` in `deck/design.py`.

```sh
PY=work/cdj-nxs2-qemu/.venv/bin/python
deck/build.sh                        # code   -> work/run/ui.bin
$PY deck/design.py work/run/ui.blob  # layout -> work/run/ui.blob
$PY tools/tryui.py                   # load both into the emulator, picture in work/run/ui.png
```

`tools/` also has what was used to find the firmware's variables: `deck.py` (drive the emulator), `fw.py` (disassemble), `catch.py` (breakpoints), `states.py` (find on/off flags) and `checkui.py` (picture every screen).

## Credits

- [XDJ Mod Studio](https://github.com/inter55/xdj-mod-studio): the display list method and the 1500X look on the XDJ-700.
- [xdj-1000mk2-plus](https://github.com/spotdgtl/xdj-1000mk2-plus): the project that inspired this one.
- [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu): the emulator.

Licences of the parts used are in [THIRD-PARTY.md](THIRD-PARTY.md).

Not affiliated with or endorsed by AlphaTheta or Pioneer DJ. Their product names are used only to say what this is for.
