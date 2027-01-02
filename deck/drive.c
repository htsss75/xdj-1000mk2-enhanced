/* drive.c -- a finger moves through the lists (part of ui.c).
 *
 * On the original only the rotary selector does. So we turn and push that one, in
 * the panel's report, as a hand would: the firmware counts lines, fetches them and
 * opens what is chosen as ever, and its LOAD LOCK holds.
 *
 *  - a line that is touched is chosen. Touched again it is opened or loaded; a line
 *    that is no track is opened at once, for BACK leads out of there;
 *  - a finger that moves takes the list with it; on the bar at the right it goes
 *    through all of it;
 *  - a category leads there from anywhere: back to the first level, to its line, push;
 *  - a column's name, BPM or Key, sorts the list by it, and touched again puts it back: SORT is opened for that, its line
 *    chosen and pushed, without being shown;
 *  - in a window of the menu one touch chooses and does it. Only OK, for deleting, wants a second one;
 *  - LOAD PREVIOUS TRACK closes once a track is being loaded from it: on the original it stays;
 *  - on INFO of the loaded track a second touch opens too: the artist's albums, the album, the keys that go with
 *    it, as a push of the selector does. While the stars are changed with that one, a finger does nothing;
 *  - a stick that goes in while no track is loaded opens its lists by itself. Whoever has a track on the player is
 *    looking at something else: then nothing moves.
 *
 * In a report two steps of the selector are two lines, but from three on each
 * counts five. Steps can get lost while a list is being filled: so where the
 * cursor is said to be is looked at afterwards. */
#define AT_KNOB   (REPORT + 2u)     /* VINYL SPEED ADJUST: 0 at once .. 255 slowly, for both */
#define AT_TURN   (REPORT + 14u)    /* the rotary selector: a counter */
#define AT_JOG    (REPORT + 15u)    /* 0x20: a hand is on the platter */
#define AT_PLAY   (REPORT + 16u)    /* 1 PLAY, 2 CUE, 4 RELOOP/EXIT */
#define AT_PUSH   (REPORT + 17u)    /* 1: the rotary selector is pushed */
#define AT_LIST   (REPORT + 19u)    /* 8 TAG TRACK, 0x10 SHORTCUT */

#define KEY_BACK  4u                /* in AT_LIST */
#define STATE     0x0D5B0E34u       /* 0 no track, 2 one is being loaded, 3 it plays, 4 in a loop, 5 stopped, 7 at the cue point, 8 it plays from there while CUE is held */
#define MEDIA     0x6Cu             /* in SAID(0), what this player says of itself: 0 a stick is in and has been read, 3 it is going, 4 none */
#define USB_X     51                /* the original's USB button: at once to the first level of this player's stick */
#define USB_Y     262
#define LINK_Y    161               /* above it, LINK and rekordbox */
#define REKORDBOX_Y 60
#define MENU_X    567               /* and its MENU, for us the three lines: opens a window, and closes it */
#define MENU_Y    37
#define BROWSE_X  165               /* the buttons that open a list, and close it, */
#define TAGS_X    299
#define INFO_X    433               /* and INFO, which closes it too. BACK does not on the original: here it does */
#define INFO_Y    37
#define SETTLED   130u              /* ms: so long after a step the cursor is where it is going */
#define GIVE_UP   4000u             /* ms: a way to a category that takes longer has got lost */
#define PLAIN_TAP 14                /* px: a finger that moves less has not moved */

enum { UP, OURS, THEIRS, PAGES };   /* a key, since it came down. PAGES: it closed a page of ours */
static struct {                     /* see panel.c */
    u8 turn, kept;                  /* the selector's counter as it came last; how much of it the firmware has not seen */
    u8 tag, menu, push, back;       /* UP, OURS or THEIRS, or PAGES */
    u8 used;                        /* TAG TRACK was for a loop, this time */
    u8 stops;                       /* PLAY or CUE came down while it played: it is to stop */
    u8 keys;
    u32 pick, pressed;              /* the length chosen; since when its key is down */
    u32 tapped, left, since;        /* TAG TRACK for the firmware; RELOOP/EXIT; SHORTCUT is down */
    u32 seen;                       /* until then the length is on the screen */
    u32 moved;                      /* the selector was turned */
} knob = {.pick = 4};

static int recent(u32 t, u32 now) { return t && now - t < AGAIN; }

static struct {                     /* a finger on a list: ui_touch() writes, drive() reads. Both in the panel's task */
    const hit_t *hit;               /* 0: none */
    int x, y, y0;
    int top0;                       /* the first line when it came down */
    u8 moved, lifted;
} tip;

static struct { int x, y; u32 since, lasts; } press;            /* a button of the original's that is touched for a moment, or so long */
static void press_at(int x, int y, u32 now) { press.x = x; press.y = y; press.since = now; press.lasts = AGAIN; }
static int pressing(int *x, int *y)                             /* one that is held: until another screen comes */
{
    if (press.lasts <= AGAIN || !press.since) return 0;
    if (R32(CLOCK) - press.since >= press.lasts || !screen()) { press.since = 0; return 0; }
    *x = press.x; *y = press.y;
    return 1;
}

static struct {
    int at, top;                    /* the line the cursor will be on when all steps are done, and the first that is seen then; from 0 */
    int to;                         /* where it is to go, -1 = nowhere */
    u32 sent;                       /* when the last step was */
    u8 push, tries;
    u32 pushed;                     /* the selector is down since */
} drive = {.to = -1};

static struct {
    u8 what;                        /* the category it leads to, 0 = none */
    u8 open;                        /* it is pushed: its list has to come */
    u8 looked;
    u8 far;                         /* the lists are not those of this player's stick: LINK or rekordbox was touched last */
    u32 since, pressed;
} way;

static void filter_forget(void);
static struct { u8 none; u32 since; } plug;                    /* no stick; one is ready since */

static void plug_step(u32 now)
{
    if (R32(SAID(0) + MEDIA)) { plug.none = 1; plug.since = 0; filter_forget(); return; }
    if (plug.none) { plug.none = 0; plug.since = now ? now : 1u; }
    if (!plug.since) return;
    if (R32(STATE) || screen() == 2u || ui_page == 1u || now - plug.since > 10000u) plug.since = 0;
    else if (screen() == 1u && !pen) { press_at(USB_X, USB_Y, now); plug.since = 0; way.far = 0; }     /* not over a window of the firmware */
}

static u32 driving(void) { return way.what && R32(CLOCK) - way.since < GIVE_UP; }

static int cursor(void) { u32 r = chosen_line((u32)window()); return r ? (int)(line_top() + r) - 1 : -1; }

static u32 top_now(void) { return window() ? line_top() : top_seen(); }      /* the first line that is seen */

static void drive_to(int line, u32 push)
{
    int last = (int)line_count() - 1;
    if (last < 0 || rating()) return;
    if (drive.to < 0) {
        drive.at = cursor(); drive.top = (int)top_now();
        if (drive.at < 0) return;
    }
    drive.to = line < 0 ? 0 : line > last ? last : line;
    drive.push = (u8)push; drive.tries = 0;
}

static void drive_top(int top)      /* the list moves so that this line is the first: the cursor pushes at the edge */
{
    int rows = (int)rows_seen(), most = (int)line_count() - rows;
    top = top > most ? most : top;
    if (top < 0) top = 0;
    int now = drive.to < 0 ? (int)top_now() : drive.top;
    if (top > now) drive_to(top + rows - 1, 0);
    else if (top < now) drive_to(top, 0);
}

static void drive_step(u32 now)
{
    if (rating()) drive.to = -1;                                /* a turn would change it */
    if (drive.to < 0) return;
    int rows = (int)rows_seen(), left = drive.to - drive.at, much = left < 0 ? -left : left;
    if (much) {
        int d = much >= 15 ? much / 5 > 100 ? 100 : much / 5 : much > 1 ? 2 : 1, lines = d > 2 ? 5 * d : d;
        if (left < 0) d = -d, lines = -lines;
        knob.kept = (u8)(knob.kept - d);
        drive.at += lines;
        if (drive.at < drive.top) drive.top = drive.at;
        if (drive.at > drive.top + rows - 1) drive.top = drive.at - rows + 1;
        drive.sent = now;
        return;
    }
    if (now - drive.sent < SETTLED) return;
    int is = cursor();
    if (is == drive.to || drive.tries++ > 5u) {
        drive.to = -1;
        if (drive.push && is >= 0 && drive.tries <= 6u) drive.pushed = now ? now : 1u;
        drive.push = 0;
        return;
    }
    if (is >= 0) { drive.at = is; drive.top = (int)top_now(); }
    drive.sent = now;
}

static void way_start(u32 what, u32 now)
{
    if (!what) return;
    way.what = (u8)what; way.open = way.looked = 0; way.since = now; way.pressed = 0;
    drive.to = -1;
}

static void way_step(u32 now)
{
    if (!way.what) return;
    u32 list = R32(MODEW);
    if (now - way.since >= GIVE_UP || !screen()) { way.what = 0; return; }
    if (way.open) {                                             /* the new list is there when this level is not any more */
        if ((!first_level() && now - way.pressed > 250u) || now - way.pressed > 1500u) way.what = 0;
        return;
    }
    if (drive.to >= 0 || recent(drive.pushed, now)) return;
    if (drive.pushed && drive.pushed >= way.since) { way.open = 1; way.pressed = now; return; }
    if (list == 2u && first_level()) {
        if (way.pressed && now - way.pressed < 250u) return;    /* it has only just come */
        for (u32 r = 1; r <= LINES && r <= R32(TOTAL); r++)
            if (picture_no(0, r) == way.what) { drive_to((int)(R32(TOP) + r) - 1, 1); return; }
        if (way.looked > 4u) { way.what = 0; return; }          /* this stick has no such category */
        if (!way.looked++) drive_to(0, 0);                      /* from the top, and on by what is seen at once */
        else drive_to((int)R32(TOP) + 2 * (int)LINES - 1, 0);
        return;
    }
    if (source_level() || list == 3u) way.far = 0;              /* no way down from there: this player's stick */
    if (!way.pressed || now - way.pressed > (way.far ? 500u : 900u)) way.pressed = now;
    if (way.far && recent(way.pressed, now)) R8(AT_LIST) |= KEY_BACK;
}
static void way_from(const hit_t *h) { if (h->x == USB_X) way.far = h->y != USB_Y; }

/* where the finger is said to be, for the way back to the first level: the original's button */
static int way_touch(int *x, int *y)
{
    if (pressing(x, y)) return 1;
    if (recent(press.since, R32(CLOCK))) { *x = press.x; *y = press.y; return 1; }
    if (!way.what || way.open || way.far || !recent(way.pressed, R32(CLOCK)) || first_level()) return 0;
    *x = USB_X; *y = USB_Y;
    return 1;
}

/* the list sorted by one of its columns */
static struct {
    u8 what;                        /* the line of SORT that does it, 0 = nothing to do */
    u8 step, looked;
    u32 since, at;                  /* all of it, this step */
} order;
enum { TO_ASK, TO_COME, TO_SORT, TO_LINE };     /* for the window; for the window to come; for the line that opens SORT to be pushed; for the one in it */

static u32 ordering(void) { return order.what; }

static void order_next(u32 step, u32 now) { order.step = (u8)step; order.at = now; order.looked = 0; }

static void order_start(u32 what, u32 now)
{
    if (order.what || way.what || !can_order(seen.columns)) return;
    int is = ordered_by() == what;
    if (is && !order_chosen()) return;                          /* it is as it comes */
    order.what = (u8)(is ? PIC_AS_IT_WAS : what == PIC_TRACKS ? PIC_ALPHABET : what);
    order.since = now; drive.to = -1;
    order_next(TO_ASK, now);
}

static int opens_sort(u32 r)        /* a playlist's menu has a line for it among others. It says so in every language, and only another window opens: nothing is done yet */
{
    u32 no = picture_no(1, r), at = TEXT(1, r) + 2u;
    if (R16(at) == 0x3010u) at += 2u;                           /* a bracket */
    return no == PIC_SORT || (no == PIC_MORE && R16(at) == 'S' && R16(at + 2u) == 'O' && R16(at + 4u) == 'R' && R16(at + 6u) == 'T' && (!R16(at + 8u) || R16(at + 8u) == 0x3011u));
}

static void order_step(u32 now)
{
    if (!order.what) return;
    int there = sorting();
    u32 waits = now - order.at;
    if (now - order.since >= GIVE_UP || R32(MODEW) != 2u || first_level() || (order.step == TO_COME && !there && waits > 1500u)) {     /* some lists have no such window */
        if (there) press_at(MENU_X, MENU_Y, now);
        order.what = 0; drive.to = -1;
        return;
    }
    if (order.step == TO_ASK) { press_at(MENU_X, MENU_Y, now); order_next(TO_COME, now); return; }
    if (order.step >= TO_SORT) {
        if (order.step == TO_LINE && !there) { order.what = 0; return; }           /* done */
        if (drive.to >= 0 || recent(drive.pushed, now)) order.at = now;
        else if (waits > 1000u) order.since = now - GIVE_UP;                    /* it did not take it */
        else if (order.step == TO_SORT && picture_no(1, 0) == PIC_SORT) order_next(TO_COME, now);
        return;
    }
    if (!there || drive.to >= 0) return;
    u32 sort = picture_no(1, 0) == PIC_SORT;
    for (u32 r = 1; r <= LINES && r <= TOTALOF(1); r++)
        if (sort ? picture_no(1, r) == order.what : opens_sort(r)) { drive_to((int)(TOPOF(1) + r) - 1, 1); order_next(sort ? TO_LINE : TO_SORT, now); return; }
    if (order.looked > 4u) { order.since = now - GIVE_UP; return; }             /* this stick does not sort by it */
    if (!order.looked++) drive_to(0, 0);                        /* from the top, and on by what is seen at once */
    else drive_to((int)TOPOF(1) + 2 * (int)LINES - 1, 0);
}

static int tip_down(const hit_t *h, int x, int y)
{
    tip.x = x; tip.y = tip.y0 = y; tip.top0 = (int)top_now();
    tip.moved = tip.lifted = 0;
    tip.hit = h;
    return 1;
}
static void tip_at(int x, int y) { if (tip.hit) { tip.x = x; tip.y = y; } }
static void tip_up(void) { tip.lifted = 1; }

static void tip_step(u32 now)
{
    const hit_t *h = tip.hit;
    if (!h) return;
    const lists_t *g = lists();
    int far = tip.y - tip.y0;
    if (order.what) { tip.hit = 0; return; }                    /* it sorts */
    int over = sorting(), r = (tip.y0 - g->y) / g->high;        /* a window is there */
    if (over && !tip.moved && tip.x < g->sort) {                /* a finger beside it closes it */
        if (tip.lifted) { tip.hit = 0; press_at(MENU_X, MENU_Y, now); }
        return;
    }
    if (over || h->byte == ROW) {
        if (!tip.moved && (far > PLAIN_TAP || far < -PLAIN_TAP)) { tip.moved = 1; tip.top0 = (int)top_now(); tip.y0 += far > 0 ? PLAIN_TAP : -PLAIN_TAP; far = tip.y - tip.y0; }
        if (tip.moved && (over || !seen.first)) drive_top(tip.top0 - (far + (far < 0 ? -g->high / 2 : g->high / 2)) / g->high);
    } else if (h->byte == SCROLL && !seen.first) {
        int rows = (int)rows_seen(), most = (int)line_count() - rows, high = rows * g->high - 30, at = tip.y - g->y - 15;
        if (most > 0) drive_top((at < 0 ? 0 : at > high ? high : at) * most / high);
    }
    if (!tip.lifted) return;
    tip.hit = 0;
    if (tip.moved) return;
    if (over) {
        u32 t = TEXT(1, (u32)r + 1u);
        if (tip.y0 < g->y || r >= (int)LINES || r + (int)line_top() >= (int)line_count() || R32(t - INK) == 1u) return;      /* grey: that cannot be done now */
        drive_to((int)line_top() + r, picture_no(1, (u32)r + 1u) != PIC_OK || R32(t - CHOSENAT) & 8u);
    } else if (h->byte == ROW) {
        if (tip.x >= (seen.info ? g->sort : seen.card ? CARD_END : g->end)) return;               /* what is told there is of the line that is chosen already */
        if (seen.first) { if (seen.chosen) way_start(seen.chosen, now); return; }     /* what is in the chosen category */
        if (tip.y0 < g->y || r >= (int)rows_seen() || (r += seen.from) >= (int)line_count()) return;       /* one of the firmware's seven */
        drive_to((int)line_top() + r, (!seen.card && !seen.past && (!seen.tracks || !is_track(picture_no(0, (u32)r + 1u)))) || chosen_line((u32)window()) == (u32)r + 1u);
    } else if (h->byte == CATEGORIES) {
        if (!nowhere()) for (u32 i = 0; i + seen.shift < LINES; i++) if (tip.y0 >= g->cats[i] && tip.y0 < g->cats[i + 1u]) { way_start(seen.cats[i + seen.shift], now); break; }
    } else if (h->byte == ORDER) order_start(h->mask, now);
}

static void past_step(u32 now)      /* what was pushed there is being loaded: the list has done its work */
{
    static u8 pushed, loads;
    if (!earlier()) { pushed = loads = 0; return; }
    if (R8(AT_PUSH) & 1u) pushed = 1;
    if (pushed && R32(STATE) == 2u) loads = 1;
    else if (loads) { pushed = loads = 0; press_at(MENU_X, MENU_Y, now); }
}

/* with every report of the panel, after our other keys have been looked at */
static void drive_all(u32 now, int turned)
{
    if (screen() != 2u) {
        tip.hit = 0; drive.to = -1;
        if (!recent(drive.pushed, now)) {
            drive.pushed = 0;
            order.what = 0;
            if (!way.what || !way.open) { way.what = 0; R8(AT_TURN) = (u8)(knob.turn - knob.kept); return; }
        }
    }
    if (turned && !tip.hit) { drive.to = -1; way.what = order.what = 0; }    /* a hand on the selector has the last word */
    tip_step(now);
    way_step(now);
    order_step(now);
    drive_step(now);
    R8(AT_TURN) = (u8)(knob.turn - knob.kept);
    if (recent(drive.pushed, now)) R8(AT_PUSH) |= 1u;
}
