#!/bin/sh
# Build the screen code: build.sh [OUTDIR]   (default work/run)
# -mrenesas: the firmware's compiler expects a function to preserve MACH and MACL.
# CODE and BLOB are free memory in the emulator only; not checked on a player.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=${ROOT:-$(dirname "$HERE")}
SH=$ROOT/work/sh-tools/bin; OUT=${1:-$ROOT/work/run}; CODE=${CODE:-0x0A000000}
cd "$HERE"
"$SH/sh-elf-gcc" -m4-nofpu -mrenesas -mdiv=call-div1 -ml -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -nostdlib \
  -DBLOB=${BLOB:-0x0A090000u} -Wl,-e,_ui_head -Wl,--section-start=.entry=$CODE \
  -Wl,-Ttext=$(printf '0x%X' $((CODE + 0x100))) -o "$OUT/ui.elf" entry.S ui.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data -j .bss --set-section-flags .bss=alloc,load,contents "$OUT/ui.elf" "$OUT/ui.bin"
N=$("$SH/sh-elf-objdump" -d "$OUT/ui.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)[[:space:]]|fpscr|fpul' || true)
[ "$N" = 0 ] || { echo "ERROR: $N floating point instructions, the firmware does not expect any"; exit 1; }
SIZE=$(wc -c < "$OUT/ui.bin")
[ "$SIZE" -le $((0x50000)) ] || { echo "ERROR: $SIZE bytes, the exFAT layer comes after 0x50000"; exit 1; }
"$SH/sh-elf-nm" "$OUT/ui.elf" | grep ' _ui_' ; ls -l "$OUT/ui.bin" | awk '{print $5, "bytes"}'
