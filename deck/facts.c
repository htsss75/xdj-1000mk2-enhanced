/* facts.c -- BPM, key, length and artist of the tracks in a list (part of lists.c).
 *
 * The firmware's lists have one text beside the title at most, and BPM and key only when
 * the list is sorted by one of them. But the task that reads the lists knows which track
 * each line is, and whether its key goes with that of the track that is loaded. So we ask
 * the database for the rest, with the question of cards.c: one track at a time, only for
 * lines that are seen and only when the list stands still. The last answers are kept.
 *
 * An answer counts if the title in it is the one in the line: a list may be of files that
 * are in no database, or another stick may have come. */
#define BROWSER  0x0B2158C8u        /* -> what that task keeps */
#define WHICH    4u                 /* in it: which of its six lists is seen */
#define DEVICE   0x6C4Cu            /* -> {there, 0 = this player, its number} */
#define SLOT     0x6C7Cu            /* 1 SD, 2 USB. In the list the firmware opens itself when TRACK SEARCH is pressed over another one: 3, as the database counts */
#define ITEMS    0x12498u           /* six times {count, nine times {track, picture, cover, .., 0x11: the key goes, 0x14: text}} */
#define TAGGED   0x178D4u           /* and such a table for TAG LIST */
#define ITEM     0x114u
#define FACTS    64u
#define ALIKE    24u                /* so many letters of a title are compared */
#define NO_REPLY 300u               /* pictures, for an answer */

typedef struct { u32 source, id, sum, used; u16 bpm, secs, key[9], artist[33]; } fact_t;      /* bpm x10. All empty: there is nothing to know */
static int is_track(u32 number);    /* lists.c. What SEARCH finds is mixed */
static fact_t fact[FACTS];
static struct {
    u32 source, id, sum, since;     /* what has been asked for; id 0 = nothing */
    u32 key;                        /* it was the loaded track, for its key */
    u32 top, still;                 /* the first line that is seen, and since when it is that one */
    u32 count;                      /* goes up with every answer */
} facts;

static u32 facts_source(void)       /* where the list's tracks are, as in link.c. 0 = nowhere we could ask */
{
    u32 o = R32(BROWSER);
    if (!in_ram(o)) return 0;
    u32 d = R32(o + DEVICE), slot = R32(o + SLOT) == 3u ? 3u : R32(o + SLOT) + 1u;
    if (!in_ram(d) || R32(d) != 1u || R32(d + 4u) > 1u || R32(d + 8u) - 1u > 3u || slot - 2u > 1u) return 0;
    return 0x10000u | slot << 8 | (R32(d + 4u) ? R32(d + 8u) : 0);
}

static u32 title_sum(u32 at)
{
    u32 h = 1;
    for (u32 i = 0, c; i < ALIKE && (c = R16(at + 2u * i)); i++) h = h * 33u ^ c;
    return h;
}

static u32 item(u32 r)              /* line r of the list, as that task has it; 0 = it is about to change */
{
    u32 o = R32(BROWSER), n;
    if (!in_ram(o) || (n = R32(o + WHICH)) > 5u) return 0;
    o += R32(MODEW) == 3u ? TAGGED : ITEMS + 0x9B8u * n;
    if (r - 1u > 8u || r > R32(o)) return 0;
    o += 4u + ITEM * (r - 1u);
    return R32(o) && title_sum(o + 0x14u) == title_sum(TEXT(0, r) + 2u) ? o : 0;
}

static fact_t *fact_of(u32 source, u32 id, u32 sum)
{
    for (fact_t *f = fact; f < fact + FACTS; f++)
        if (f->id == id && f->source == source && f->sum == sum) { f->used = ui_count[0]; return f; }
    return 0;
}

static void facts_keep(const detail_t *d)       /* d 0: no answer has come */
{
    fact_t *f = fact;
    for (u32 i = 1; i < FACTS; i++) if (ui_count[0] - fact[i].used > ui_count[0] - f->used) f = fact + i;
    int right = d && d->id == facts.id && d->source == facts.source && title_sum((u32)d->title) == facts.sum;
    f->source = facts.source; f->id = facts.id; f->sum = facts.sum; f->used = ui_count[0];
    f->bpm = right && d->bpm < 65536u * 10u ? (u16)(d->bpm / 10u) : 0;
    f->secs = right && d->secs < 6000u ? (u16)d->secs : 0;
    f->key[0] = f->artist[0] = 0;
    if (right) { copy_text(f->key, d->key, 9); copy_text(f->artist, d->artist, 33); }
    facts.id = 0; facts.count++;
}

static void facts_forget(void) { for (u32 i = 0; i < FACTS; i++) fact[i].id = 0; loaded.id = 0; }

/* The loaded track is asked for in the same way, once: with a list open the firmware tells nobody about a new one */
static int facts_loaded(void) { return loaded.id == link.id && loaded.source == link.source; }
static void facts_key(const detail_t *d)        /* d 0: no answer has come */
{
    tone_t k = {.major = -1};
    if (d && d->id == facts.id && d->source == facts.source) key_read(d->key, &k);
    if (k.major != loaded.major || k.minor != loaded.minor) loaded.count++;
    loaded.major = k.major; loaded.minor = k.minor;
    loaded.source = facts.source; loaded.id = facts.id;
    facts.id = 0;
}

/* once per picture of a list. rows: its columns want them */
static void facts_step(u32 line, int rows)
{
    u32 now = ui_count[0], top = R32(TOP);
    if (about[0].fresh) {
        detail_t *d = (detail_t *)swap(&about[0].fresh, 0);
        if (d && facts.id && (!d->id || (d->id == facts.id && d->source == facts.source))) { if (facts.key) facts_key(d); else facts_keep(d); }      /* another one: it was waited for no longer */
        drop((u32)d);
    }
    if (top != facts.top) { facts.top = top; facts.still = now; }
    if (facts.id && now - facts.since > NO_REPLY) { if (facts.key) facts_key(0); else facts_keep(0); }
    if (facts.id || now & 1u) return;
    if (link.id && !facts_loaded()) {
        facts.source = link.source; facts.id = link.id; facts.since = now; facts.key = 1;
        link_send(DETAILS, 0, facts.source, facts.id);
        return;
    }
    if (!rows || now - facts.still < 6u) return;
    u32 source = facts_source();
    if (!source) return;
    for (u32 i = 0; i <= LINES; i++) {
        u32 r = i ? i : line, at = r ? item(r) : 0, sum;
        if (!at || (typing() && !is_track(R32(at + 4u) & 0xFFu)) || fact_of(source, R32(at), sum = title_sum(at + 0x14u))) continue;
        facts.source = source; facts.id = R32(at); facts.sum = sum; facts.since = now; facts.key = 0;
        link_send(DETAILS, 0, source, facts.id);
        return;
    }
}
