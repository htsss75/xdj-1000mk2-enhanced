; SPDX-License-Identifier: GPL-2.0-or-later
; hooks.S -- where the sound processor's program comes to shift.c. Each place is one word of the program, see patch.py.
;
; After key_shift by the authors of cdj-nxs2-qemu (mods/key_shift/xdj700/dsp_keyshiftdsp.s).
;
; The program and GCC agree on who keeps what: a function may use a0-a9, a16-a31, b0-b9 and b16-b31. b14 is the
; program's data, b15 the stack, 8 bytes a place, b15 + 4 the first free word.

        .set    SHIFT, 0x1182D07A               ; as in shift.c
        .set    SETTER, 0xC000A48C              ; (a4, MASTER TEMPO on b4, speed a6, b6): the program's, while a track plays
        .set    SETTER_LOAD, 0xC000A160         ; the same when one was loaded
        .set    APPEND, 0xC001CCA8              ; hands a hop's frames on

        .section .hooks,"ax"
        .global _start
_start:                                         ; eight bytes each, patch.py counts on it
        b       .s2     mt
        nop     5
        b       .s2     mt_load
        nop     5
        b       .s2     give
        nop     5
        b       .s2     speed
        nop     5
        b       .s2     take
        nop     5

; in place of a branch to the setter: MASTER TEMPO is on when there is a shift too. The setter does not look at
; a16, b16 and b17; what the program loads into b4 meanwhile is there when this begins
mt_load:
        mvkl    .s2     SETTER_LOAD, b17
        mvkh    .s2     SETTER_LOAD, b17
        b       .s1     either
        nop     5
mt:
        mvkl    .s2     SETTER, b17
        mvkh    .s2     SETTER, b17
either:
        mvkl    .s1     SHIFT, a16
        mvkh    .s1     SHIFT, a16
        ldh     .d1t1   *a16, a16
        nop     4
        b       .s2     b17
        cmpeq   .l2x    0, a16, b16
        xor     .l2     1, b16, b16
        or      .l2     b16, b4, b4
        nop     2

; in place of the call that hands the frames on: before it
give:
        stw     .d2t2   b3, *b15--(8)
        callp   .s2     shift_give, b3
||      mv      .l1x    b14, a4
        ldw     .d2t2   *++b15(8), b3
        mvkl    .s2     APPEND, b17
        mvkh    .s2     APPEND, b17
        nop     2
        b       .s2     b17                     ; it goes back to the program
        nop     5

; called in place of the load of the speed into b6
speed:
        stw     .d2t2   b3, *b15--(8)
        callp   .s2     shift_speed, b3
||      mv      .l1x    b14, a4
        ldw     .d2t2   *++b15(8), b3
        mv      .l2x    a4, b6
        nop     3
        b       .s2     b3
        nop     5

; called in place of the load of the hop into b8. b0, the step, b9 and b31 are needed after it
take:
        stw     .d2t2   b3, *b15--(8)
        stw     .d2t2   b0, *b15--(8)
        stw     .d2t2   b9, *b15--(8)
        stw     .d2t2   b31, *b15--(8)
        callp   .s2     shift_take, b3
||      mv      .l1x    b14, a4
||      mv      .l2     b0, b4
        ldw     .d2t2   *++b15(8), b31
        ldw     .d2t2   *++b15(8), b9
        ldw     .d2t2   *++b15(8), b0
        ldw     .d2t2   *++b15(8), b3
        mv      .l2x    a4, b8
        nop     3
        b       .s2     b3
        nop     5
