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
 *  - the knob for the speed of VINYL touch and release is said to stand at
 *    "at once" while the track runs, if so chosen: for the stop it counts. */
#define KEYSDOWN  0x09542BE6u       /* (player): the last thing the decoder calls, when it has noted every key */
#define STATE     0x0D5B0E34u       /* 3 it plays, 4 in a loop, 5 stopped, 7 at the cue point, 8 it plays from there while CUE is held */

#define AT_KNOB   (REPORT + 2u)     /* VINYL SPEED ADJUST: 0 at once .. 255 slowly, for both */
#define AT_TURN   (REPORT + 14u)    /* the rotary selector: a counter */
#define AT_JOG    (REPORT + 15u)    /* 0x20: a hand is on the platter */
#define AT_PLAY   (REPORT + 16u)    /* 1 PLAY, 2 CUE, 4 RELOOP/EXIT */
#define AT_PUSH   (REPORT + 17u)    /* 1: the rotary selector is pushed */
#define AT_LIST   (REPORT + 19u)    /* 8 TAG TRACK, 0x10 SHORTCUT */

enum { UP, OURS, THEIRS };          /* a key, since it came down */
static const u8 LENGTHKEY[8] = {3, 5, 7, 8, 10, 12, 15, 16};                        /* 1/4 to 32 beats: the key's number, and LOOPSIZE's */
static const u8 LENGTH[8] = {8, 10, 12, 13, 14, 15, 16, 17};
static struct {
    u8 turn, kept;                  /* the selector's counter as it came last; how much of it the firmware has not seen */
    u8 tag, menu, push;             /* UP, OURS or THEIRS */
    u8 used;                        /* TAG TRACK was for a loop, this time */
    u8 stops;                       /* PLAY or CUE came down while it played: it is to stop */
    u8 keys;
    u32 pick, pressed;              /* the length chosen; since when its key is down */
    u32 tapped, left, since;        /* TAG TRACK for the firmware; RELOOP/EXIT; SHORTCUT is down */
    u32 seen;                       /* until then the length is on the screen */
} knob = {.pick = 4};

static int recent(u32 t, u32 now) { return t && now - t < AGAIN; }

static void loop_key(u32 now)
{
    u8 at = R8(AT_TURN), tag = R8(AT_LIST) & 8u, push = R8(AT_PUSH) & 1u, pushed = 0;
    int turn = (s8)(at - knob.turn);
    knob.turn = at;
    if (!tag) {
        if (knob.tag == OURS && !knob.used) knob.tapped = now;
        knob.tag = UP;
    } else if (!knob.tag) { knob.tag = active() ? OURS : THEIRS; knob.used = 0; }
    if (!push) knob.push = UP;
    else if (!knob.push) { knob.push = knob.tag == OURS ? OURS : THEIRS; pushed = knob.push == OURS; }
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
}

static u32 choosing(void)           /* the length on the screen in place of the loop's, as LOOPSIZE has it, or 0 */
{
    return (int)(knob.seen - R32(CLOCK)) > 0 && knob.seen ? LENGTH[knob.pick] : 0;
}

static void menu_key(u32 now)
{
    if (!(R8(AT_LIST) & 0x10u)) {
        if (knob.menu == OURS) page_want = ui_page == 1u ? pads : 1u;
        knob.menu = UP;
        return;
    }
    if (!knob.menu) { knob.menu = active() ? OURS : THEIRS; knob.since = now; }
    if (knob.menu == OURS && now - knob.since > LONG) knob.menu = THEIRS;
    if (knob.menu == OURS) R8(AT_LIST) &= (u8)~0x10u;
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

/* first thing with a new report */
u32 ui_panel(void)
{
    const hit_t *h = held;
    u32 now = R32(CLOCK);
    if (h && h->kind == KEY) R8(REPORT + h->byte) |= h->mask;
    loop_key(now);
    menu_key(now);
    vinyl_knob();
    return ((u32 (*)(void))PANEL)();
}

/* last thing: only now is a loop's key not taken back, for want of a finger on it */
u32 ui_keys(u32 player)
{
    if (recent(knob.pressed, R32(CLOCK))) ((void (*)(u32, u32, u32))KEYLOOP)(0, LENGTHKEY[knob.pick], 1);
    return ((u32 (*)(u32))KEYSDOWN)(player);
}
