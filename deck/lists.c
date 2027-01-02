/* lists.c -- BROWSE and TAG LIST in the 1500X's look (part of ui.c).
 *
 * The firmware keeps what its list shows in one place: a title, seven lines of
 * two texts each, which one is chosen, pictures and covers, how long the list is
 * and which line is the first. It is written by the task that draws, so what we
 * read is never half done. Its own drawing (54 lists for the 2D engine in every
 * picture) is not sent; we paint the lines that changed.
 *
 * SEARCH has the same lines, but five of them: under them is the firmware's own keyboard.
 *
 * On the left are the categories, as on the 1500X. That is the first level of a
 * stick, where the cursor goes through them; further down it shows the seven that
 * were seen last, and a finger on one leads there, see drive.c. */
#define TEXT(c, r) (0x0DA77E0Cu + 0x110Cu * (c) + 0x220u * (r))     /* u16 length, UTF-16. r: 0 the title, 1..7 the lines; c: 1 the text on the right, or what is in the chosen line */
#define CHOSENAT  0x1Cu             /* so far before the text: 8 = chosen */
#define INK       0x18u             /* the text's colour: 0 white, 1 grey, it cannot be chosen now, 2 the track that is loaded, 3 one that was played already */
#define PICTURENO 0x14u             /* u16: which small picture, see marks.py */
#define HASCOVER  0x0Cu
#define COVERAT   0x04u             /* -> the picture in COVERS */
#define TOPOF(c)   R32(TEXT(c, 0) - 0x20u)                          /* each of the two columns has its own: the first line that is seen, */
#define TOTALOF(c) R32(TEXT(c, 0) - 0x24u)                          /* and how many there are */
#define KIND      0x0DA77D94u       /* 3 tracks, 4 tracks with a text on the right, 6 tracks and more about the chosen one (7 in TAG LIST), 0 names */
#define TOTAL     0x0DA77DE8u       /* lines */
#define TOP       0x0DA77DECu       /* the first that is seen */
#define LINES 7u
#define PIC_SOURCE_1 0x4Fu          /* rekordbox, */
#define PIC_SOURCE_2 0x50u          /* player 1, and so on, */
#define PIC_SOURCE_3 0x54u          /* a stick */
#define PIC_SOURCES  0x63u          /* the level above: which player or stick */
#define PIC_LOADED   0x5Au
#define PIC_BPMS     0x85u          /* sorted by them */
#define PIC_TIMES    0x92u
#define PIC_KEYS     0x8Bu
#define PIC_TRACKS   0x83u          /* by their names, and the category of all of them */
#define PIC_AS_IT_WAS 0xA1u         /* DEFAULT in SORT */
#define PIC_ALPHABET 0xA2u          /* the line there for PIC_TRACKS */
#define PIC_ARROW    0xF0u          /* ours */
#define PIC_SORT     0xA6u          /* that window, and the line that opens it in the menu of some lists */
#define PIC_MORE     1u             /* in a window: a push opens another one */
#define PIC_CANCEL   0x9Eu
#define PIC_OK       0x9Du          /* that everything is to be deleted */
#define PIC_CHOICE   0x64u          /* it could be chosen; the one that is has a tick */
#define PIC_PLAIN    0x63u
#define PIC_BEFORE   0x24u
#define PIC_SEARCH   0x91u
#define PIC_ARTIST   7u             /* one of them, */
#define PIC_ALBUM    2u
#define PIC_ARTISTS  0x81u          /* and the category */
#define PIC_ALBUMS   0x82u
#define TYPED 41u                   /* a field_t's src for a text that may be cut */

#define FUNNEL 714                  /* on the right of the list's name, from here on: TRACK FILTER, when it can be used */
#define CARD_END 540                /* INFO of the loaded track: so far go the lines, then comes its cover */

#include "facts.c"

typedef struct { s16 y, high, x, end, art, icon, text, base, bpm, bpm_end, key, key_text, wide, wide_text, less, less_text, time, time_end, bar, bar_wide, head, head_high, head_base,
                 title, title_base, title_end, crumb_base, under_base, cats_end, sort, cats_x, mark, cats[8];
                 u8 letters, heads, labels, small, large, big, pad[2];
                 u16 odd, even, lit, open, white, green, grey, hair, panel, thumb, soft, played, sorted, nocover, nonote, body, on, on_green, on_played, on_grey, band, names, box, boxes, nmarks, hole;      /* white: letters. on...: on the lit line. band: under the columns' names. box: a category, boxes: between two */
                 u32 marks; } lists_t;
typedef struct { u8 number, letter, category, pad; char name[16], label[12]; } mark_name_t;
static const lists_t *lists(void) { return (const lists_t *)(BLOB + B->lists) + light; }

static struct {
    u32 line[LINES + 1u], cat[LINES], head, title, bar;             /* what is painted: a sum of all that it depends on, 0 = nothing */
    u8 cover[LINES + 1u];                                           /* and which of small[], + 1 */
    u32 sum[LINES + 1u];                                            /* the covers' */
    u8 cats[LINES];                 /* the categories that were seen last, 0 none */
    u8 chosen;                      /* the one it is in */
    u8 first;                       /* it is the level of the categories itself */
    u8 leads;                       /* the picture of the line chosen on INFO of the loaded track, until it is known where that led */
    u8 tracks;
    u8 sorting;                     /* a window is over it: SORT, or another one of its menu */
    u8 past;                        /* the tracks that were loaded before: the window over the playing screen, as a list */
    u8 from;                        /* so many of the firmware's seven lines are above the first that is seen: SEARCH has room for five */
    u8 shift;                       /* the same for the categories */
    u32 sort[LINES + 1u];
    u8 info;                        /* the panel about the chosen track is there; its lines are in sort[] */
    u32 art;                        /* the cover in it */
    u8 card;                        /* INFO of the loaded track: its lines are short, its cover beside them is large */
    u8 rows;                        /* so many of that one's rows are painted, by eights */
    u32 facts;                      /* how many answers there were when the columns were painted */
    u8 cells[LINES + 1u];           /* 1 its key goes, 2 what we ask for is there */
    u32 columns;
    u32 all;                        /* what every line depends on: if that is another, all are painted */
} seen;

/* The chosen line's text, if it is too long for its column, goes to and fro as on the original: it waits, moves on
 * until its end is seen, waits, and starts again. A step in every sixth picture, and only
 * the rows with letters and the letters that are seen */
#define ROLL_WAIT 80u               /* pictures */
#define ROLL_STEP 4
static struct {
    u8 line, f;                     /* 0: none */
    s16 x, y, end, base;
    u16 ink, back;
    int over, at;                   /* so much of it does not fit, so far it is */
    u32 since;
} roll;

static void lists_renew(void)
{
    for (u32 i = 0; i <= LINES; i++) seen.line[i] = 0;
    for (u32 i = 0; i < LINES; i++) seen.cat[i] = 0;
    seen.head = seen.title = seen.bar = 0;
    seen.sorting = seen.info = seen.from = seen.card = seen.past = 0;
    facts_forget();
    roll.line = 0;
}

static const mark_name_t *mark_name(u32 number)
{
    const mark_name_t *m = (const mark_name_t *)(BLOB + lists()->marks);
    for (u32 i = 0; i < lists()->nmarks; i++, m++) if (m->number == number) return m;
    return 0;
}
static u32 picture_no(u32 c, u32 r) { return R16(TEXT(c, r) - PICTURENO) & 0xFFu; }
static int is_track(u32 number) { const mark_name_t *m = mark_name(number); return m && m->letter < 32u + 3u; }      /* a note, or what stands for it */
static u32 rows_seen(void) { return typing() ? 5u : LINES; }
static u32 top_seen(void) { return R32(TOP) + seen.from; }
static int line_y(u32 r) { const lists_t *g = lists(); return g->y + ((int)r - 1 - seen.from) * g->high; }
static u32 plain(u32 r) { return (r - seen.from) & 1u ? lists()->odd : lists()->even; }        /* a line that is not chosen */
static int category(u32 number) { const mark_name_t *m = mark_name(number); return m && m->category; }
static int window(void) { return (R8(POPUP) & 8u) != 0; }      /* its lines are then in place of those on the right */
static int sorting(void) { return window() && R32(MODEW) != 1u; }
static int earlier(void) { return window() && R32(MODEW) == 1u; }           /* LOAD PREVIOUS TRACK */
static u32 chosen_line(u32 c)
{
    for (u32 r = 1; r <= LINES; r++) if (R32(TEXT(c, r) - CHOSENAT) & 8u) return r;
    return 0;
}
static int card_open(void) { return R32(MODEW) == 4u; }        /* INFO of the loaded track, a screen of its own */
static int rating(void) { return card_open() && R32(TEXT(0, chosen_line(0)) - CHOSENAT) & 0x80u; }          /* its stars are being changed with the selector */
static int info_open(void) { return R32(MODEW) - 2u < 2u && !sorting() && !typing() && R32(KIND) - 6u < 2u; }
static u32 line_count(void) { return TOTALOF(window()); }
static u32 line_top(void) { return TOPOF(window()); }
/* INFO has nothing to tell of the chosen line, a category or a playlist: on the original the button does nothing then */
static int nothing_told(void) { return R32(MODEW) - 2u < 2u && !window() && !typing() && (!R32(KIND) || !R32(TOTAL)); }
static int source_level(void) { u32 n = picture_no(0, 0); return n == PIC_SOURCES || n == PIC_SOURCE_1 || n - PIC_SOURCE_2 < 4u || n == PIC_SOURCE_3; }
static int first_level(void) { return R32(MODEW) == 2 && !typing() && category(picture_no(0, 1)); }
static int nowhere(void)            /* LINK or rekordbox, and no stick or library chosen, or none there: it has no categories */
{
    u32 n = picture_no(0, 0);
    return R32(MODEW) == 2 && !typing() && (n == PIC_SOURCES || n == PIC_SOURCE_1) && !category(picture_no(0, 1));
}

/* a text in its box, which starts and ends on an even column */
static void say(u32 f, u32 align, int x, int base, int x0, int y0, int x1, int y1, u32 col, u32 back, char *s)
{
    field_t d = {align ? 0 : TYPED, (u8)f, (u8)align, 0, (s16)x, (s16)base, (s16)x0, (s16)y0, (s16)x1, (s16)y1, (u16)col, (u16)back};
    field(&d, s);
}
static void say_icon(u32 f, u32 number, int x, int base, int y0, int y1, u32 col, u32 back)     /* x even */
{
    const mark_name_t *m = mark_name(number);
    int w = glyph(font((int)f), 32)->adv >> 6;
    char s[2] = {m ? (char)m->letter : 0, 0};
    say(f, 0, x, base, x, y0, x + w, y1, col, back, s);
}
static char *add_text(char *o, const char *s) { while (*s) *o++ = *s++; return o; }

static u32 sum_text(u32 h, u32 at)
{
    at += 2u;
    for (u32 i = 0, c; i < 90u && (c = R16(at + 2u * i)); i++) h = h * 33u ^ c;
    return h;
}

/* ------------------------------------------------------------- covers -- */
/* Made small once, and kept: the same ones come again and again while a list is moved. Each line has a copy of its
 * cover, 109 x 117 in a frame of two, and nothing says whose it is: a sum of some of its colours stands for it */
#define SMALLS 48u
#define SIDE   38u
#define ACROSS 113u                 /* columns, with the frame */
static struct { u32 sum, used; } small[SMALLS];
static u16 *small_at;               /* theirs, from the firmware's heap */
static u32 small_done;              /* the picture in which one was made: that is enough work for one */

static u32 cover_sum(u32 r)         /* 0 = it has none, or not yet */
{
    u32 at = R32(TEXT(0, r) - COVERAT), sum = 1;
    if (R32(TEXT(0, r) - HASCOVER) != 1u || !in_ram(at & ~2u)) return 0;
    for (u32 i = 1; i < 240u; i++) sum = sum * 33u ^ R16(at + 2u * 57u * i);    /* 57 * 240 = all of its 113 * 121 */
    return sum | 1u;
}

static u32 small_cover(u32 r)       /* the cover of line r: which one + 1, 0 = none, or not yet */
{
    u32 sum = seen.sum[r], old = 0;
    if (!sum) return 0;
    for (u32 i = 0; i < SMALLS; i++) {
        if (small[i].sum == sum) { small[i].used = ui_count[0]; return i + 1u; }
        if (ui_count[0] - small[i].used > ui_count[0] - small[old].used) old = i;
    }
    if (small_done == ui_count[0]) return 0;
    if (!small_at) small_at = (u16 *)keep(SMALLS * SIDE * SIDE * 2u);        /* 150 KB, once */
    if (!small_at) return 0;
    small_done = ui_count[0];
    art_shrink(small_at + old * SIDE * SIDE, SIDE, SIDE, R32(TEXT(0, r) - COVERAT) + 2u * (2u * ACROSS + 2u), 2u * ACROSS, 109u * 256u / SIDE, 117u * 256u / SIDE);
    small[old].sum = sum == cover_sum(r) ? sum : 0; small[old].used = ui_count[0];     /* the firmware may have put another one there meanwhile */
    return small[old].sum ? old + 1u : 0;
}

static void cover_put(u32 r, u32 which, u32 back)
{
    const lists_t *g = lists();
    int y = line_y(r), x = g->art;
    seen.cover[r] = (u8)which;
    if (!which) {                   /* a note, on a square a little lighter than the line */
        fill(x, y, x + (int)SIDE, y + g->high, back);
        if (!is_track(picture_no(0, r))) return;        /* an artist among what was found */
        fill(x + 2, y + 2, x + (int)SIDE - 2, y + g->high - 2, g->nocover);
        say_icon(g->small, 4, x + (int)SIDE / 2 - 9, y + g->mark - 1, y + g->mark - 21, y + g->mark - 1, g->nonote, g->nocover);
        return;
    }
    const u16 *p = small_at + (which - 1u) * SIDE * SIDE;
    for (u32 j = 0; j < SIDE; j++) {
        volatile u32 *o = (volatile u32 *)(L + ((u32)y + j) * 800u + (u32)x);
        for (u32 i = 0; i < SIDE; i += 2, p += 2) *o++ = p[0] | (u32)p[1] << 16;
    }
    fill(x, y + (int)SIDE, x + (int)SIDE, y + g->high, 0);  /* a line is a row higher than a cover */
}

/* -------------------------------------------------------------- lines -- */
/* "122.0 bpm - 2A", or "2A - 122.0 bpm": its two parts, and 0 if it is another text */
static int bpm_and_key(u32 at, char *bpm, u16 *key)
{
    u16 t[24];
    u32 n = 0, dash = 0;
    for (at += 2u; n < 23u && (t[n] = R16(at + 2u * n)); n++) if (n > 1u && t[n] == ' ' && t[n - 1u] == '-' && t[n - 2u] == ' ') dash = n;
    t[n] = 0;
    u32 first = 0, end = dash ? dash - 2u : n, from = dash ? dash + 1u : n;     /* the BPM, the key */
    if (dash && t[n - 1u] == 'm' && t[n - 2u] == 'p') { first = dash + 1u; end = n; from = 0; t[dash - 2u] = 0; }
    if (end < first + 5u || t[end - 1u] != 'm' || t[end - 2u] != 'p' || t[end - 3u] != 'b' || t[end - 4u] != ' ') return 0;
    for (end -= 4u; first < end && end - first < 8u; first++) *bpm++ = (char)t[first];
    *bpm = 0;
    while ((*key++ = t[from])) from++;
    return 1;
}

static u32 driving(void);           /* a finger's way to another list is not over: what is on the way there is not shown */
static u32 ordering(void);          /* a finger is on a column's name: what the list is going to be sorted by */
static int order_chosen(void) { return R16(TEXT(1, 0) + 2u) != 0; }
static u32 ordered_by(void)         /* what it is sorted by, if that was chosen. All tracks of a stick are by their names as they come */
{
    u32 to = ordering(), by = !to ? order_chosen() ? picture_no(1, 0) : 0 : to == PIC_ALPHABET ? PIC_TRACKS : to == PIC_AS_IT_WAS ? 0 : to;
    return by ? by : picture_no(0, 0) == PIC_TRACKS ? PIC_TRACKS : 0;
}

enum { NO_COLUMN = 0, BPM_KEY = 1, WORDS = 2, TIMES = 4, ARTISTS = 8 };       /* WORDS: the firmware's text, what the list is sorted by. The last two if they are wanted, see page.c */
static u32 right_column(void)       /* what stands on the right in this list */
{
    u32 kind = typing() ? 3u : R32(KIND);       /* there the firmware tells about the chosen line instead */
    if (kind != 3u && kind != 4u) return NO_COLUMN;
    u32 ask = facts_source(), more = !ask ? 0 : (own(OWN_TIMES) ? TIMES : 0) | (own(OWN_ARTISTS) || typing() ? ARTISTS : 0);     /* in SEARCH the firmware tells the artist too */
    if (kind == 3u) return ask ? BPM_KEY | more : NO_COLUMN;
    char bpm[8];
    u16 key[24];
    for (u32 r = 1; r <= LINES; r++) if (R16(TEXT(1, r) + 2u)) {
        if (bpm_and_key(TEXT(1, r), bpm, key)) return BPM_KEY | more;
        return !ask ? WORDS : BPM_KEY | WORDS | (picture_no(1, 0) == PIC_TIMES ? 0 : more & TIMES);        /* in the artist's place */
    }
    return BPM_KEY | more;
}
static int asked_for(u32 columns) { return R32(KIND) != 4u || typing() || columns & WORDS; }      /* BPM and key, not as the firmware's text */
static int from_facts(u32 columns) { return columns & (TIMES | ARTISTS) || (columns & BPM_KEY && asked_for(columns)); }
static int column_at(u32 columns)   /* where the first one starts */
{
    const lists_t *g = lists();
    if (!(columns & BPM_KEY)) return columns ? g->wide : g->end;
    return columns & (WORDS | ARTISTS) ? g->less : columns & TIMES ? g->time : g->bpm;
}

static u32 cell_state(u32 r)        /* of seen.cells[] */
{
    u32 at = item(r);
    const fact_t *f = at ? fact_of(facts_source(), R32(at), title_sum(at + 0x14u)) : 0;
    return at ? (u32)(f ? goes_with(R8(at + 0x11u), f->key) : R8(at + 0x11u) != 0) | (u32)(f != 0) << 1 : 0;
}

/* artist, length, BPM and key of a line */
static void cells_paint(u32 r, u32 columns, u32 ink, u32 back)
{
    const lists_t *g = lists();
    int y = line_y(r), e = y + g->high, base = y + g->base, goes;
    char bpm[8], s[40];
    u16 key[24];
    const fact_t *f = 0;
    u32 hair = back == g->lit ? back : g->hair;
    bpm[0] = 0; key[0] = 0;
    if (from_facts(columns)) {
        u32 at = item(r);
        f = at ? fact_of(facts_source(), R32(at), title_sum(at + 0x14u)) : 0;
        seen.cells[r] = (u8)cell_state(r);
    }
    if (columns & ARTISTS) {
        int to = columns & TIMES ? g->time : g->bpm;
        *letters(f ? f->artist : 0, f ? 32 : 0, s) = 0;
        fill(g->less, y, g->less + 1, e, hair); fill(g->less + 1, y, g->less_text, e, back);
        say(g->letters, 0, g->less_text, base, g->less_text, y, to - 2, e, ink, back, s);
        fill(to - 2, y, to, e, back);
    }
    if (columns & TIMES) {
        char *o = s;
        if (f && f->secs) { if (f->secs < 600u) *o++ = '0'; o = num(o, f->secs / 60u); *o++ = ':'; *o++ = (char)('0' + f->secs % 60u / 10u); *o++ = (char)('0' + f->secs % 10u); }
        *o = 0;
        fill(g->time, y, g->time + 1, e, hair); fill(g->time + 1, y, g->time + 2, e, back);
        say(g->letters, 2, g->time_end, base, g->time + 2, y, g->bpm, e, ink, back, s);
    }
    if (asked_for(columns)) {
        goes = seen.cells[r] & 1u;
        if (f) {
            char *o = bpm;
            if (f->bpm && f->bpm < 10000u) { o = num(o, f->bpm / 10u); *o++ = '.'; *o++ = (char)('0' + f->bpm % 10u); *o = 0; }
            copy_text(key, f->key, 9);
        }
    } else {
        if (!bpm_and_key(TEXT(1, r), bpm, key)) bpm[0] = 0, key[0] = 0;
        goes = goes_with(picture_no(1, r) == PIC_GOES, key);
    }
    fill(g->bpm, y, g->bpm + 1, e, hair); fill(g->bpm + 1, y, g->bpm + 2, e, back);
    say(g->letters, 2, g->bpm_end, base, g->bpm + 2, y, g->key - 2, e, ink, back, bpm);
    fill(g->key - 2, y, g->key, e, back);
    fill(g->key, y, g->key + 1, e, hair); fill(g->key + 1, y, g->key_text, e, back);
    *key_text(key, s, own(OWN_KEY), 0) = 0;
    say(g->letters, 0, g->key_text, base, g->key_text, y, g->end, e, !goes ? ink : back == g->lit ? g->on_green : g->green, back, s);
}

static u32 ink_of(u32 t, u32 on)        /* on: the line is lit */
{
    const lists_t *g = lists();
    u32 ink = R32(t - INK);
    if (on) return ink == 3u ? g->on_played : ink == 2u ? g->on_green : ink == 1u ? g->on_grey : g->on;
    return ink == 3u ? g->played : ink == 2u ? g->green : ink == 1u ? g->grey : g->white;
}

static int text_wide(u32 f, const char *s)
{
    int w = 0;
    for (; *s; s++) w += step(font((int)f), s);
    return (w + 63) >> 6;
}
static void roll_step(u32 side)
{
    u32 now = ui_count[0];
    if (!roll.line || now % 6u || now - roll.since < ROLL_WAIT) return;
    if (roll.at >= roll.over) { seen.line[roll.line] = 0; roll.line = 0; return; }     /* it was at its end for a while: paint it as it was */
    char s[100], *from = s, *to;
    *letters((const volatile u16 *)(TEXT(side, roll.line) + 2u), 90, s) = 0;
    roll.at += ROLL_STEP;
    if (roll.at >= roll.over) { roll.at = roll.over; roll.since = now; }
    int x = (roll.x - roll.at) * 64, w;
    while (*from && x + (w = step(font(roll.f), from)) < (roll.x - 4) * 64) x += w, from++;
    for (w = x, to = from; *to && w < (roll.end + 4) * 64; to++) w += step(font(roll.f), to);
    *to = 0;
    field_t d = {0, roll.f, 0, (u8)(x & 63), (s16)(x >> 6), roll.base, roll.x, (s16)(roll.y + 6), roll.end, (s16)(roll.y + 34), roll.ink, roll.back};
    field(&d, from);
}

static void line_paint(u32 r, u32 side, u32 columns)
{
    const lists_t *g = lists();
    char s[100];
    u32 dim = side && !seen.past;   /* what is in the chosen category */
    u32 t = TEXT(side, r), there = r <= R32(TOTAL) || side, chosen = !dim && there && R32(t - CHOSENAT) & 8u, tracks = seen.tracks;
    u32 back = chosen ? g->lit : plain(r), no = picture_no(side, r), loaded = !dim && R32(t - INK) == 2u;
    int y = line_y(r), e = y + g->high, base = y + g->base, less = tracks ? 0 : g->icon - g->art - 12;
    int end = seen.info ? g->sort - 2 : seen.card ? CARD_END : g->end, right = columns ? column_at(columns) : end;
    if (seen.card && there && (no == PIC_GOES || no == PIC_KEY)) *key_text((const volatile u16 *)(t + 2u), s, own(OWN_KEY), 0) = 0;
    else *letters((const volatile u16 *)(t + 2u), there ? 90 : 0, s) = 0;
    if (roll.line == r) roll.line = 0;
    if (!s[0] && !(seen.card && there && mark_name(no))) {      /* no such line. What is not known of the loaded track is one */
        fill(g->x, y, end, e, back);
        seen.cover[r] = 0;
        return;
    }
    int icon = g->icon - less, text = g->text - less;
    if (seen.card && chosen && rating()) back = g->open;
    u32 on = back == g->lit, green = on ? g->on_green : g->green, ink = seen.card && no == PIC_GOES ? green : dim ? g->soft : ink_of(t, on);
    if (tracks) { fill(g->x, y, g->art, e, back); fill(g->art + (int)SIDE, y, icon, e, back); cover_put(r, small_cover(r), back); }
    else fill(g->x, y, icon, e, back);
    int wide = glyph(font(g->small), 32)->adv >> 6;
    fill(icon, y, icon + wide, y + g->mark - 21, back); fill(icon, y + g->mark + 1, icon + wide, e, back);
    if (tracks && !mark_name(no)) no = 4;
    say_icon(g->small, loaded ? PIC_LOADED : no, icon, y + g->mark, y + g->mark - 21, y + g->mark + 1, loaded || no == PIC_GOES ? green : dim ? g->grey : on ? g->on : g->white, back);
    fill(icon + wide, y, text, e, back);
    int over = chosen ? text_wide(g->letters, s) - (right - 2 - text) : 0;
    if (over > 0) {
        roll.line = (u8)r; roll.f = g->letters; roll.x = (s16)text; roll.y = (s16)y; roll.end = (s16)(right - 2); roll.base = (s16)base;
        roll.ink = (u16)ink; roll.back = (u16)back; roll.over = over; roll.at = 0; roll.since = ui_count[0];
    }
    if (seen.card && chosen && rating()) {          /* room for how that is done */
        right -= 150;
        char how[24];
        *add_text(how, "TURN, THEN PUSH") = 0;
        say(g->labels, 2, right + 138, base - 2, right, y, right + 150, e, g->white, back, how);
    }
    say(g->letters, 0, text, base, text, y, right - 2, e, ink, back, s);
    fill(right - 2, y, right, e, back);
    if (!columns) return;
    if (columns & WORDS) {
        int all = columns & BPM_KEY, to = !all ? g->end : columns & TIMES ? g->time : g->bpm, from = all ? g->less_text : g->wide_text;
        fill(right, y, right + 1, e, chosen ? back : g->hair); fill(right + 1, y, from, e, back);
        *letters((const volatile u16 *)(TEXT(1, r) + 2u), 60, s) = 0;
        say(g->letters, 0, from, base, from, y, to - (all ? 2 : 0), e, ink, back, s);
        if (!all) return;
        fill(to - 2, y, to, e, back);
    }
    cells_paint(r, columns, ink, back);
}

static int can_order(u32 columns)   /* a finger on a column's name sorts this list */
{
    return columns & BPM_KEY && !window() && !seen.info && !seen.card && !seen.past && R32(MODEW) == 2u && !typing();
}

/* a column's name, from x0 on: it starts at x, or ends there. With an arrow if a finger can have the list sorted by it, or if
 * it is. How far that is painted */
static int name_paint(const char *name, int ends, int x, int x0, int x1, int is, int can)
{
    const lists_t *g = lists();
    int y = g->head, e = y + g->head_high, base = y + g->head_base, at = x1;
    u32 ink = is ? g->sorted : g->names;
    char s[40];
    *add_text(s, name) = 0;
    if (is | can) {                                             /* five of its picture's 20 columns are free at each side */
        at = (ends ? x - 14 : x + text_wide(g->heads, s) + 2) & ~1;
        say_icon(g->small, PIC_ARROW, at, base + 6, y, e, ink, g->band);
        if (ends) x = at - 1;
    }
    say(g->heads, ends ? 2 : 0, x, base, x0, y, at, e, ink, g->band, s);
    return is | can ? at + 20 : x1;
}

/* the names over the columns, and where in the list the cursor is */
static void head_paint(u32 columns, u32 line, u32 total)
{
    const lists_t *g = lists();
    const mark_name_t *m = mark_name(picture_no(seen.first | seen.past, 1));
    char s[100], *o = s;
    int y = g->head, e = y + g->head_high, base = y + g->head_base, right = columns ? column_at(columns) : seen.info ? g->sort - 2 : g->end, x = g->x, can = can_order(columns);
    u32 by = ordered_by();
    if (typing()) { if (total) o = add_text(o, total == 1u ? "Result" : "Results"); }
    else if (m && total) {
        if (can && !seen.first) x = name_paint(m->name, 0, x + 12, x, right, by == PIC_TRACKS, 1);
        else o = add_text(o, m->name);
    }
    if (seen.past && !total) o = add_text(o, "No other track yet");
    else if (!total && filter_button() == 2u) o = add_text(o, "No track matches the filter");
    if (total && !seen.first) { if (x == g->x) o = add_text(o, "   "); o = num(o, line); o = add_text(o, " / "); o = num(o, total); }
    *o = 0;
    say(g->heads, 0, x == g->x ? x + 12 : x + 8, base, x, y, right, e, g->names, g->band, s);
    if (columns == NO_COLUMN) return;
    if (columns & (WORDS | ARTISTS)) {
        int all = columns & BPM_KEY, to = !all ? g->end : columns & TIMES ? g->time : g->bpm, is = (columns & WORDS) != 0;
        fill(right, y, right + 2, e, g->body);
        m = is ? mark_name(by) : 0;
        x = name_paint(m ? m->name : is ? "" : "Artist", 0, all ? g->less_text : g->wide_text, right + 2, to, m != 0, 0);
        fill(x, y, to, e, g->band);
        if (!all) return;
    }
    if (columns & TIMES) {
        fill(g->time, y, g->time + 2, e, g->body);
        name_paint("Time", 1, g->time_end, g->time + 2, g->bpm, 0, 0);
    }
    fill(g->bpm, y, g->bpm + 2, e, g->body);
    fill(name_paint("BPM", 1, g->bpm_end, g->bpm + 2, g->key, by == PIC_BPMS, can), y, g->key, e, g->band);
    fill(g->key, y, g->key + 2, e, g->body);
    fill(name_paint("Key", 0, g->key_text, g->key + 2, g->end, by == PIC_KEYS, can), y, g->end, e, g->band);
}

/* the colour that was chosen for the stick the list is on, in rekordbox or in the menu of its first level: the ground of the
 * stick at the top left. While one is being chosen it is that */
static const u16 TINT[] = {0, 0xA8F2u, 0xB0A3u, 0xBAA0u, 0x8BE0u, 0x2BE5u, 0x0BEFu, 0x1A78u, 0x69B4u};
static u32 tint(void) { u32 c = R32(COLOUR); return c < sizeof TINT / sizeof *TINT ? TINT[c] : 0; }
static void tint_icon(void)
{
    u32 c = tint(), theirs = lit(29u), is = c << 1 | theirs | 1u << 17;
    if (is == tinted) return;
    picture(NUMBERED, 0, ICON_W, NUMBERED); picture(0, NUMBERED, ICON_W, ICON_H);               /* not where the player's number is */
    const lamp_t *l = (const lamp_t *)(BLOB + V->lamps);
    for (u32 i = 0; theirs && i < V->nlamps; i++) if (l[i].which == 29u) stamp_lamp(&l[i], 0);
    tinted = is;
    for (int y = 0; c && y < ICON_H; y++)                       /* blue to white becomes this one to white */
        for (int x = y < NUMBERED ? NUMBERED : 0; x < ICON_W; x++) {
            volatile u16 *o = L + y * 800 + x;
            u32 light = *o >> 5 & 63u;
            *o = light <= ICON_BLUE ? (u16)c : mix((u16)c, 0xFFFF, (light - ICON_BLUE) * 15u / (63u - ICON_BLUE));
        }
}

static void title_paint(void)
{
    const lists_t *g = lists();
    u32 no = seen.past ? PIC_BEFORE : picture_no(0, 0), back = g->panel, white = g->white, grey = g->grey;
    int keys = typing();
    if (R32(MODEW) == 3) no = 0x5E;
    if (keys) no = PIC_SEARCH;
    const mark_name_t *m = mark_name(no), *c = !seen.first && !keys && R32(MODEW) == 2 && !category(no) && !source_level() ? mark_name(seen.chosen) : 0;
    char s[100];
    int x = g->title, y0 = 56, y1 = 94, base = c ? g->under_base : g->title_base, text = x + 28, button = filter_button() != 0, end = button ? FUNNEL - 4 : g->title_end;
    if (!m || !m->letter) m = 0, text = x;
    fill(74, 54, button ? FUNNEL : 800, 95, back);
    if (m) say_icon(g->small, no, x, base + 3, base - 17, y1, white, back);
    if (c) {
        *add_text(s, c->label) = 0;
        say(g->labels, 0, text, g->crumb_base, text, y0, end, g->crumb_base + 3, grey, back, s);
    }
    if (R32(MODEW) == 3) *add_text(s, "TAG LIST") = 0;
    else {
        char *o = letters((const volatile u16 *)(TEXT(seen.past, 0) + 2u), 90, s);
        if (keys) *o++ = '|';
        *o = 0;
    }
    if (keys && !R16(TEXT(0, 0) + 2u)) {       /* nothing yet: what can be looked for */
        fill(text, y0 + 7, text + 2, y1 - 9, white);
        *add_text(s, "Track, artist, album...") = 0;
        say(g->letters, 0, text + 8, base, text + 8, y0, end, y1, grey, back, s);
        return;
    }
    say(g->letters, 0, text, base, text, c ? g->crumb_base + 3 : y0, end, y1, white, back, s);
}

static void title_step(void)
{
    u32 h = sum_text(picture_no(0, 0) | (u32)typing() << 8 | (u32)seen.past << 9, TEXT(seen.past, 0));
    h = ((h * 33u ^ seen.chosen) * 33u ^ R32(COLOUR)) << 3 | 4u | (filter_button() != 0) << 1 | seen.first;
    if (seen.title != h) { seen.title = h; title_paint(); }
}

/* Playlists, artists, tracks and SEARCH come first (the user's wish), then the others as rekordbox has put them on the stick. The firmware
 * asks its database for one category after the other and makes the first level of the list of them. Here all are taken at once and
 * handed on in our order: so the column, the list and the selector go the same way, for a linked player that looks at this stick
 * as well. The names' numbers are the same on every stick. Nothing is written to it */
#define NEXT_CATEGORY ((u32 (*)(u32, u32, u16 *, u16 *))0x09366A22u)    /* (is it the first, stick, what it leads to, its name's number): 0 = there is one */
u32 ui_category(u32 first, u32 stick, u16 *what, u16 *name)
{
    static const u8 FIRST[] = {17, 2, 4, 20};       /* PLAYLIST, ARTIST, TRACK, SEARCH */
    static struct { u16 what, name; u32 rank; } all[40];
    static u32 count, next, ours;
    if (first) {
        ours = ui_on == 1u;
        count = next = 0;
        for (u16 w, n; ours && count < sizeof all / sizeof *all && !NEXT_CATEGORY(!count, stick, &w, &n); count++) {
            u32 rank = 0, i = count;
            while (rank < sizeof FIRST && FIRST[rank] != n) rank++;
            for (; i && all[i - 1u].rank > rank; i--) all[i] = all[i - 1u];
            all[i].what = w; all[i].name = n; all[i].rank = rank;
        }
    }
    if (!ours) return NEXT_CATEGORY(first, stick, what, name);
    if (next >= count) return ~0u;
    *what = all[next].what; *name = all[next++].name;
    return 0;
}

static void cat_paint(u32 i, u32 number, u32 how)       /* how: 0, 1 it is in it, 2 the cursor is on it */
{
    const lists_t *g = lists();
    int y = g->cats[i], e = g->cats[i + 1u] - 1, x0 = g->cats_x, x = g->cats_end, w = glyph(font(g->large), 32)->adv >> 6, l = (x0 + x - w) / 2 & ~1;
    u32 back = how == 2u ? g->lit : how ? g->open : g->box, ink = how == 2u ? g->on : how ? g->green : g->grey;
    const mark_name_t *m = number ? mark_name(number) : 0;
    fill(x0, e, x, e + 1, g->boxes);
    if (!m) { fill(x0, y, x, e, g->box); return; }
    fill(x0, y, x, y + 2, back);                            /* six rows free above the picture, six between it and its name, five under that */
    fill(x0, y + 2, l, y + 28, back); fill(l + w, y + 2, x, y + 28, back);
    say_icon(g->large, number, l, y + 27, y + 2, y + 28, ink, back);
    char s[16];
    *add_text(s, m->label) = 0;
    say(g->labels, 1, (x0 + x) / 2, y + 37, x0, y + 28, x, e, ink, back, s);
}

static void bar_place(u32 top, u32 total)       /* how much of the list is seen, and where that is */
{
    const lists_t *g = lists();
    int y0 = g->y, n = (int)rows_seen(), high = n * g->high, size = high, at = 0;
    if ((int)total > n) {
        size = high * n / (int)total;
        if (size < 30) size = 30;
        at = (int)((u32)(high - size) * (top > total - (u32)n ? total - (u32)n : top) / (total - (u32)n));
    }
    fill(g->bar, y0, g->bar + g->bar_wide, y0 + at, g->panel);
    fill(g->bar, y0 + at, g->bar + g->bar_wide, y0 + at + size, (int)total <= n ? g->panel : g->thumb);
    fill(g->bar, y0 + at + size, g->bar + g->bar_wide, y0 + high, g->panel);
}

/* SORT, or another window of the menu: at the right, its lines as high as the others. An arrow where another window
 * opens, and where there are more lines above or below */
static void sort_paint(void)
{
    static const u16 more[] = {0x25B6, 0}, above[] = {0x25B2, 0}, below[] = {0x25BC, 0};
    const lists_t *g = lists();
    char s[100];
    int x = g->sort, e = g->end, text = x + 44;
    u32 top = TOPOF(1), total = TOTALOF(1);
    if (!seen.sorting) for (u32 r = 0; r <= LINES; r++) seen.sort[r] = 0;
    seen.sorting = 1;
    for (u32 r = 0; r <= LINES; r++) {
        u32 t = TEXT(1, r), no = picture_no(1, r), chosen = r && R32(t - CHOSENAT) & 8u, grey = R32(t - INK) == 1u;
        const u16 *arrow = no == PIC_MORE ? more : r == 1u && top && top < total ? above : r == LINES && total > top + LINES ? below : 0;
        u32 h = sum_text((no << 2 ^ chosen << 8 ^ grey) * 33u ^ (u32)arrow, t) | 1u;
        if (seen.sort[r] == h) continue;
        seen.sort[r] = h;
        int y = r ? g->y + (int)(r - 1u) * g->high : g->head, y1 = r ? y + g->high : g->y;
        u32 back = !r ? g->band : chosen ? g->lit : g->panel;
        *letters((const volatile u16 *)(t + 2u), 60, s) = 0;
        fill(x - 2, y, x, y1, g->body);
        if (!r) { say(g->heads, 0, x + 14, y + g->head_base + 1, x, y, e, y1, g->white, back, s); continue; }
        fill(x, y, x + 14, y1, back);
        int bare = !no || no == PIC_MORE || no == PIC_PLAIN || no == PIC_OK || no == PIC_CANCEL, from = bare ? x + 14 : text, to = arrow ? e - 36 : e;
        if (bare) {}
        else if (s[0] && no != PIC_CHOICE) { fill(x + 14, y, x + 34, y + g->mark - 21, back); fill(x + 14, y + g->mark + 1, x + 34, y1, back); say_icon(g->small, picture_no(1, r), x + 14, y + g->mark, y + g->mark - 21, y + g->mark + 1, chosen ? g->on : g->grey, back); }
        else fill(x + 14, y, x + 34, y1, back);
        if (!bare) fill(x + 34, y, text, y1 - 1, back);
        say(g->letters, 0, from, y + g->base, from, y, to, y1 - 1, chosen ? (grey ? g->on_grey : g->on) : grey ? g->grey : g->white, back, s);
        if (arrow) { *letters(arrow, 1, s) = 0; say(g->letters, 1, e - 20, y + g->base, to, y, e, y1 - 1, chosen ? g->on : g->grey, back, s); }
        fill(x, y1 - 1, e, y1, chosen ? back : g->hair);
    }
}

/* INFO: more about the chosen track, where SORT's window is, and its cover as large as the firmware has it */
#define ART_WIDE 109
#define ART_HIGH 117
#define ART_SEEN 115                /* its rows beside three lines: they are not as high. A little of its top and its bottom is not seen then */
static void no_cover(int x, int y, int w, int h)        /* a note on a square, as in the lines */
{
    const lists_t *g = lists();
    int side = glyph(font(g->big), 32)->w, at = y + (h - side) / 2;
    fill(x, y, x + w, y + h, g->nocover);
    say_icon(g->big, 4, (x + (w - side) / 2) & ~1, at + side, at, at + side, g->nonote, g->nocover);
}
static void info_paint(u32 line)
{
    const lists_t *g = lists();
    char s[100];
    int x = g->sort, text = x + 44, e = g->end, ax = e - ART_WIDE - 11, ay = g->y + g->high + 1;
    if (!seen.info) { for (u32 r = 0; r <= LINES; r++) seen.sort[r] = 0; seen.art = 0; }
    seen.info = 1;
    for (u32 r = 0; r <= LINES; r++) {
        u32 t = TEXT(1, r), no = picture_no(1, r), h = r ? sum_text(no << 4 | own(OWN_KEY), t) | 1u : 1u;
        if (seen.sort[r] == h) continue;
        seen.sort[r] = h;
        int y = r ? g->y + (int)(r - 1u) * g->high : g->head, y1 = r ? y + g->high : g->y, end = r > 1u && r < 5u ? ax - 9 : e;
        fill(x - 2, y, x, y1, g->body);
        if (!r) { *add_text(s, "INFO") = 0; say(g->heads, 0, x + 14, y + g->head_base, x, y, e, y1, g->white, g->band, s); continue; }
        fill(x, y, x + 14, y1, g->panel);
        fill(x + 14, y, x + 34, y + g->mark - 21, g->panel); fill(x + 14, y + g->mark + 1, x + 34, y1, g->panel);
        fill(x + 34, y, text, y1, g->panel);
        if (no == PIC_KEY || no == PIC_GOES) no = goes_with(no == PIC_GOES, (const volatile u16 *)(t + 2u)) ? PIC_GOES : PIC_KEY;
        if (no == PIC_GOES || no == PIC_KEY) *key_text((const volatile u16 *)(t + 2u), s, own(OWN_KEY), 0) = 0;
        else *letters((const volatile u16 *)(t + 2u), 90, s) = 0;
        say_icon(g->small, no, x + 14, y + g->mark, y + g->mark - 21, y + g->mark + 1, no == PIC_GOES ? g->green : g->grey, g->panel);
        say(g->letters, 0, text, y + g->base, text, y, end - 8, y1 - 1, no == PIC_GOES ? g->green : g->white, g->panel, s);
        fill(end - 8, y, end, y1, g->panel);
        if (end < e) fill(end, y, e, y1, g->panel);
        fill(text, y1 - 1, end - 8, y1, r < LINES ? g->hair : g->panel);
        if (r > 1u && r < 5u) seen.art = 0;
    }
    u32 sum = line && seen.sum[line] ? seen.sum[line] : 1u;     /* the chosen line has it too */
    if (seen.art == sum) return;
    seen.art = sum;
    if (sum == 1u) { no_cover(ax, ay, ART_WIDE, ART_SEEN); return; }
    u32 from = R32(TEXT(0, line) - COVERAT) + 2u * ((2u + (ART_HIGH - ART_SEEN) / 2u) * ACROSS + 2u);
    for (int j = 0; j < ART_SEEN; j++, from += 2u * ACROSS)
        for (int i = 0; i < ART_WIDE; i++) L[(ay + j) * 800 + ax + i] = R16(from + 2u * (u32)i);
}

/* INFO of the loaded track: lines as in a list, and its cover twice as large as the firmware has it. What is between
 * two of its points is made of both. Better is the one that has so many, see cover.c. Some rows in every picture: nobody
 * sees that, and no picture takes long */
static void card_head(void)
{
    const lists_t *g = lists();
    char s[64];
    int y = g->head, e = y + g->head_high, base = y + g->head_base;
    *add_text(s, "INFO") = 0;
    say(g->heads, 0, g->x + 12, base, g->x, y, CARD_END, e, g->names, g->band, s);
    *letters((const volatile u16 *)(TEXT(1, 0) + 2u), 40, s) = 0;       /* TRACK 002/014 */
    say(g->heads, 2, g->end - 8, base, CARD_END, y, g->end, e, g->names, g->band, s);
}

static u32 between(u32 a, u32 b) { return (a & b) + (((a ^ b) & 0xF7DEu) >> 1); }
static void card_large(int x, int y)
{
    u32 sx = (large.w << 8) / (2u * ART_WIDE), sy = (large.h << 8) / (2u * ART_HIGH);
    for (u32 end = seen.rows + 26u; seen.rows < end && seen.rows < 2u * ART_HIGH; seen.rows++) {
        u32 v = seen.rows * sy, down = (v >> 8) + 1u < large.h ? large.w : 0, b = v >> 3 & 31u;
        const u16 *p = large.at + (v >> 8) * large.w;
        volatile u32 *o = (volatile u32 *)(L + ((u32)y + seen.rows) * 800u + (u32)x);
        for (u32 i = 0, u = 0, two = 0; i < 2u * ART_WIDE; i++, u += sx) {
            const u16 *q = p + (u >> 8);
            u32 a = u >> 3 & 31u, side = (u >> 8) + 1u < large.w;
#define SPREAD(c) (((c) | (u32)(c) << 16) & 0x07E0F81Fu)
            u32 m = (SPREAD(q[0]) * (32u - a) + SPREAD(q[side]) * a) >> 5 & 0x07E0F81Fu;
            u32 n = (SPREAD(q[down]) * (32u - a) + SPREAD(q[down + side]) * a) >> 5 & 0x07E0F81Fu;
#undef SPREAD
            m = (m * (32u - b) + n * b) >> 5 & 0x07E0F81Fu;
            m = opaque((m | m >> 16) & 0xFFFFu);
            if (i & 1u) *o++ = two | m << 16; else two = m;
        }
    }
}

static void card_art(void)
{
    const lists_t *g = lists();
    int x = g->end - 2 * ART_WIDE - 8, y = g->y + ((int)LINES * g->high - 2 * ART_HIGH) / 2, x1 = x + 2 * ART_WIDE, y1 = y + 2 * ART_HIGH;
    u32 better = large_there(), sum = better == 2u ? 3u + (wanted.count << 2) : better ? 1u : (cover_sum(0) | 1u) & ~2u;       /* none looks like the other */
    if (seen.art != sum) { seen.art = sum; seen.rows = 0; }
    if (seen.rows >= (better == 2u ? 2u * ART_HIGH : ART_HIGH)) return;
    if (!seen.rows) {
        fill(CARD_END, g->y, g->end, y, g->panel); fill(CARD_END, y1, g->end, g->y + (int)LINES * g->high, g->panel);
        fill(CARD_END, y, x, y1, g->panel); fill(x1, y, g->end, y1, g->panel);
    }
    if (better == 2u) { card_large(x, y); return; }
    if (sum == 1u) {                /* it has none, or not yet */
        no_cover(x, y, 2 * ART_WIDE, 2 * ART_HIGH);
        seen.rows = ART_HIGH;
        return;
    }
    u32 pitch = 2u * ACROSS, from = R32(TEXT(0, 0) - COVERAT) + 2u * (pitch + 2u) + seen.rows * pitch;
    for (u32 end = seen.rows + 13u; seen.rows < end; seen.rows++, from += pitch) {
        u32 down = seen.rows + 1u < ART_HIGH ? pitch : 0, a = R16(from), b = R16(from + down);
        volatile u32 *o = (volatile u32 *)(L + ((u32)y + 2u * seen.rows) * 800u + (u32)x);
        for (u32 i = 0; i < ART_WIDE; i++, o++) {
            u32 at = from + 2u * (i + 1u < ART_WIDE ? i + 1u : i), c = R16(at), d = R16(at + down), ac = between(a, c);
            o[0] = a | ac << 16;
            o[400] = between(a, b) | between(ac, between(b, d)) << 16;
            a = c; b = d;
        }
    }
}


/* Which of the categories the column shows. The firmware's own seven lines are not always the first ones: when INFO leads to an
 * artist, ARTIST is the first line and what stands above it is gone. So all that were seen are kept, by their place, and the
 * column begins with the first one, or as far down as the chosen one needs */
static void cats_look(u32 top, u32 line, u32 total)
{
    static struct { u8 is[40]; u32 total, other; } cats;
    u32 n = sizeof cats.is, from = top, same = total == cats.total, now[LINES];
    for (u32 r = 0; r < LINES; r++) {                       /* 0: not there, or its line is still the one of the list before */
        now[r] = r < total ? picture_no(0, r + 1u) : 0;
        if (now[r] && category(now[r]) && top + r < n && cats.is[top + r] && cats.is[top + r] != now[r]) same = 0;
    }
    cats.other = same ? 0 : cats.other + 1u;
    if (!same) {                                            /* another stick, if it stays like that: while the lines move, some may be new and some not */
        if (cats.other < 3u && seen.cats[0]) return;
        for (u32 i = 0; i < n; i++) cats.is[i] = 0;
        cats.total = total;
    }
    for (u32 r = 0; r < LINES; r++) if (now[r] && category(now[r]) && top + r < n) cats.is[top + r] = (u8)now[r];
    if (line && total <= n && top + line <= total) {
        from = top + line > LINES ? top + line - LINES : 0;
        for (u32 i = from; i < from + LINES && i < total; i++) if (!cats.is[i]) { from = top; break; }         /* not seen yet */
    }
    for (u32 r = 0; r < LINES; r++) seen.cats[r] = from == top ? (u8)now[r] : from + r < total ? cats.is[from + r] : 0;
}

static void lists_paint(void)
{
    u32 past = (u32)earlier(), total = past ? line_count() : R32(TOTAL), top = past ? line_top() : R32(TOP), line = chosen_line(past), first = first_level(), side = first | past, how = own(OWN_KEY), keys = (u32)typing(), rows = rows_seen(), columns = first ? NO_COLUMN : right_column(), info = !first && info_open(), card = (u32)card_open();
    if (total > 0xFFFFFu) total = 0;
    if (sorting() && ordering()) return;                /* a finger's work: that window is not shown */
    if (sorting()) {
        if (seen.line[1]) { title_step(); sort_paint(); return; }
        columns = NO_COLUMN;                            /* everything has to be painted: first what is under the window */
    } else if (seen.sorting) { seen.sorting = 0; seen.head = seen.bar = 0; for (u32 r = 0; r <= LINES; r++) seen.line[r] = 0; }
    if (!first && driving()) return;
    if (!info && seen.info) { seen.info = 0; seen.head = 0; for (u32 r = 0; r <= LINES; r++) seen.line[r] = 0; }
    if (first) {
        cats_look(top, line, total);
        if (line) seen.chosen = (u8)picture_no(0, line);
    }
    if (card) { if (line) seen.leads = (u8)picture_no(0, line); }
    else if (first || R32(MODEW) != 2u) seen.leads = 0;
    else if (seen.leads && picture_no(0, 0) && !source_level()) {       /* 0: the lines are empty while it goes from one to the other */
        u32 is = picture_no(0, 0);                      /* the artist or the album of the loaded track was pushed: that is another category, and the first level was not seen on the way */
        if (is == seen.leads && (is == PIC_ARTIST || is == PIC_ALBUM)) seen.chosen = is == PIC_ARTIST ? PIC_ARTISTS : PIC_ALBUMS;
        seen.leads = 0;
    }
    if (keys) seen.chosen = PIC_SEARCH;
    seen.shift = 0;
    for (u32 i = rows; keys && i < LINES; i++) if (seen.cats[i] == PIC_SEARCH) seen.shift = (u8)(i + 1u - rows);
    for (u32 i = 0; i < rows; i++) {
        u32 is = nowhere() ? 0 : seen.cats[i + seen.shift], state = is != seen.chosen || !is || R32(MODEW) != 2 ? 0 : first ? 2u : 1u, h = is << 2 | state | 0x10000u;
        if (seen.cat[i] == h) continue;
        seen.cat[i] = h;
        cat_paint(i, is, state);
    }
    if (keys && line) {                                 /* the chosen line is one of those that are seen */
        u32 from = line - 1u < seen.from ? line - 1u : line > seen.from + rows ? line - rows : seen.from;
        if (from != seen.from) { seen.from = (u8)from; roll.line = 0; for (u32 r = 0; r <= LINES; r++) seen.line[r] = 0; }
    }
    if (driving()) return;
    u32 tracks = !first && (R32(KIND) == 3u || R32(KIND) == 4u || info || keys), all = first | tracks << 1 | info << 2 | how << 3 | columns << 5 | card << 9 | past << 10 | loaded.count << 11;       /* another track: other keys go with it */
    if (all != seen.all) { seen.all = all; seen.head = seen.art = 0; for (u32 r = 0; r <= LINES; r++) seen.line[r] = 0; }
    seen.columns = columns; seen.first = (u8)first; seen.tracks = (u8)tracks; seen.card = (u8)card; seen.past = (u8)past;
    if (info && !seen.info) info_paint(line);           /* first: the lines are shorter then */
    title_step();
    u32 h;
    h = ((((top + line) * 33u ^ total) * 33u ^ (keys ? 0 : picture_no(first, 1))) * 33u ^ ordered_by()) << 2 | (u32)can_order(columns) << 1 | 1u;
    if (card) h = sum_text(0, TEXT(1, 0)) << 1 | 1u;
    if (seen.head != h) { seen.head = h; if (card) card_head(); else head_paint(columns, top + line, total); }
    h = first ? 1u : (((top + seen.from) * 4099u ^ total) * 33u) << 1 | 1u;
    if (seen.bar != h) { seen.bar = h; bar_place(first ? 0 : top + seen.from, first ? 0 : total); }
    for (u32 r = 1u + seen.from; r <= rows + seen.from; r++) {
        u32 t = TEXT(side, r);
        h = sum_text(R32(t - PICTURENO) << 8 ^ (first ? 0 : (R32(t - CHOSENAT) & (card ? 0x88u : 8u)) << 4 | R32(t - INK)), t);
        if (R32(KIND) == 4u) h = sum_text(h * 33u ^ picture_no(1, r), TEXT(1, r));
        h = r > total && !first ? 2u : (h ^ h >> 16) << 1 | 1u;
        if (tracks && (seen.line[r] != h || !seen.sum[r] != (R32(t - HASCOVER) != 1u) || ui_count[0] % LINES + 1u == r)) seen.sum[r] = cover_sum(r);
        if (seen.line[r] != h) { seen.line[r] = h; line_paint(r, side, columns); continue; }
        if (!tracks || r > total) continue;
        if (from_facts(columns) && (seen.facts != facts.count || ui_count[0] % LINES + 1u == r) && cell_state(r) != seen.cells[r]) {
            u32 t0 = TEXT(0, r), on = R32(t0 - CHOSENAT) & 8u;
            cells_paint(r, columns, ink_of(t0, on != 0), on ? lists()->lit : plain(r));
        }
        u32 c = small_cover(r);
        if (c != seen.cover[r] && (c || !seen.sum[r])) cover_put(r, c, R32(t - CHOSENAT) & 8u ? lists()->lit : plain(r));
    }
    seen.facts = facts.count;
    if (!first && !past) facts_step(line, from_facts(columns));
    if (info) info_paint(line);
    if (card) card_art();
    roll_step(side);
}
