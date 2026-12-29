/* pads.c -- PERFORM: hot cues, loops and jumps under the waveform (part of ui.c).
 *
 * It takes the lower rows of the waveform's box and nothing else: title, the
 * other player, time, tempo and the whole track stay, and the waveform goes on
 * in the rows above. The upper pads are the eight hot cues, all of them, the
 * lower ones loops or jumps: three pages, as every pad is drawn in the picture.
 *
 * A pad is a key for the firmware. Its own buttons have a function each that
 * notes "this key is down" for as long as the finger is on them, and what comes
 * then (quantize, slip, a full list of cues) is the firmware's business. A finger on
 * one of our pads is moved to where the original has MEMORY, and that button's
 * function, ours now, notes the pad's key in place of MEMORY's. */
#define HOTS(k)   (0x0D5ADF60u + 0x6Cu * (k))       /* what is on pad k, 1..8. Not always this track's: with AUTO LOAD off those of the one before stay */
#define HOTSTATE  4u                /* 0 nothing, 1 a hot cue, 2 the track has one: it comes when the pad is touched, 3 it is coming */
#define HOTCOLOUR 0x14u             /* blue << 16 | green << 8 | red, in state 1 */
#define MEMORYKEY 0x09550C36u       /* (x, y): MEMORY's own function */
#define KEYHOT    0x09542AFCu       /* (0, 1..8, 1): hot cue A..H is down */
#define KEYLOOP   0x09542A90u       /* (0, length, 1): the numbers are not LOOPSIZE's */
#define KEYJUMP   0x09542B48u       /* (0, 2 * size + forward, 1): 1 << size beats, 32 only with tryui.py's JUMPS */
#define KEYDELETE 0x09542AC0u       /* (0, 1, 1): the hot cues' DELETE; again: off; held: CALL, for the track's own ones */

#define PAD_LOOP   0xBAC2u
#define FRAME      0xDF1Bu
#define PAD_DELETE 0xC0E3u
#define MOSTPADS 24u
#define PAINTED  0x10000u           /* how a pad looks: its colour, or as in the picture; dark letters; a finger on it */
#define DARK     0x20000u
#define PRESSED  0x40000u
#define WAITS    0x80000u           /* its letter is orange: it can be called */
static u32 pad_look[MOSTPADS];

static u32 pad_wants(const hit_t *h)
{
    u32 l = h == held ? PRESSED : 0;
    if (h->byte == P_HOT) {
        u32 s = R32(HOTS(h->mask) + HOTSTATE), c = R32(HOTS(h->mask) + HOTCOLOUR);
        if (s == 1u) return l | PAINTED | DARK | opaque((c << 8 & 0xF800u) | (c >> 5 & 0x7E0u) | (c >> 19 & 31u));
        return s == 2u || s == 3u ? l | WAITS : l;
    }
    if (h->byte == P_LOOP && R8(LOOPON) == 1 && R32(LOOPSIZE) == h->wide) return l | PAINTED | PAD_LOOP;
    if (h->byte == P_HOTPLAY && R32(DELETING) != 1u) return l | PAINTED | DARK | (R32(DELETING) ? ORANGE : FRAME);
    if (h->byte == P_HOTDELETE && R32(DELETING) == 1u) return l | PAINTED | PAD_DELETE;
    return l;
}

/* its picture has greys only, but for a loop's frame: from the pad's own to its letters', and under it what is around it */
static void pad_paint(const page_t *s, const hit_t *h, u32 l)
{
    u16 map[64];
    u32 k = h->byte, own = k == P_LOOP ? 6u : k == P_HOTPLAY || k == P_HOTDELETE ? 0 : 12u, top = k == P_HOT ? 37u : 63u;
    u16 fill = (u16)(l & PAINTED ? l : own << 5 | (own >> 1) * 0x801u), ink = l & DARK ? 0 : l & WAITS ? ORANGE : k == P_HOT && !(l & PAINTED) ? 0x94B2u : 0xFFFFu;
    if (l & PRESSED) fill = mix(fill, 0xFFFF, 4);
    for (u32 g = 0; g < 64u; g++) map[g] = g < own ? mix(0, fill, g * 15u / own) : mix(fill, ink, g >= top ? 15u : (g - own) * 15u / (top - own));
    rows(BLOB + s->pic, h->box[0], h->box[1], h->box[2], h->box[3], l ? map : 0);
}

static void pads_paint(u32 turned)
{
    const page_t *s = sheet(ui_page);
    const hit_t *h = (const hit_t *)(BLOB + s->hits);
    for (u32 i = 0; i < s->nhits && i < MOSTPADS; i++, h++) {
        if (h->kind != PAD || (!turned && (i ^ ui_count[0]) & 1u)) continue;       /* every other one in a picture: soon enough */
        u32 l = pad_wants(h);
        if (turned) pad_look[i] = 0;                /* it is as in the picture */
        if (l == pad_look[i]) continue;
        pad_look[i] = l;
        pad_paint(s, h, l);
    }
}

/* in place of MEMORY's own function, in the task that looks at the touch screen */
static void pad_now(u32 f, u32 which) { ((void (*)(u32, u32, u32))f)(0, which, 1); }
u32 ui_pad(int x, int y)
{
    const hit_t *h = held;
    u32 f = !h || h->kind != PAD ? 0 : h->byte == P_HOT ? KEYHOT : h->byte == P_LOOP ? KEYLOOP : h->byte == P_JUMP ? KEYJUMP : h->byte == P_HOTDELETE ? KEYDELETE : 0;
    if (!f || ui_on == ASIDE) return ((u32 (*)(int, int))MEMORYKEY)(x, y);
    SAFELY(IN_PAD, pad_now, f, h->mask);
    return 1;
}
