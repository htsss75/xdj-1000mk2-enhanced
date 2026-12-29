#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Build the exFAT layer: build.sh [OUTDIR]   (default work/run)
# CODE, ARENA and the stack behind it are free memory in the emulator only; not checked on a player.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=${ROOT:-$(dirname "$HERE")}
SH=$ROOT/work/sh-tools/bin; OUT=${1:-$ROOT/work/run}
CODE=${CODE:-0x0A050000}; ARENA=${ARENA:-0x0A060000}; ARENA_END=${ARENA_END:-0x0A07E000}; STACK_TOP=${STACK_TOP:-0x0A080000}
cd "$HERE"
"$SH/sh-elf-gcc" -std=gnu99 -Os -m4-nofpu -ml -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-pic -fno-stack-protector \
  -ffunction-sections -fdata-sections -fno-tree-loop-distribute-patterns -nostdlib -Ishinc \
  -DXDJ_QUIET -DARENA_LO=${ARENA}u -DARENA_HI=${ARENA_END}u -DSTACK_TOP=${STACK_TOP}u \
  -Wl,--gc-sections -Wl,-e,_exfat_head -Wl,--section-start=.entry=$CODE -Wl,-Ttext=$(printf '0x%X' $((CODE + 0x40))) \
  -Wl,--defsym,_fw_alloc=0x09265F78 -Wl,--defsym,_fw_free=0x09265FBE -Wl,--defsym,_fw_orig_io=0x09281694 \
  -o "$OUT/exfat.elf" entry.S src/xdj_exfat.c src/x2f.c src/exfat_ro.c src/x2w.c src/hx_helpers.c
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data -j .bss --set-section-flags .bss=alloc,load,contents "$OUT/exfat.elf" "$OUT/exfat.bin"
N=$("$SH/sh-elf-objdump" -d "$OUT/exfat.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)[[:space:]]|fpscr|fpul' || true)
[ "$N" = 0 ] || { echo "ERROR: $N floating point instructions, the firmware does not expect any"; exit 1; }
SIZE=$(wc -c < "$OUT/exfat.bin")
[ $((CODE + SIZE)) -le $((ARENA)) ] || { echo "ERROR: $SIZE bytes reach into the arena"; exit 1; }
"$SH/sh-elf-nm" "$OUT/exfat.elf" | grep ' _xdj_'; echo "$SIZE bytes"
