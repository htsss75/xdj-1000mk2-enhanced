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
#define PAD_DELETE 0xC0E3u
#define MOSTPADS 24u
#define PAINTED  0x10000u           /* how a pad looks: its colour (a hot cue's: its bar's), or as in the picture; dark letters; a finger on it */
#define DARK     0x20000u
#define PRESSED  0x40000u
#define WAITS    0x80000u           /* its letter is orange: it can be called */
static u32 pad_look[MOSTPADS];

static u32 pad_wants(const hit_t *h)
{
    u32 l = h == held ? PRESSED : 0;
    if (h->byte == P_HOT) {
        u32 s = R32(HOTS(h->mask) + HOTSTATE), c = R32(HOTS(h->mask) + HOTCOLOUR);
        if (s == 1u) return l | PAINTED | opaque((c << 8 & 0xF800u) | (c >> 5 & 0x7E0u) | (c >> 19 & 31u));
        return s == 2u || s == 3u ? l | WAITS : l;
    }
    if (h->byte == P_LOOP && R8(LOOPON) == 1 && R32(LOOPSIZE) == h->wide) return l | PAINTED | PAD_LOOP;
    if (h->byte == P_HOTPLAY && R32(DELETING) != 1u) return l | PAINTED | DARK | (R32(DELETING) ? T->orange : T->frame);
    if (h->byte == P_HOTDELETE && R32(DELETING) == 1u) return l | PAINTED | PAD_DELETE;
    return l;
}

/* a hot cue's pad. The picture has an empty one, and its greys tell what is what (design.py's empty()): the odd ones up to 17
 * are the frame, from the black around it on, the even ones from 6 to 24 go from the ground to the letter. With a cue on it
 * there is no frame but a bar of its colour, and the letter is in the middle of what is left under that */
#define BAR_HIGH   9
#define ROUND      5                /* the rows with the round corners */
#define LETTERDOWN 4
static void hot_paint(const page_t *s, const hit_t *h, u32 l)
{
    u16 map[64], bar[64];
    u16 edge = T->line, ground = T->panel, colour = (u16)l, ink = l & PAINTED ? T->ink : l & WAITS ? T->orange : T->dim, finger = light ? 0 : 0xFFFF;
    if (l & PAINTED) edge = ground = T->button;
    if (l & PRESSED) edge = mix(edge, finger, 4), ground = mix(ground, finger, 4), colour = mix(colour, finger, 4);
    for (u32 g = 0; g < 64u; g++) {
        u32 frame = g & 1u && g < 18u;
        map[g] = frame ? mix(T->body, edge, g * 15u / 17u) : g < 6u ? T->body : mix(ground, ink, g >= 24u ? 15u : (g - 6u) * 15u / 18u);
        bar[g] = frame ? mix(T->body, colour, g * 15u / 17u) : g < 6u ? T->body : colour;
    }
    u32 pic = BLOB + s->pic;
    int x0 = h->box[0], y0 = h->box[1], x1 = h->box[2], y1 = h->box[3];
    if (l & PAINTED) {
        rows(pic, x0, y0, x1, y0 + BAR_HIGH, bar);
        moved(pic, x0, y0 + BAR_HIGH, x1, y1 - ROUND, map, LETTERDOWN);
        y0 = y1 - ROUND;
    }
    rows(pic, x0, y0, x1, y1, l ? map : 0);
}

/* the others: greys only, but for a loop's frame, from the pad's own to its letters', and under it what is around it.
 * What is a little darker than a loop's pad is next to its frame, not around it */
static void pad_paint(const page_t *s, const hit_t *h, u32 l)
{
    u16 map[64];
    u32 k = h->byte, own = k == P_LOOP ? 6u : k == P_HOTPLAY || k == P_HOTDELETE ? 0 : 12u;
    u16 fill = (u16)(l & PAINTED ? l : k == P_LOOP ? T->panel : own ? T->button : T->body), ink = l & DARK ? T->body : l & PAINTED ? 0xFFFFu : T->ink;
    if (l & PRESSED) fill = mix(fill, light ? 0 : 0xFFFF, 4);
    for (u32 g = 0; g < 64u; g++) map[g] = g < own ? k == P_LOOP && g ? fill : mix(T->body, fill, g * 15u / own) : mix(fill, ink, (g - own) * 15u / (63u - own));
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
        (h->byte == P_HOT ? hot_paint : pad_paint)(s, h, l);
        menu_mend(h->box[0], h->box[1], h->box[2], h->box[3]);
    }
}

/* what the menu was over, all at once */
static void pads_again(int x0, int y0, int x1, int y1)
{
    const page_t *s = sheet(ui_page);
    const hit_t *h = (const hit_t *)(BLOB + s->hits);
    if (y0 < s->top) y0 = s->top;
    if (y0 >= y1) return;
    rows(BLOB + s->pic, x0, y0, x1, y1, 0);
    for (u32 i = 0; i < s->nhits && i < MOSTPADS; i++, h++) {
        if (h->kind != PAD || h->box[0] >= x1 || h->box[2] <= x0 || h->box[1] >= y1 || h->box[3] <= y0) continue;
        pad_look[i] = pad_wants(h);
        (h->byte == P_HOT ? hot_paint : pad_paint)(s, h, pad_look[i]);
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
