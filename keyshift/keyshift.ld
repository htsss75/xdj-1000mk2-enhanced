/* SPDX-License-Identifier: GPL-2.0-or-later */
/* in a hole of the program that was left erased; nothing in the program points into it */
OUTPUT_FORMAT("elf32-tic6x-le")
ENTRY(_start)
SECTIONS
{
    . = 0xC0059080;
    .all : { *(.hooks) *(.text .text.*) . = ALIGN(8); *(.const .const.* .rodata .rodata.*) . = ALIGN(8);
             *(.data .fardata .fardata.*) *(.bss .far .far.* COMMON) . = ALIGN(8); BYTE(0) . = ALIGN(8); }
    ASSERT(. <= 0xC005A000, "too long for its place")
    /DISCARD/ : { *(.comment) *(.c6xabi.*) }
}
