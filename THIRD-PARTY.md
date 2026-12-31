# Third-party notices

This repository is under the MIT License ([LICENSE](LICENSE)), except for these parts, which keep their own:

| Part | Licence |
|---|---|
| [exfat/](exfat/) | GNU GPL, version 2 only |
| [keyshift/](keyshift/) | GNU GPL, version 2 or later |
| [tools/insncount.c](tools/insncount.c), [tools/emulator-covers.patch](tools/emulator-covers.patch) | GNU GPL, version 2 or later |
| [deck/fonts/Cabin-VF.ttf](deck/fonts/Cabin-VF.ttf) | SIL Open Font License 1.1 |
| [deck/fonts/texgyreheros-regular.otf](deck/fonts/texgyreheros-regular.otf), [texgyreheros-bold.otf](deck/fonts/texgyreheros-bold.otf) | GUST Font License |
| [deck/fonts/DejaVuSans.ttf](deck/fonts/DejaVuSans.ttf) | Bitstream Vera and Arev licences |

## XDJ Mod Studio

The way `deck/ui.c` and `deck/entry.S` take over the screen follows <https://github.com/inter55/xdj-mod-studio> (commit 7c026eccdd539c3b39e74a4271e4a35afbe4d25e).

    MIT License

    Copyright (c) 2026 XDJ-700 Mods contributors

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

## exFAT layer

The folder [exfat/](exfat/) is under the GNU GPL, version 2 only, unlike the rest of this repository. Its sources are by Audi Étoffe (<https://github.com/AudiEtoffe/xdj-1000mk2-firmware-patcher>) and spotdgtl (<https://github.com/spotdgtl/xdj-1000mk2-plus>, commit 4d1fc46), with corrections of ours. See [exfat/README.md](exfat/README.md) and [exfat/LICENSE](exfat/LICENSE). Whoever passes on a firmware with this layer in it has to pass on its source too, under that licence.

## Key shift

The folder [keyshift/](keyshift/) is under the GNU GPL, version 2 or later, unlike the rest of this repository. It is made after the mod `key_shift` of [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu) (commit ce2169e), which is under that licence. See [keyshift/README.md](keyshift/README.md) and [keyshift/LICENSE](keyshift/LICENSE). Whoever passes on a firmware with it has to pass on its source too, under that licence.

## QEMU

`tools/insncount.c` is a plugin for QEMU and builds against its headers. It is under the GNU GPL, version 2 or later, unlike the rest of this repository, and nothing on the player uses it.

`tools/emulator-covers.patch` changes a file of [cdj-nxs2-qemu](https://github.com/Stijn-Jacobs/cdj-nxs2-qemu) (commit ce2169e), which is under the GNU GPL, version 2 or later. The patch is under the same licence.

## Cabin

`deck/fonts/Cabin-VF.ttf` is under the SIL Open Font License 1.1: [deck/fonts/Cabin-OFL.txt](deck/fonts/Cabin-OFL.txt).

## TeX Gyre Heros

`deck/fonts/texgyreheros-regular.otf` and `texgyreheros-bold.otf`, by the GUST e-foundry (<https://www.gust.org.pl/projects/e-foundry/tex-gyre/heros>), are under the GUST Font License: [deck/fonts/TeXGyreHeros-GUST.txt](deck/fonts/TeXGyreHeros-GUST.txt). The files are as they were published.

## DejaVu Sans

`deck/fonts/DejaVuSans.ttf` (<https://dejavu-fonts.github.io>) is under the licences of Bitstream Vera and Arev: [deck/fonts/DejaVu-LICENSE.txt](deck/fonts/DejaVu-LICENSE.txt). The stars, hearts and arrows come from it.
