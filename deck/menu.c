/* menu.c -- the three lines at the top right and the menu that hangs under them, as on the 1500X (part of ui.c).
 *
 * On the playing screen and on the lists, over whatever is there. It opens when the finger comes down, and closes with a
 * touch on the cross or beside it, with BACK, when the selector is turned or pushed, and when another screen comes.
 * A line does what it says when the finger leaves it; one that slides off it first does nothing.
 *
 * UTILITY is our page of settings, the one of the SHORTCUT button. There is no room for it over the search keyboard: from there it
 * opens on the playing screen. That page has a button for the original's UTILITY, which is its MENU held.
 *
 * The other lines are the firmware's own buttons, pressed as a finger would:
 *  - LINK and REKORDBOX are the buttons of that name, which open the lists of that source;
 *  - LOAD PREVIOUS TRACK is a touch on MENU, on the playing screen only: from a list the way leads there first.
 *
 * The menu that MENU opens over a list (sorting, deleting a playlist or a history, the stick's colour) is no line of it. It comes
 * when the three lines are held there: nothing else on the player empties a history. While such a window is up they are
 * the original's MENU, which closes it.
 *
 * While the menu is up a list under it stands still, a lamp that lights up under it is painted over again, and the waveforms go
 * around it (wave.c). All that is done before the picture goes to the display: nothing flickers, and it costs next to nothing.
 *
 * INFO in a list tells about the chosen track. Where that line is none, a category or a playlist, the original's button does
 * nothing: here it opens INFO of the loaded track, which is a screen that only the playing screen leads to. So the way goes
 * through that one, and back the same way when INFO is closed. The list stays on the display meanwhile, for less than half a second. */
#define M_UTILITY   1u              /* the lines, as in design.py; 0 the square with the cross */
#define M_LINK      2u
#define M_REKORDBOX 3u
#define M_PREVIOUS  4u
#define M_THEIRS    5u              /* the original's menu of a list */
#define M_INFO      6u              /* no line of it: INFO of the loaded track, from a list */
#define M_THE_REST  7u              /* nor this: the original's UTILITY, from our page */
#define IN_UTILITY  6u              /* MODEW */
#define SHORT_WAY   3000u           /* ms: if it is not done by then it will not be */
#define LIT         0x1BBDu         /* a line with a finger on it */

static struct {
    u32 does, since;                /* what was chosen, and when */
    u32 left;                       /* the original's button that closes a list is pressed: since when */
    u32 pressed;                    /* MENU is: since when */
    u32 there;                      /* since when it is the playing screen */
    u32 back;                       /* INFO was opened from this list, 2 or 3: it leads back there */
} menu;

static const page_t *menu_sheet(void) { return (const page_t *)(BLOB + B->menu); }

/* ---- the finger, in the panel's task */
static const hit_t menu_theirs = {.kind = SPOT, .x = MENU_X, .y = MENU_Y};

static const hit_t *menu_open(const hit_t *h)               /* a finger on the three lines */
{
    if (window()) return &menu_theirs;
    if (!menu.does) menu_want = 1;
    return h;
}

static const hit_t *menu_down(int x, int y)                 /* it is up: every finger is for it */
{
    const page_t *s = menu_sheet();
    const hit_t *h = (const hit_t *)(BLOB + s->hits);
    if (menu.does) return 0;
    for (u32 i = 0; i < s->nhits; i++, h++)
        if (x >= h->area[0] && x < h->area[2] && y >= h->area[1] && y < h->area[3] && h->byte) return h;
    menu_want = 0;
    return 0;
}

static void menu_choose(u32 what)
{
    menu.since = menu.there = R32(CLOCK);
    if (R32(MODEW) == 1u) menu.there -= 1000u;              /* it is that screen, and has been */
    menu.left = menu.pressed = 0;
    menu.does = what;
}

static const hit_t *menu_move(const hit_t *h, int x, int y)
{
    if (h->byte) return x >= h->area[0] && x < h->area[2] && y >= h->area[1] && y < h->area[3] ? h : 0;
    if (screen() != 2u || R32(CLOCK) - down <= LONG) return h;
    menu_want = 0;
    menu_choose(M_THEIRS);
    return 0;
}

/* ---- INFO of the loaded track, from a list */
#define SETTLES 200u                /* ms: so long it is the playing screen before a button of it is pressed */
static int passing(void) { return R32(MODEW) == 1u && !window() && (menu.does == M_INFO || menu.back); }

static void info_from_list(void)
{
    u32 from = R32(MODEW);
    if (menu.does) return;
    menu_choose(M_INFO);
    menu.back = from;
}

static void info_back(u32 now)      /* with every report of the panel */
{
    u32 m = R32(MODEW);
    if (menu.does || !menu.back) return;
    if (m == 4u) { menu.there = now; menu.pressed = 0; return; }        /* it is up */
    if (m != 1u || now - menu.there > 1000u) { menu.back = 0; return; }
    if (menu.pressed || now - menu.there < SETTLES || pen) return;
    press_at(menu.back == 3u ? TAGS_X : BROWSE_X, INFO_Y, now);
    menu.pressed = now ? now : 1;                           /* once: BROWSE that is held is SEARCH */
}

static void page_utility(void) { page_want = 0; menu_choose(M_THE_REST); }       /* a button on SHORTCUT */

static void menu_step(u32 now)      /* with every report of the panel */
{
    u32 m = R32(MODEW);
    if (!menu.does) return;
    if (now - menu.since > SHORT_WAY || m == IN_UTILITY) { menu.does = menu_want = 0; return; }
    if (pen) return;                                        /* the finger is still there */
    if (!now) now = 1;
    if (menu.does == M_UTILITY && !shown_keys) {
        page_want = 1;
        menu.does = menu_want = 0;
    } else if (menu.does == M_INFO && m == 4u) {
        menu.does = 0;
        menu.there = now;
    } else if (menu.does == M_THEIRS) {
        press_at(MENU_X, MENU_Y, now);
        menu.does = 0;
    } else if (menu.does == M_LINK || menu.does == M_REKORDBOX) {
        press_at(USB_X, menu.does == M_LINK ? LINK_Y : REKORDBOX_Y, now);
        drive.to = -1; way.what = order.what = 0;           /* no other way any more */
        way.far = 1;
        menu.does = menu_want = 0;
    } else if (menu.does == M_THE_REST) {
        if (menu.pressed) return;
        press_at(MENU_X, MENU_Y, now);
        press.lasts = 1000;                                 /* it is let go when that screen comes */
        menu.pressed = now;
    } else if (m != 1u) {                                   /* the buttons that close what is up: BROWSE, TAG LIST, INFO */
        menu.there = now;
        if (menu.left && now - menu.left < 700u) return;
        if (m - 2u < 3u) press_at(m == 2u ? BROWSE_X : m == 3u ? TAGS_X : INFO_X, INFO_Y, now);
        menu.left = now;
    } else if (menu.does == M_UTILITY) {
        return;                                             /* the keyboard is gone with the next picture: then see above */
    } else if (window()) {
        menu.does = menu_want = 0;
    } else if (now - menu.there > (menu.does == M_INFO ? SETTLES : 250u) && (!menu.pressed || now - menu.pressed > 1000u)) {
        press_at(menu.does == M_INFO ? INFO_X : MENU_X, MENU_Y, now);
        menu.pressed = now;
    }
}

/* ---- painting */
static void menu_part(u32 pic)      /* the square and what hangs under it, or what they are over */
{
    const s16 *m = B->drop, *q = ((const hit_t *)(BLOB + menu_sheet()->hits))->box;
    rows(pic, q[0], q[1], q[2], q[3], 0);
    rows(pic, m[0], m[1], m[2], m[3], 0);
}

static u32 menu_lit;                /* the line that is lit */
static void menu_mend(int x0, int y0, int x1, int y1)
{
    const s16 *m = B->drop;
    if (!hangs(x0, y0, x1, y1)) return;
    rows(BLOB + menu_sheet()->pic, x0 > m[0] ? x0 : m[0], y0 > m[1] ? y0 : m[1], x1 < m[2] ? x1 : m[2], y1 < m[3] ? y1 : m[3], 0);
    menu_lit = 0;                                           /* that line may have been it */
}

/* before lamps and values are looked at. turned: a page has come or gone, which has painted over it */
static void menu_close(u32 turned)
{
    const s16 *m = B->drop;
    int over = ui_page && !ARE_PADS(ui_page);               /* a page covers it */
    if (over || turned) menu_want = 0;
    if (!menu_up || menu_want) return;
    menu_up = 0;
    if (over) return;
    menu_part(BLOB + V->pic);
    unlit(m[0], m[1], m[2], m[3]);
    if (ui_page) pads_again(m[0], m[1], m[2], m[3]);
    if (up) lists_renew();
}

/* after everything else */
static void menu_paint(void)
{
    const page_t *s = menu_sheet();
    const hit_t *h = (const hit_t *)(BLOB + s->hits), *f = held;
    if (!menu_up) {
        if (!menu_want) return;
        menu_part(BLOB + s->pic);
        menu_up = 1;
        menu_lit = 0;
    }
    u32 on = menu.does ? menu.does : f && f->kind == THREE ? f->byte : 0;
    if (on == menu_lit) return;
    u16 map[64];
    for (u32 g = 0; g < 64u; g++) map[g] = g <= 12u ? LIT : mix(LIT, 0xFFFF, (g - 12u) * 15u / 51u);      /* 12: a button's grey, 63 its letters */
    for (u32 i = 1; i < s->nhits; i++)
        if (i == on || i == menu_lit) rows(BLOB + s->pic, h[i].box[0], h[i].box[1], h[i].box[2], h[i].box[3], i == on ? map : 0);
    menu_lit = on;
}
