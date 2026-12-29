/* entry.S -- our two ways in, each reached by one changed pointer word.
 *
 * ui_entry: in place of the 2D engine's "send this command list" function
 *   (r4 = device, r5 = request). Our C code sees the list first, then the
 *   firmware's own function runs with untouched arguments, or, when ui_flush()
 *   says 1, does not: the caller gets the 1 that means "sent".
 * ui_text: in place of the firmware's text drawing function. ui_text_off()
 *   says 1 while our screen is up and the text would land on it: then nothing
 *   is drawn. Otherwise the firmware's function runs, every register intact. */
        .section .entry,"ax"
        .global _ui_head
        .align 2
_ui_head:
        .long   0x31304B44              /* "DK01" */
        .long   _ui_entry
        .long   _ui_text
        .long   _ui_on
        .long   _ui_count
        .long   _ui_load                /* plain C, in place of the analysis loader */
        .long   _ui_wave                /* plain C, in place of the waveform's painter */
        .long   _ui_touch               /* plain C, in place of the touch screen's calibration */
        .long   _ui_panel               /* plain C, in place of the first call of the key decoder */
        .long   _ui_header              /* plain C, in place of what fills the playing screen's header */
        .long   _ui_page                /* which page of ours is up, 0 none */
        .long   _ui_link                /* plain C, in place of what asks other players about a track */
        .long   _ui_beat                /* plain C, in place of what takes another player's beat */
        .long   _ui_tempo               /* plain C, in place of what sends the tempo to the sound processor */
        .long   _ui_pad                 /* plain C, in place of what the original's MEMORY button does */
        .long   _ui_keys                /* plain C, in place of the last call of the key decoder */
        .long   _ui_section             /* plain C, in place of what reads the start of a section of an analysis file */
        .long   _ui_beats               /* plain C, in place of what reads how many beats a grid has */
        .long   _ui_lend                /* plain C, in place of the analysis loader for six other callers */

        .macro  hook name, func, stock, done
        .global \name
        .align 2
\name:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r5,@-r15
        mov.l   r6,@-r15
        mov.l   r7,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        mov.l   @r15+,r7
        mov.l   @r15+,r6
        mov.l   @r15+,r5
        mov.l   @r15+,r4
        lds.l   @r15+,pr
        tst     r0,r0
        bf      3f
        mov.l   2f,r0
        jmp     @r0
        nop
3:      rts
        mov     #\done,r0
        .align 2
1:      .long   \func
2:      .long   \stock
        .endm

        hook _ui_entry, _ui_flush, 0x096103CC, 1
        hook _ui_text, _ui_text_off, 0x0935F364, 0
