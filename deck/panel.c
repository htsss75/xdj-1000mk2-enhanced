/* panel.c -- what the player's own keys do more than on the original (part of ui.c).
 *
 * The panel reports all of its keys some 80 times a second. We see a report
 * right before the firmware takes it apart, and change it:
 *
 *  - TAG TRACK held and the rotary selector turned: the length of a loop. A push
 *    starts it, or ends the one that runs; turned in a loop it changes that one.
 *    The firmware gets to see none of it, only the loop's key, as from a pad.
 *    Without a turn or a push TAG TRACK tags the track, when it is let go;
 *  - SHORTCUT opens our page, and the original's when it is held;
 *  - held while the player starts, it leaves the original's screens on, until the player is switched off;
 *  - BACK closes INFO of the loaded track, where it does nothing on the original, a page of ours and the menu;
 *  - under a page the list stands still: nobody sees what the selector would choose or load there;
 *  - the knob for the speed of VINYL touch and release is said to stand at
 *    "at once" while the track runs, if so chosen: for the stop it counts. */
#define KEYSDOWN  0x09542BE6u       /* (player): the last thing the decoder calls, when it has noted every key */

/* the keys' places in it, and what is held back of them: in drive.c */

static const u8 LENGTHKEY[8] = {3, 5, 7, 8, 10, 12, 15, 16};                        /* 1/4 to 32 beats: the key's number, and LOOPSIZE's */
static const u8 LENGTH[8] = {8, 10, 12, 13, 14, 15, 16, 17};
static int loop_key(u32 now)         /* how far the selector was turned */
{
    u8 at = R8(AT_TURN), tag = R8(AT_LIST) & 8u, push = R8(AT_PUSH) & 1u, pushed = 0;
    int turn = (s8)(at - knob.turn);
    knob.turn = at;
    if (turn) knob.moved = now;
    if (!tag) {
        if (knob.tag == OURS && !knob.used) knob.tapped = now;
        knob.tag = UP;
    } else if (!knob.tag) { knob.tag = active() ? OURS : THEIRS; knob.used = 0; }
    int over = ui_page && screen() == 2u;
    if (turn || (push && !knob.push)) { if (!menu.does) menu_want = 0; }
    if (!push) knob.push = UP;
    else if (!knob.push) { knob.push = knob.tag == OURS || over ? OURS : THEIRS; pushed = knob.tag == OURS; }
    if (over && knob.tag != OURS) { knob.kept = (u8)(knob.kept + turn); turn = 0; }
    if (knob.push == OURS) R8(AT_PUSH) &= (u8)~1u;          /* until it is up, whatever TAG TRACK does */
    if (knob.tag == OURS) {
        int on = R8(LOOPON) == 1, was = (int)knob.pick, to;
        R8(AT_LIST) &= (u8)~8u;
        knob.kept = (u8)(knob.kept + turn);
        if (turn || pushed) {
            knob.used = 1;
            if (on && now - knob.pressed > 600u) {          /* sooner than that LOOPSIZE may still be the one before */
                u32 n = R32(LOOPSIZE);
                for (was = 0; was < 7 && LENGTH[was] < n; was++) {}
            }
            to = was + turn;
            to = to < 0 ? 0 : to > 7 ? 7 : to;
            knob.pick = (u32)to;
            if (pushed && on) knob.left = now;
            else if (pushed || (on && to != was)) knob.pressed = now;
        }
        if (knob.used) knob.seen = now + 1000u;
    }
    R8(AT_TURN) = (u8)(at - knob.kept);
    if (recent(knob.tapped, now)) R8(AT_LIST) |= 8u;
    if (recent(knob.left, now)) R8(AT_PLAY) |= 4u;
    return knob.tag == OURS ? 0 : turn;
}

static u32 choosing(void)           /* the length on the screen in place of the loop's, as LOOPSIZE has it, or 0 */
{
    return (int)(knob.seen - R32(CLOCK)) > 0 && knob.seen ? LENGTH[knob.pick] : 0;
}

static void menu_key(u32 now)
{
    if (!(R8(AT_LIST) & 0x10u)) {
        if (knob.menu == OURS) page_want = ui_page == 1u ? beneath() : 1u;
        knob.menu = UP;
        return;
    }
    if (!knob.menu) { knob.menu = screen() ? OURS : THEIRS; knob.since = now; }
    if (knob.menu == OURS && now - knob.since > LONG) knob.menu = THEIRS;
    if (knob.menu == OURS) R8(AT_LIST) &= (u8)~0x10u;
}

static void back_key(u32 now)       /* once it is up: the finger may be on the drawn one */
{
    if (R8(AT_LIST) & KEY_BACK) {
        if (!knob.back && screen() && menu_want) { knob.back = PAGES; menu_want = 0; }
        if (!knob.back && screen() && ui_page && !ARE_PADS(ui_page)) { knob.back = PAGES; page_want = beneath(); }
        if (!knob.back) knob.back = card_open() && screen() ? OURS : THEIRS;
        if (knob.back == PAGES) R8(AT_LIST) &= (u8)~KEY_BACK;
        return;
    }
    if (knob.back == OURS && card_open()) press_at(INFO_X, INFO_Y, now);
    knob.back = UP;
}

static void vinyl_knob(void)
{
    u32 s = R32(STATE), runs = s == 3u || s == 4u || s == 8u;
    u8 keys = R8(AT_PLAY) & 3u;
    if (!keys || !runs) knob.stops = 0;
    else if (keys & ~knob.keys) knob.stops = 1;
    knob.keys = keys;
    if (runs && !knob.stops && !(R8(AT_JOG) & 0x20u) && setting(S_VINYL)) R8(AT_KNOB) = 0;
}

/* The start-up picture has six steps, 0 to 5, of some tenths of a second each; the last has 14, and there both numbers stay.
 * Ours comes one tenth earlier: so the original's playing screen is never seen */
#define TENTHS    0x13BCC010u
#define STEP      0x13BCC014u
static u8 safe;                     /* SHORTCUT is down: so many reports, 255 = more. Its way up is not for the firmware either */
static int asleep(void)
{
    u32 key;
    if (ui_on < STARTING && !safe) return 0;        /* some 300 times a second */
    key = R8(AT_LIST) & 0x10u;
    if (ui_on == STARTING) {
        safe = !key ? 0 : safe < 255u ? (u8)(safe + 1) : safe;
        if (R32(STEP) == 5u && R32(TENTHS) >= 13u) ui_on = safe >= 20u ? ASIDE : 1u;
    } else if (!key) safe = 0;
    if (safe) R8(AT_LIST) &= (u8)~0x10u;
    return ui_on >= STARTING;
}

static void report(u32 now, u32 none)
{
    const hit_t *h = held;
    (void)none;
    if (h && h->kind == KEY) R8(REPORT + h->byte) |= h->mask;
    plug_step(now);
    back_key(now);
    drive_all(now, loop_key(now));
    past_step(now);
    menu_step(now);
    info_back(now);
    menu_key(now);
    vinyl_knob();
}

/* first thing with a new report */
u32 ui_panel(void)
{
    if (!asleep()) SAFELY(IN_REPORT, report, R32(CLOCK), 0);
    return ((u32 (*)(void))PANEL)();
}

static void loop_now(u32 a, u32 b)
{
    (void)a; (void)b;
    ((void (*)(u32, u32, u32))KEYLOOP)(0, LENGTHKEY[knob.pick], 1);
}
static void filter_now(u32 now, u32 b) { (void)b; filter_step(now); }

/* last thing: only now is a loop's key not taken back, for want of a finger on it */
u32 ui_keys(u32 player)
{
    if (ui_on < STARTING && recent(knob.pressed, R32(CLOCK))) SAFELY(IN_KEYS, loop_now, 0, 0);
    u32 r = ((u32 (*)(u32))KEYSDOWN)(player);
    if (ui_on < STARTING) SAFELY(IN_KEYS, filter_now, R32(CLOCK), 0);
    return r;
}
