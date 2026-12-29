#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Build what the key shift adds to the sound processor's program: build.sh [OUTDIR]   (default work/run) -> keyshift.bin
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=${ROOT:-$(dirname "$HERE")}
T=$ROOT/work/tic6x-tools/bin/tic6x-elf; OUT=${1:-$ROOT/work/run}
cd "$HERE"
"$T-gcc" -O2 -march=c674x -ffast-math -ffreestanding -fno-builtin -msdata=none -nostdlib -Wall -Wextra -Werror -Wl,-T,keyshift.ld \
  -o "$OUT/keyshift.elf" hooks.S shift.c
"$T-objcopy" -O binary -j .all "$OUT/keyshift.elf" "$OUT/keyshift.bin"

# and what puts it into a running emulator, see tools/dspload.c
SH=$ROOT/work/sh-tools/bin/sh-elf
"$SH-gcc" -m4-nofpu -mrenesas -ml -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -nostdlib -Wl,-e,_load -Wl,--section-start=.entry=0x0A080000 \
  -Wl,--defsym=_list=0x0A080100 -Wl,-Ttext=0x0A0800F0 -o "$OUT/dspload.elf" "$ROOT/tools/dspload.c"
"$SH-objcopy" -O binary -j .entry --pad-to 0x0A080100 "$OUT/dspload.elf" "$OUT/dspload.bin"
ls -l "$OUT/keyshift.bin" | awk '{print $5, "bytes"}'
