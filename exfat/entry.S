/* SPDX-License-Identifier: GPL-2.0-only
 * See the LICENSE file in this folder. */
/* entry.S -- where the layer's functions are, for the tool that puts it into the
 * player: each takes the place of one pointer word in firmware 1.45 (README.md). */
        .section .entry,"ax"
        .global _exfat_head
        .align 2
_exfat_head:
        .long   0x31304645              /* "EF01" */
        .long   _xdj_io                 /* 0x09280D60, was 0x09281694: every read and write of a disk */
        .long   _xdj_ident              /* 0x09281708, was 0x093A52D2: what is on this stick? sector 0, */
        .long   _xdj_ident2             /* 0x09281714, was 0x093A503C: its boot sector, */
        .long   _xdj_ident3             /* 0x0928171C, was 0x093A5008: its free space */
        .long   _xdj_speed_read         /* 0x09281C70, was 0x092825EC: how fast is it? */
        .long   _xdj_way                /* not 0: it works on its own stack, and this is where the caller's was. When the processor cannot */
        .long   _xdj_lost               /* go on then: put r15 there and go on here. Whoever takes that over does it (deck/rescue.c) */

/* int xdj_on_stack(a, top, f, way): f(a), on another stack; XDJ_LOST if the processor could not go on in it */
        .section .text.xdj_on_stack,"ax"
        .global _xdj_on_stack
        .align 2
_xdj_on_stack:
        mov.l   r8,@-r15
        mov.l   r9,@-r15
        mov.l   r10,@-r15
        mov.l   r11,@-r15
        mov.l   r12,@-r15
        mov.l   r13,@-r15
        mov.l   r14,@-r15
        sts.l   pr,@-r15
        mov.l   r7,@-r15
        mov.l   r15,@r7
        mov     r15,r14                 /* f gives r14 back as it was */
        jsr     @r6
        mov     r5,r15
        mov     r14,r15
1:      mov.l   @r15+,r7
        mov     #0,r1
        mov.l   r1,@r7
        lds.l   @r15+,pr
        mov.l   @r15+,r14
        mov.l   @r15+,r13
        mov.l   @r15+,r12
        mov.l   @r15+,r11
        mov.l   @r15+,r10
        mov.l   @r15+,r9
        rts
        mov.l   @r15+,r8
        .global _xdj_lost
        .align 2
_xdj_lost:
        mov.l   2f,r0
        bra     1b
        nop
        .align 2
2:      .long   0x7FFFFFFF
