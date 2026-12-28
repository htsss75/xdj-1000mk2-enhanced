/* touch.c -- the drawn buttons answer (part of ui.c).
 *
 * The firmware's own buttons are still there, unseen, in their old places. So a
 * finger on one of ours is moved to the original's place, right after the
 * firmware has turned the raw reading into pixels, and everything behind that
 * works as ever: short and long presses, messages, other screens. Buttons that
 * are keys on the player (tempo range, MASTER TEMPO, QUANTIZE) press that key
 * in the panel's report instead.
 *
 * What is under the finger when it comes down stays the target until it leaves:
 * a press that opens another screen must not go on there as a second one. */
#define CALIBRATE 0x0950D29Cu       /* (&x, &y): raw to pixels, in place; outside 1..799, 1..479 = no finger */
#define PANEL     0x09248BE4u       /* the first thing the panel report's decoder calls */
#define REPORT    0x0D5C4938u       /* the report it is about to decode */

enum { SPOT = 1, KEY = 2, STRIP = 3, CHOICE = 4, PAGE = 5, EYE = 6 };

static const hit_t *volatile held;  /* the button under the finger */
static u32 pen;                     /* 0 no finger, 1 not for us, 2 ours */

void ui_touch(int *x, int *y)
{
    ((void (*)(int *, int *))CALIBRATE)(x, y);
    int px = *x, py = *y;
    if (px <= 0 || px >= 800 || py <= 0 || py >= 480) { pen = 0; held = 0; return; }
    if (!pen) {
        const page_t *s = (const page_t *)(BLOB + B->page);
        const hit_t *h = (const hit_t *)(BLOB + (covered(py) ? s->hits : B->hits)), *end = h + (covered(py) ? s->nhits : B->nhits);
        pen = 1;
        if (!active()) return;
        pen = 2;
        for (; h < end; h++) {
            if (px < h->area[0] || px >= h->area[2] || py < h->area[1] || py >= h->area[3]) continue;
            if (h->kind == CHOICE) page_ask = 0x10000u | (u32)h->byte << 8 | h->mask;   /* done at once, by the drawing task */
            else if (h->kind == PAGE) page_want = h->mask;
            else if (h->kind == EYE) hidden = !hidden;
            else held = h;
            break;
        }
    }
    if (pen == 1) return;
    const hit_t *h = held;
    if (!h || h->kind == KEY) { *x = *y = 0; return; }      /* the firmware's button here is not to be seen */
    *x = h->x; *y = h->y;
    if (h->kind == STRIP) {                                 /* needle search: along the overview */
        int w = h->box[2] - h->box[0], at = px - h->box[0];
        at = at < 1 ? 1 : at > w ? w : at;
        *x += at * h->wide / w;
    }
}

u32 ui_panel(void)
{
    const hit_t *h = held;
    if (h && h->kind == KEY) R8(REPORT + h->byte) |= h->mask;
    return ((u32 (*)(void))PANEL)();
}

/* the look of a pressed button: lighter, for as long as the finger is on it */
static const hit_t *glowing;

static void unglow(void)            /* before the values and lamps are looked at */
{
    const hit_t *g = glowing;
    if (!g || g == held) return;
    glowing = 0;
    picture(g->box[0], g->box[1], g->box[2], g->box[3]);
    refresh(g->box[0], g->box[1], g->box[2], g->box[3]);
#define MEETS(a0, b0, a1, b1) ((a0) < g->box[2] && (a1) > g->box[0] && (b0) < g->box[3] && (b1) > g->box[1])
    const lamp_t *l = (const lamp_t *)(BLOB + B->lamps);
    for (u32 i = 0; i < B->nlamps && i < MAXL; i++, l++) {
        if (!SHOWN(i) || !MEETS(l->x, l->y, l->x + l->w, l->y + l->h)) continue;
        picture(l->x, l->y, l->x + l->w, l->y + l->h);      /* all of it: it may be larger than the button */
        shown[i >> 5] &= ~(1u << (i & 31u));
    }
#undef MEETS
}

static void glow(void)              /* after them */
{
    const hit_t *h = held;
    if (!h || h == glowing || glowing || h->kind == STRIP) return;
    glowing = h;
    for (int y = h->box[1]; y < h->box[3]; y++)
        for (int x = h->box[0]; x < h->box[2]; x++) L[y * 800 + x] = mix(L[y * 800 + x], 0xFFFF, 4);
}
