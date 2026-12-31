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
        .long   _ui_fault               /* first of all when the processor cannot go on, see rescue.c */
        .long   _ui_rescued             /* what is noted of that */
        .long   _ui_read                /* plain C, in place of the analysis loader for everybody else */
        .long   _ui_give                /* plain C, in place of what gives memory back, see heap.c */
        .long   _ui_late                /* what that has put aside */
        .long   _ui_words               /* plain C, in place of what takes a text out of the database */
        .long   _ui_taken               /* plain C, in place of what asks whether the sound processor has taken a command, see sound.c */
        .long   _ui_stopped             /* how often that had to help */
        .long   _ui_marks               /* plain C, in place of what fills the table of cues and loops, see wave.c */
        .long   _ui_time                /* plain C, in place of what tells the time before and after a picture, see pace.c */
        .long   _ui_passed              /* plain C, in place of what tells the screen's timers how long a picture was */
        .long   _ui_category            /* plain C, in place of what reads a stick's categories one by one, see lists.c */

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

/* int ui_safely(u32 *way, void (*f)(u32, u32), u32 a, u32 b): f(a, b), and 0; or 1 if the processor could not go on in it. *way is
 * where the stack was, as long as f runs. See rescue.c */
        .text
        .global _ui_safely
        .align 2
_ui_safely:
        mov.l   r8,@-r15
        mov.l   r9,@-r15
        mov.l   r10,@-r15
        mov.l   r11,@-r15
        mov.l   r12,@-r15
        mov.l   r13,@-r15
        mov.l   r14,@-r15
        sts.l   mach,@-r15
        sts.l   macl,@-r15
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   r15,@r4
        mov     r6,r4
        jsr     @r5
        mov     r7,r5
        mov     #0,r0
        mov.l   @r15+,r4
        mov.l   r0,@r4
        lds.l   @r15+,pr
        rts                             /* f has put r8 to r14 back itself */
        add     #36,r15
        .global _ui_out
_ui_out:
        mov     #1,r0                   /* from the middle of f: it has not */
        mov.l   @r15+,r4
        mov     #0,r1
        mov.l   r1,@r4
        lds.l   @r15+,pr
        lds.l   @r15+,macl
        lds.l   @r15+,mach
        mov.l   @r15+,r14
        mov.l   @r15+,r13
        mov.l   @r15+,r12
        mov.l   @r15+,r11
        mov.l   @r15+,r10
        mov.l   @r15+,r9
        rts
        mov.l   @r15+,r8

/* void ui_loader(files_t *f, u32): the firmware's analysis loader, for ui_safely(). Not in C, for ui_rescue() has to know where on the
 * stack the loader has its own things: it starts 12 below where ui_safely() had it */
        .global _ui_loader
        .align 2
_ui_loader:
        sts.l   pr,@-r15
        mov.l   r4,@-r15
        mov.l   @(16,r4),r0
        mov.l   r0,@-r15
        mov.l   @(4,r4),r5
        mov.l   @(8,r4),r6
        mov.l   @(12,r4),r7
        mov.l   1f,r0
        jsr     @r0
        mov.l   @r4,r4
        add     #4,r15
        mov.l   @r15+,r4
        mov.l   r0,@(20,r4)
        lds.l   @r15+,pr
        rts
        nop
        .align 2
1:      .long   0x094537EC

/* called where the firmware stops everything, with its other set of r0 to r7 and no interrupts, on the stack of the task it was */
        .global _ui_fault
        .align 2
_ui_fault:
        sts.l   pr,@-r15
        mov.l   1f,r0
        jsr     @r0
        nop
        lds.l   @r15+,pr
        tst     r0,r0
        bf      4f
        mov.l   2f,r0
        jmp     @r0                     /* not ours: the firmware's own */
        nop
4:      mov     r0,r15
        mov.l   3f,r0
        mov.l   @r0,r0
        ldc     r0,spc
        rte
        nop
        .align 2
1:      .long   _ui_rescue
2:      .long   0x094B961C
3:      .long   _ui_back
