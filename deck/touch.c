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
 * a press that opens another screen must not go on there as a second one.
 * INFO is held for LINK INFO: that is a page of ours, see cards.c.
 *
 * While the firmware shows a message in its blue box, a finger closes that, as on the original, and does nothing else.
 * One that stays all the same is not in the way: the next finger is for our buttons again. */
#define CALIBRATE 0x0950D29Cu       /* (&x, &y): raw to pixels, in place; outside 1..799, 1..479 = no finger */
#define PANEL     0x09248BE4u       /* the first thing the panel report's decoder calls */
#define REPORT    0x0D5C4938u       /* the report it is about to decode */
#define DELETING  0x0D5AE750u       /* 1: a finger on a hot cue deletes it; 2: hot cues can be called */

enum { SPOT = 1, KEY = 2, STRIP = 3, CHOICE = 4, PAGE = 5, EYE = 6, SHIFT = 7, PAD = 8, LIST = 9, FILTERS = 10, THREE = 11 };
enum { ROW = 1, CATEGORIES, SCROLL, ORDER };                                 /* what of a list, the same; see drive.c */
enum { F_FUNNEL = 1, F_ON, F_CHECK, F_BPM, F_RANGE, F_KEY, F_RATING, F_COLOUR, F_MASTER };        /* what of TRACK FILTER, as in design.py; see filter.c */
enum { P_HOT = 1, P_LOOP, P_JUMP, P_HOTPLAY, P_HOTDELETE, P_ASDRAWN };         /* the pads, as in design.py; see pads.c */

#define LONG  700u                  /* ms, for a button that opens a page of ours when it is held */
#define AGAIN 120u                  /* so long the original's button is pressed when it was not held */

static const hit_t *volatile held;  /* the button under the finger */
static u32 pen;                     /* 0 no finger, 1 not for us, 2 ours */
static u32 down;                    /* since when, ms */
static int tip_down(const hit_t *h, int x, int y);          /* a finger on a list, see drive.c */
static void tip_at(int x, int y);
static void tip_up(void);
static int way_touch(int *x, int *y);
static void way_from(const hit_t *h);
static u32 filter_button(void);
static void filter_tap(void);
static void filter_down(const hit_t *h, u32 now);
static int pressing(int *x, int *y);
static int window(void);
static const hit_t *menu_open(const hit_t *h), *menu_down(int x, int y), *menu_move(const hit_t *h, int x, int y);         /* see menu.c */
static void menu_choose(u32 what);
static int nothing_told(void);                              /* see lists.c */
static void info_from_list(void);                           /* see menu.c */
static const hit_t *late;           /* a button that was left before it opened a page: pressed for the firmware now */

static const hit_t aside = {.kind = SPOT, .x = 400, .y = 240};          /* nothing of the original's is there */
static u32 closed;                  /* the message a finger was for */
static u32 message(void) { u32 id = R32(MESSAGE); return id - 0x64u <= 0x40u ? id : 0; }

static u32 beneath(void) { return screen() == 2u ? 0 : pads; }      /* what is seen when a page closes */

/* The pads close. On the original that ends the deleting of hot cues: here this same touch counts as one on
 * DELETE too, which does it */
static void pads_off(void)
{
    const page_t *s = sheet(pads);
    const hit_t *h = (const hit_t *)(BLOB + s->hits);
    for (u32 i = 0; i < s->nhits && R32(DELETING) == 1; i++, h++) if (h->kind == PAD && h->byte == P_HOTDELETE) { held = h; break; }
    pads = 0;
}

static void touched(u32 xs, u32 ys)
{
    int *x = (int *)xs, *y = (int *)ys;
    int px = *x, py = *y;
    if (px <= 0 || px >= 800 || py <= 0 || py >= 480) {
        const hit_t *h = held;
        if (pen && h && h->kind == SPOT && h->byte) {
            if (nothing_told() && R32(TRACKID)) info_from_list();       /* that of the loaded track then */
            else { late = h; down = R32(CLOCK); }
        }
        if (pen && h && h->kind == LIST) tip_up();
        if (pen && h && h->kind == FILTERS && h->byte == F_FUNNEL) filter_tap();
        if (pen && h && h->kind == THREE && h->byte) menu_choose(h->byte);
        pen = 0; held = 0;
        if (!message()) closed = 0;
        if (way_touch(x, y) || !late) return;
        if (!screen() || R32(CLOCK) - down > AGAIN) late = 0; else { *x = late->x; *y = late->y; }
        return;
    }
    late = 0;
    if (pressing(x, y)) { if (!pen) { pen = 2; held = 0; } return; }        /* a finger meanwhile does nothing */
    if (!pen) {
        u32 page = ui_page, now = screen();     /* once: the drawing task may turn them at any time */
        const page_t *s = sheet(page);
        const view_t *v = &B->view[now == 2u];
        int on = page && py >= s->top && py < (now == 2u ? v->over[1] : s->rows);
        down = R32(CLOCK);
        const hit_t *h = (const hit_t *)(BLOB + (on ? s->hits : v->hits)), *end = h + (on ? s->nhits : v->nhits);
        pen = 1;
        if (!now || (now == 2u && py >= KEYS_TOP && typing())) return;          /* a finger on the firmware's keyboard */
        pen = 2;
        u32 said = message();
        if (said && said != closed) { closed = said; held = &aside; h = end; }
        if (passing()) h = end;                 /* what is seen are not the buttons of this screen */
        if (menu_want && h < end) { held = menu_down(px, py); h = end; }
        for (; h < end; h++) {
            if (px < h->area[0] || px >= h->area[2] || py < h->area[1] || py >= h->area[3]) continue;
            if (h->kind == FILTERS && h->byte == F_FUNNEL && !filter_button()) break;
            if (h->kind == CHOICE) page_ask = 0x10000u | (u32)h->byte << 8 | h->mask;   /* done at once, by the drawing task */
            else if (h->kind == PAGE) {
                u32 to = h->mask == PADS + 4u ? jumps_last : h->mask;
                if (to == PADS + 3u) { if (pads) pads_off(); else pads = pads_last; }
                else if (to >= PADS) pads = pads_last = to;
                if (pads > PADS) jumps_last = pads;
                page_want = h->mask && h->mask < PADS ? h->mask : beneath();         /* what is closed was over the pads, or over nothing */
            }
            else if (h->kind == EYE) hidden = !hidden;
            else if (h->kind == SHIFT) {
                shift.ask = h->mask;                    /* its buttons are where the pads are */
                if (pads) { pads_off(); page_want = 0; }
            } else if (h->kind == THREE) held = menu_open(h);
            else if (h->kind != LIST || tip_down(h, px, py)) held = h;
            if (h->kind == SPOT) way_from(h);
            if (h->kind == FILTERS) filter_down(h, down);
            break;
        }
    }
    if (pen == 1) return;
    const hit_t *h = held;
    if (h && h->kind == LIST) tip_at(px, py);
    if (!h || h->kind == KEY || h->kind == LIST || h->kind == FILTERS || h->kind == THREE) {        /* the firmware's button here is not to be seen */
        *x = *y = 0;
        if (h && h->kind == THREE) held = menu_move(h, px, py);
        if (h && h->kind == FILTERS && h->byte == F_FUNNEL && R32(CLOCK) - down > LONG) { page_want = FILTER; held = 0; }
        return;
    }
    if (h->kind == SPOT && h->byte) {                       /* the original does the one at once and the other after a second. Here */
        *x = *y = 0;                                        /* it opens its own screen when the finger leaves, or our page */
        if (R32(CLOCK) - down > LONG) { page_want = h->byte; held = 0; }
        return;
    }
    *x = h->x; *y = h->y;
    if (h->kind == STRIP) {                                 /* needle search: along the overview */
        int w = h->box[2] - h->box[0], at = px - h->box[0];
        at = at < 1 ? 1 : at > w ? w : at;
        *x += at * h->wide / w;
    }
}

void ui_touch(int *x, int *y)
{
    ((void (*)(int *, int *))CALIBRATE)(x, y);
    if (ui_on != ASIDE) SAFELY(IN_TOUCH, touched, x, y);
}

/* the look of a pressed button: lighter, for as long as the finger is on it. In the light theme a little nearer to grey, which shows on all of them */
static const hit_t *glowing, *stale;        /* stale: a finger is still on it, but it was a button of the screen before this one */

static void unglow(void)            /* before the values and lamps are looked at */
{
    const hit_t *g = glowing;
    if (stale != held) stale = 0;
    if (!g || g == held) return;
    glowing = 0;
    picture(g->box[0], g->box[1], g->box[2], g->box[3]);
    refresh(g->box[0], g->box[1], g->box[2], g->box[3]);
#define MEETS(a0, b0, a1, b1) ((a0) < g->box[2] && (a1) > g->box[0] && (b0) < g->box[3] && (b1) > g->box[1])
    const lamp_t *l = (const lamp_t *)(BLOB + V->lamps);
    for (u32 i = 0; i < V->nlamps && i < MAXL; i++, l++) {
        if (!SHOWN(i) || !MEETS(l->x, l->y, l->x + l->w, l->y + l->h)) continue;
        picture(l->x, l->y, l->x + l->w, l->y + l->h);      /* all of it: it may be larger than the button */
        shown[i >> 5] &= ~(1u << (i & 31u));
    }
#undef MEETS
}

static void glow(void)              /* after them */
{
    const hit_t *h = held;
    if (!h || h == glowing || glowing || h == stale || h->kind == THREE || h->kind == STRIP || h->kind == PAD || h->kind == LIST || (h->kind == FILTERS && h->byte != F_FUNNEL)) return;       /* pads, lines and the filter's page do it themselves */
    glowing = h;
    for (int y = h->box[1]; y < h->box[3]; y++)
        for (int x = h->box[0]; x < h->box[2]; x++) L[y * 800 + x] = mix(L[y * 800 + x], light ? 0x8410 : 0xFFFF, 4);
}
