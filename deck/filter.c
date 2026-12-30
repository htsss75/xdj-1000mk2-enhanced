/* filter.c -- TRACK FILTER (part of ui.c).
 *
 * The firmware has all of it: it is the CDJ-2000NXS2's, and only lacks the key and
 * the screen here. Its database does the choosing, by BPM, key (with those that
 * go with it), rating and colour, and keeps that on the stick, in a file of its own
 * (RBFLTR.DAT). What is wanted stands in one place, WANTED, and a command has the
 * database told. There is a mark for "as the tempo master" too, but it takes no more
 * than the key by it, and only once: so what the master plays is followed here.
 *
 * WANTED is emptied with every other screen. So what was chosen is kept here as well,
 * and asked for once per stick.
 *
 * On the right of a list's name is the button, as on the 1500X: a touch filters the
 * list, or shows all of it again; held, it opens our page with the conditions. Whatever
 * is changed there filters at once.
 *
 * A command has to be given in the task that has the firmware's screens. That one
 * calls a function when a key goes down: the 2000NXS2's keys are in the list too, and
 * nothing here ever presses them. So one of them calls our function, when we say that
 * it is down. (What the commands do, and the
 * answer, was only for that screen: see PATCHES in tryui.py) */
#define WANTED     0x0DA76F68u      /* u8 the key + 8 (1 = 1A, 2 = 1B .. 24), u8 conditions + 16, u16 BPM + 18, u8 its range in % + 20, u8 rating + 21, u8 colours + 30, a bit each */
#define FILTERABLE 0x09519F54u      /* () -> 1: this list is one of tracks, or it is filtered */
#define LISTOF     0x0DA74C90u      /* the database can; the list's player, slot, kind (1: a stick with rekordbox's) */
#define KEYIS      0x0951B6F0u      /* (key, down): as the panel's decoder says it */
#define KEYLIST    0x0DA77708u      /* of 16 bytes: down, for how long, not seen yet, its function */
#define FILTERKEY  14u              /* the 2000NXS2's: on, or off */
#define SPAREKEY   19u              /* "BPM", on the screen that is not there */
#define CONDITION  0x09510906u      /* (which): changes it to the other, and has the database told of all that is WANTED. Which one is another number than its bit */
#define ASK_KEPT   0x095109D8u      /* (): was to have the database follow the master. Now it is asked for what it has kept, WANTED is the answer, and the filter is on */
#define PIC_FILTER 0x62u            /* on the right of the list's name while it is on */

enum { BY_FOLLOW = 1, BY_COLOUR = 2, BY_RATING = 4, BY_KEY = 8, BY_BPM = 16 };
#define COLOUR_NO 15u               /* CONDITION's number for it */
#define WAITS_FOR_MORE 250u         /* ms: so long after the last change the database is told */
#define STANDS 1500u                /* ms: and so long the master has to play something else, and no hand to be on the list */

#define IN_ORDER __asm__ volatile("" ::: "memory")         /* two tasks share what follows: what is written before this is there before the rest */
typedef struct __attribute__((aligned(4))) { u16 bpm; u8 by, key, range, rating, colours, pad; } wish_t;
static struct {
    wish_t to;                      /* what was chosen */
    volatile u8 state;              /* 1: the database has to be told; 2: it has just been */
    u8 known;                       /* to is what is on the stick */
    u8 asked;                       /* so often */
    u8 turn;                        /* the filter is to be: 1 on, 2 off */
    u8 coming;                      /* the key was pressed for that, the list is not there yet */
    u8 down;                        /* the key that is said to be down */
    u8 there;                       /* the button is seen */
    u32 changed, since, turned, could, step;
    u32 sought, found;              /* when it was asked for; when an answer was seen */
    volatile u32 bpm, key;          /* what the tempo master plays, or this player if there is none: x10, and as WANTED has it; 0 not known */
    u32 other;                      /* since when that is not what is WANTED */
} filter = {.to = {.range = 6}};
#define TAKES_LONG 5000u            /* ms: a list that has not come by then does not */

typedef struct { u16 nf, nl; u32 fields, lamps; } filters_t;

static int filter_can(void)         /* the button is there */
{
    return up && !typing() && R32(MODEW) == 2u && !window() && seen.tracks && R32(LISTOF) && R32(LISTOF + 4u) == R32(PLAYERNO) && R32(LISTOF + 12u) == 1u
           && ((u32 (*)(void))FILTERABLE)();
}
static int filter_is_on(void) { return picture_no(1, 0) == PIC_FILTER; }
static u32 filter_wish(void) { return filter.turn ? filter.turn : filter.coming ? filter.coming : filter_is_on() ? 1u : 2u; }       /* 1 on, 2 off, or soon */
static u32 filter_button(void) { return !filter.there ? 0 : filter_wish() == 1u ? 2u : 1u; }       /* on the right of the list's name: 0 none, 1 off, 2 on */
static void filter_master(void);
static void filter_look(void)       /* once a picture of a list, before lamps and title */
{
    if (!driving() && !(ordering() && window())) filter.there = (u8)filter_can();
    if (ui_page == FILTER || (filter.to.by & BY_FOLLOW && filter_is_on())) filter_master();
}

static wish_t filter_is(void)
{
    wish_t w = filter.to;
    int as_new = !w.by && w.bpm == 130u && w.key == 16u && w.range == 6u && w.rating == 3u && !w.colours;      /* nothing was ever chosen: rather like what is played */
    if (as_new || w.bpm - 40u > 460u) w.bpm = (u16)(filter.bpm ? (filter.bpm + 5u) / 10u : 125u);
    if (as_new || w.key - 1u > 23u) w.key = (u8)(filter.key ? filter.key : 15u);
    if (w.rating - 1u > 4u) w.rating = 3;
    return w;
}

/* another stick may have come */
static void filter_forget(void) { filter.known = filter.asked = 0; filter.found = 0; filter.state = 0; filter.to = (wish_t){.range = 6}; }

/* what the database has kept. 1: it has to be asked */
static int filter_learn(u32 now)
{
    if (filter.known || (ui_page != FILTER && !filter_is_on())) return 0;
    if (filter.asked && R16(WANTED + 18u)) {
        if (!filter.found) filter.found = now ? now : 1u;
        if (now - filter.found < 100u) return 0;                /* until all of it is there */
        filter.to = (wish_t){(u16)(R16(WANTED + 18u)), R8(WANTED + 16u), R8(WANTED + 8u), R8(WANTED + 20u), R8(WANTED + 21u), R8(WANTED + 30u), 0};
        filter.known = 1;
        return 0;
    }
    if (filter.asked && now - filter.sought < STANDS) return 0;
    if (filter.asked > 2u) { filter.known = 1; return 0; }      /* it does not say */
    return 1;
}

/* in the task that has the screens, as SPAREKEY's function */
static u32 filter_tell(u32 key)
{
    R32(key + 8u) = 0;
    if (R32(MODEW) != 2u || !R32(LISTOF)) return 0;
    if (filter.state == 1u) {
        filter.state = 2;                                       /* first: what is changed from here on is told the next time */
        IN_ORDER;
        const wish_t w = filter.to;
        R8(WANTED + 8u) = w.key; R8(WANTED + 20u) = w.range; R8(WANTED + 21u) = w.rating; R8(WANTED + 30u) = w.colours;
        R16(WANTED + 18u) = w.bpm;
        R8(WANTED + 16u) = w.by ^ BY_COLOUR;                    /* the command changes that back */
        return ((u32 (*)(u32))CONDITION)(COLOUR_NO);
    }
    if (filter.known) return 0;
    R16(WANTED + 18u) = 0;                                      /* the answer has one */
    return ((u32 (*)(void))ASK_KEPT)();
}

/* -------------------------------------------------- what a finger changes -- */
/* in the task that draws */
static void filter_master(void)
{
    u32 n = R32(MASTER), us = R32(PLAYERNO), bpm;
    if (n - 1u > 3u) n = 0;                                     /* the mixer, or rekordbox */
    if (us - 1u > 3u) return;
    const detail_t *t = about_track(n ? n : us, n);
    tone_t k = {.major = -1};
    if (t) key_read(t->key, &k);
    filter.key = k.major < 0 ? 0 : 2u * (((u32)k.major * 7u + 7u) % 12u) + 1u + !k.minor;
    bpm = n ? cards_bpm(n) : R32(PLAYBPM);
    filter.bpm = bpm - 395u < 4610u ? bpm : 0;
}

static void filter_change(u32 what, u32 which, u32 now)
{
    wish_t w = filter_is();
    u32 was = w.by;
    int d = which ? 1 : -1;
    int follows = what == F_MASTER && !(w.by & BY_FOLLOW);
    if (!filter.known) return;                                  /* it is about to be */
    if (follows && filter.bpm) w.bpm = (u16)((filter.bpm + 5u) / 10u);
    if (follows && filter.key) w.key = (u8)filter.key;
    if (what == F_CHECK) {
        w.by ^= (u8)which;
        if (!(w.by & (BY_BPM | BY_KEY))) w.by &= (u8)~BY_FOLLOW;
        if (which == BY_COLOUR && w.by & which && !w.colours) w.colours = 0xFF;
    } else if (what == F_BPM || what == F_KEY) {
        int bpm = w.bpm + d;
        if (what == F_KEY) w.key = (u8)((w.key + 23 + d) % 24 + 1);
        else w.bpm = (u16)(bpm < 40 ? 40 : bpm > 500 ? 500 : bpm);
        w.by = (u8)((w.by & ~BY_FOLLOW) | (what == F_KEY ? BY_KEY : BY_BPM));
    } else if (what == F_RANGE) {
        int range = w.range + d;
        w.range = (u8)(range < 0 ? 0 : range > 16 ? 16 : range);
        w.by |= BY_BPM;
    } else if (what == F_RATING) {
        w.by = (u8)(w.by & BY_RATING && w.rating == which ? w.by & ~BY_RATING : w.by | BY_RATING);
        w.rating = (u8)which;
    } else if (what == F_COLOUR) {
        w.colours = (u8)(w.by & BY_COLOUR ? w.colours ^ which : which);             /* not those of some time ago */
        w.by = (u8)(w.colours ? w.by | BY_COLOUR : w.by & ~BY_COLOUR);
    } else if (what == F_MASTER) {
        if (follows) w.by |= BY_FOLLOW | BY_BPM | BY_KEY; else w.by &= (u8)~BY_FOLLOW;
    }
    filter.to = w;
    filter.changed = now;
    IN_ORDER;
    filter.state = 1;
    if (what == F_CHECK || what == F_COLOUR || what == F_RATING ? w.by & ~was || (w.by & was && what != F_CHECK) : what != F_MASTER || follows) filter.turn = 1;        /* whoever chooses something wants to see it */
}

static void filter_down(const hit_t *h, u32 now)
{
    if (h->byte == F_ON) filter.turn = filter_wish() == 1u ? 2 : 1;
    else if (h->byte != F_FUNNEL) { filter_change(h->byte, h->mask, now); filter.step = now + 500u; }
}
static void filter_tap(void) { if (filter.there) filter.turn = filter_wish() == 1u ? 2 : 1; }

/* the master plays something else for a while, and nobody is about to choose a track */
static void filter_follow(u32 now)
{
    wish_t w = filter.to;
    if (!filter.known || !(w.by & BY_FOLLOW) || filter.state || filter.coming || !filter_is_on() || pen || now - knob.moved < STANDS) { filter.other = 0; return; }
    int off = (int)filter.bpm - 10 * w.bpm;
    if (filter.bpm && (off > 7 || off < -7)) w.bpm = (u16)((filter.bpm + 5u) / 10u); else off = 0;
    if (!off && (!filter.key || filter.key == w.key)) { filter.other = 0; return; }
    if (!filter.other) filter.other = now ? now : 1u;
    if (now - filter.other < STANDS) return;
    if (filter.key) w.key = (u8)filter.key;
    filter.to = w; filter.changed = now; filter.other = 0;
    IN_ORDER;
    filter.state = 1;
}

/* with every report of the panel, after it was taken apart: before that, what we say of a key would be taken back */
static void filter_step(u32 now)
{
    const hit_t *h = held;
    if (h && h->kind == FILTERS && (h->byte == F_BPM || h->byte == F_RANGE || h->byte == F_KEY) && (int)(now - filter.step) > 0) {
        filter_change(h->byte, h->mask, now);
        filter.step = now + (h->byte == F_BPM ? 80u : 200u);
    }
    if (filter.down) {
        u32 t = now - filter.since;
        if (t < 260u) ((void (*)(u32, u32))KEYIS)(filter.down, t < 60u);
        else filter.down = 0;
        return;
    }
    if (filter.state == 2u && now - filter.since > 400u) filter.state = 0;
    u8 is = filter_is_on() ? 1 : 2;
    if (filter.coming == is || now - filter.turned > TAKES_LONG) filter.coming = 0;
    filter_follow(now);
    int learn = filter_learn(now);
    if (!filter.state && !filter.turn && !learn) { filter.could = now; return; }
    if (!filter_can()) {                                        /* another screen, or for a moment, while a list comes */
        if (now - filter.could > TAKES_LONG) filter.state = filter.turn = 0;
        return;
    }
    filter.could = now;
    if (filter.state == 1u) {
        if (now - filter.changed < WAITS_FOR_MORE) return;
        R32(KEYLIST + 16u * SPAREKEY + 12u) = (u32)filter_tell;
        filter.down = SPAREKEY;
    } else if (learn && !filter.coming) {
        R32(KEYLIST + 16u * SPAREKEY + 12u) = (u32)filter_tell;
        filter.down = SPAREKEY; filter.asked++; filter.sought = now; filter.found = 0;
    } else if (!filter.state && filter.turn && !filter.coming) {
        if (filter.turn != is) { filter.down = FILTERKEY; filter.coming = filter.turn; filter.turned = now; }
        filter.turn = 0;            /* once: pressed again while the list is on its way, it would be the other way round */
    }
    if (filter.down) filter.since = now;
}

/* ---------------------------------------------------------------- the page -- */
static struct { u32 lit, held, gone, form, last[8]; } filters;

static char *key_named(char *o, u32 n)          /* as the DJ reads it. As on the stick: like the list's first line, or as it was there before */
{
    u16 t[4], *p = t;
    u32 hour = (n - 1u) / 2u + 1u, how = own(OWN_KEY);
    if (hour > 9u) *p++ = '1';
    *p++ = (u16)('0' + hour % 10u); *p++ = n & 1u ? 'A' : 'B'; *p = 0;
    if (how == KEY_AUTO) how = filters.form ? filters.form : KEY_WHEEL;
    return key_text(t, o, how, 0);
}

static u32 filter_lit(u32 which, const wish_t *w)       /* design.py's numbers, from 52 on */
{
    static const u8 by[] = {BY_BPM, BY_KEY, BY_RATING, BY_COLOUR, BY_FOLLOW};
    which -= 52u;
    if (which < 5u) return (w->by & by[which]) != 0;
    if (which == 5u) return filter_wish() == 1u;
    return which < 11u ? w->by & BY_RATING && w->rating >= which - 5u : w->by & BY_COLOUR && w->colours >> (which - 11u) & 1u;
}

static void filter_paint(u32 again)
{
    const page_t *p = sheet(FILTER);
    const filters_t *f = (const filters_t *)(BLOB + B->filters);
    const lamp_t *l = (const lamp_t *)(BLOB + f->lamps);
    const field_t *d = fields_at(f->fields, f->nf);
    const hit_t *h = held;
    const wish_t w = filter_is();
    u32 lit = 0, change;
    if (again) {                                                /* what is known of the lines was asked for while they were seen */
        u32 at = item(1);
        const fact_t *k = at ? fact_of(facts_source(), R32(at), title_sum(at + 0x14u)) : 0;
        if (k && k->key[0]) filters.form = k->key[0] - 48u < 10u ? KEY_WHEEL : KEY_NOTE;
    }
    if (again) { filters.lit = filters.held = 0; for (u32 i = 0; i < 8u; i++) filters.last[i] = 0; }
    if (filter_can()) filters.gone = 0;
    else if (++filters.gone > 40u) { page_want = 0; return; }   /* the stick is gone, or the list. Not at once: it may be on its way */
    for (u32 i = 0; i < f->nl; i++) if (filter.known || l[i].which == 57u) lit |= filter_lit(l[i].which, &w) << i;
    change = lit ^ filters.lit;
    filters.lit = lit;
    for (u32 i = 0; i < f->nl; i++) {
        if (!(change >> i & 1u)) continue;
        if (lit >> i & 1u) stamp_lamp(&l[i], 0);
        else rows(BLOB + p->pic, l[i].x, l[i].y, l[i].x + l[i].w, l[i].y + l[i].h, 0);
    }
    if (!h || h->kind != FILTERS || h->byte < F_BPM || h->byte > F_KEY) h = 0;
    if ((u32)h != filters.held) {                               /* minus or plus, while a finger is on it */
        const hit_t *was = (const hit_t *)filters.held;
        if (was) rows(BLOB + p->pic, was->box[0], was->box[1], was->box[2], was->box[3], 0);
        if (h) rows(BLOB + p->pic, h->box[0], h->box[1], h->box[2], h->box[3], p->lit[1u + 2u * light]);
        filters.held = (u32)h;
    }
    for (u32 i = 0; i < f->nf && i < 8u; i++, d++) {
        if (!filter.known && d->src != 54u) continue;
        u32 k = (d->src == 50u ? w.bpm : d->src == 51u ? w.range : d->src == 54u ? R32(TOTAL) : w.key | own(OWN_KEY) << 8) << 1 | 1u;
        if (filters.last[i] == k) continue;
        filters.last[i] = k;
        char s[48], *o = s;
        u32 n = k >> 1, a = (w.key - 1u) & 1u, hour = (w.key - 1u) / 2u;
        switch (d->src) {
        case 50: if (n) o = num(o, n); else o = add_text(o, "---"); break;
        case 51: *o++ = '`'; o = num(o, n); o = add_text(o, " %"); break;
        case 52: if (w.key) o = key_named(o, w.key); else o = add_text(o, "--"); break;
        case 53:                    /* what the database takes with it: an hour less and more, and the other side */
            if (!w.key) break;
            o = add_text(key_named(o, (hour + 11u) % 12u * 2u + a + 1u), "   ");
            o = add_text(key_named(o, (hour + 1u) % 12u * 2u + a + 1u), "   ");
            o = key_named(o, hour * 2u + !a + 1u);
            break;
        case 54: o = num(o, n); o = add_text(o, n == 1u ? " track" : " tracks"); break;
        }
        *o = 0;
        field(d, s);
        ui_count[5]++;
    }
}
