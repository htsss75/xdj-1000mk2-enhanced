/* wave.c -- the waveforms, in 3 bands, RGB or BLUE (part of ui.c).
 *
 * The big one is a ring: a picture RING columns wide in which only the columns
 * that scroll into view are drawn (a few per picture); the 2D engine copies it
 * to the screen in two parts, and the playhead over it from two spare columns.
 * While it is up the firmware's own painter, which draws its whole picture
 * again every time, is left out: that saves far more than ours costs.
 * The overview is in over.c.
 *
 * Data for 3 bands, best first: PWV7 / PWV6 (.2EX), PWV5 / PWV4 (colour, .EXT)
 * split into bands. For RGB PWV5, for BLUE the firmware's copy of PWV3; the
 * overviews of these two are in a table of the firmware's, colours and all. A
 * track that has not what is asked for is shown in BLUE. All of it stays where
 * the firmware's loader put it; that of a track on another player is fetched,
 * see link.c. An entry of PWV7, PWV6 and PWVC is low, mid, high: found with the
 * sound of real tracks. The published notes say mid, high, low, and are wrong. */
#define ANLZ     0x0B2268A4u        /* -> analysis cache: +0x420 count, +0x424 tracks, latest used last */
#define TRACK    0x0DA7B920u        /* the track on screen: length (1/150 s), .., +12 beats, +16 {ms, 1..4} */
#define MARKS    (TRACK + 0x2EE10u) /* -> {flags, kind, colour} per 1/150 s, see markers() */
#define COLOURS  0x0E328C7Cu        /* -> {entries, 1, entries, 150, address}: its copy of the track's PWV3 */
#define WAVEPOS  0x0E3413D4u        /* play position, 1/150 s */
#define WAVEZOOM 0x0E341444u        /* 0 wide .. 4 close, 2 at power-on */
#define LAYER    0x13BCAD8Cu        /* the picture its painter draws into */
#define LOCK     0x0935A24Cu        /* (layer, &pixels, &pitch) */
#define UNLOCK   0x0935A2ECu        /* (layer): and its copy to the screen is sent */
#define PAINTER  0x095345DAu
#define BLUES    0x13BCAD7Cu        /* its shades of blue, by how high the sound is: u16[8] */
#define SMALL    0x0DA7AB10u        /* its overview: {colour of the back, of the front, back << 10 | front << 4 | shade << 1 | 1} */
#define NSMALL   600u
#define SHADES   0x13BC984Cu        /* the overview's blues: u16 back[8], front[8] */
#define MALLOC   0x093829F4u
/* memory that is taken once and kept. If there is none, not asked for again in every picture */
static u32 keep(u32 bytes)
{
    static u32 refused;
    if (refused && ui_count[0] - refused < 120u) return 0;
    u32 m = ((u32 (*)(u32))MALLOC)(bytes);
    refused = m ? 0 : ui_count[0] | 1u;
    return m;
}

#define RING 816                    /* columns; 16 more than the screen shows, so none in view is overwritten */
#define PITCH 832                   /* the playhead waits in the columns behind */
#define WH 190                      /* rows, = the box in design.py */
static int tall = WH;               /* so many of them are in use: fewer over the pads, and everything is drawn that much lower */
#define LOWER 114u                  /* Q8: the highest column ends where the beats' lines begin */

enum { AS_BANDS, AS_RGB, AS_BLUE };     /* the setting, see page.c */
enum { BLUE = 1, RGB = 2, SPLIT = 5, BANDS = 7 };

#define DATA \
    u32 kind;                       /* what is drawn; 0: nothing of ours */ \
    const u8 *big; u32 nbig;        /* entries */ \
    u32 gain[3];                    /* BANDS: rows per value of low, mid, high, Q8 */ \
    const u8 *hue; u32 nhue;        /* its PWV5 too, whatever is drawn, see faint() */
typedef struct { DATA } data_t;     /* a big waveform */
static struct {
    union { data_t d; struct { DATA }; };
    u32 want;                       /* the setting it was chosen for */
    const u8 *small;                /* the overview's entries */
    u32 nsmall, smallkind;          /* smallkind: BLUE, RGB, 4 (PWV4) or 6 (PWV6) */
    u32 section, hues, id, len, from;       /* what was looked at last; hues: PWV5, 0 = not seen */
    u32 serial;                     /* goes up with every track */
    u32 sum;                        /* of its blue waveform, to tell two of one length apart; stays while there is none */
    u32 since;                      /* the picture it came up in */
    u32 looks;                      /* goes up when it is to look different */
    u16 *ring;
    int valid, lo, hi;              /* columns in the ring: [lo, hi), 0 = the start of the track */
    u32 step;
    u32 beat; int beat_col;         /* the next beat to draw */
    u32 marks;                      /* the firmware's table of cues and loops, 0 = none */
    int sweep;                      /* where it is compared next */
    u32 marked;                     /* remark.done, when it was compared last */
    u16 seen[RING];                 /* what it said when the column was drawn */
} wave;

static u32 be32(u32 a) { const u8 *p = (const u8 *)a; return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }
static int in_ram(u32 a) { return a - 0x08000000u < 0x10000000u && !(a & 3u); }

static void over_look(void);
static u16 playhead = 0xFFFF;       /* its colour: the firmware makes it red while the track is stopped, when needle search works */

/* ------------------------------------------------------- the track's data -- */
#define TAG(a, b, c, d) ((u32)(a) | (u32)(b) << 8 | (u32)(c) << 16 | (u32)(d) << 24)

/* a section kept by the loader: index = {count, {file offset, tag, size, address}[]} */
static u32 section(u32 index, u32 tag)
{
    u32 n = R32(index);
    for (u32 i = 0, e = index + 4u; i < n && i < 32u; i++, e += 16u)
        if (R32(e + 4u) == tag) {
            u32 a = R32(e + 12u);
            return in_ram(a) && R32(a) == tag ? a : 0;
        }
    return 0;
}
static u32 other(u32 track, u32 tag)            /* in the slots of the extra extensions */
{
    for (u32 k = 0, a = 0; k < 3u; k++)
        if ((a = section(track + 0x11E8u + k * 0x2A8u, tag))) return a;
    return 0;
}
static const u8 *entries(u32 a, u32 size, u32 *n)
{
    u32 head = be32(a + 4u), len = be32(a + 8u);
    *n = 0;
    if (head < 12u || head > 64u || len <= head || len > 0x1000000u) return 0;
    *n = (len - head) / size;
    return (const u8 *)a + head;
}

#include "link.c"

/* 3 bands, from these sections (pwvc 0 = there is none) */
static int data_bands(data_t *d, u32 pwv7, u32 pwvc)
{
    u32 m;
    const u8 *q = entries(pwv7, 3, &m);
    if (!q) return 0;
    d->kind = BANDS; d->big = q; d->nbig = m;
    /* rekordbox's gain for each band of this track, percent, 80 to 500 */
    q = pwvc ? entries(pwvc, 2, &m) : 0;
    for (u32 k = 0; k < 3u; k++) {
        const u8 *g = q && m >= 3u ? q + 2u * k : 0;
        u32 v = g ? (u32)g[0] << 8 | g[1] : 100u;
        d->gain[k] = look()->rows * (v < 1000u ? v : 1000u) / 100u;
    }
    return 1;
}

static void data_hue(data_t *d, u32 pwv5) { d->nhue = 0; d->hue = pwv5 ? entries(pwv5, 2, &d->nhue) : 0; }

/* the waveforms of the track on screen: n entries, from these sections (0 = there is none) */
static void wave_use(u32 n, u32 pwv7, u32 pwv6, u32 pwvc, u32 pwv5, u32 pwv4)
{
    u32 m;
    const u8 *q = pwv7 && wave.want == AS_BANDS ? entries(pwv7, 3, &m) : 0;
    if (q && m + 150u > n) {
        data_bands(&wave.d, pwv7, pwvc);
        wave.section = pwv7;
    } else if (wave.want != AS_BLUE && pwv5 && (q = entries(pwv5, 2, &m))) {
        wave.kind = wave.want == AS_BANDS ? SPLIT : RGB; wave.section = pwv5; wave.big = q; wave.nbig = m;
    }
    data_hue(&wave.d, pwv5);
    wave.hues = pwv5;
    if (wave.want == AS_BLUE) return;
    wave.smallkind = pwv6 ? 6 : 4;
    wave.small = pwv6 ? entries(pwv6, 3, &wave.nsmall) : pwv4 ? entries(pwv4, 6, &wave.nsmall) : 0;
}

/* The loader keeps up to four tracks. The one on screen is the one with as many
 * entries as the copy the firmware draws from (1/150 s: two tracks hardly ever
 * agree); the latest used, should two be the same. A track of another player is
 * never looked for there: it may be as long as one of ours. */
static void wave_find(u32 n)
{
    u32 base = R32(ANLZ), t = 0, off = 150u, a, m;
    if (wave.from) {
        const far_t *f = link.now;
        if (!f || f->id != link.id || f->source != link.source) return;
        if (!(a = f->at[0] ? f->at[0] : f->at[3]) || !entries(a, f->at[0] ? 3 : 2, &m)) return;
        if ((m > n ? m - n : n - m) <= off) wave_use(n, f->at[0], f->at[1], f->at[2], f->at[3], f->at[4]);
        return;
    }
    if (!in_ram(base)) return;
    for (u32 i = 0, tracks = R32(base + 0x420u); i < tracks && i < 4u; i++) {
        u32 c = R32(base + 0x424u + 4u * i);
        if (!in_ram(c) || !(a = section(c + 0xF40u, TAG('P', 'W', 'V', '5'))) || !entries(a, 2, &m)) continue;
        m = m > n ? m - n : n - m;
        if (m <= off) { off = m; t = c; }
    }
    if (t) wave_use(n, other(t, TAG('P', 'W', 'V', '7')), other(t, TAG('P', 'W', 'V', '6')), other(t, TAG('P', 'W', 'V', 'C')),
                    section(t + 0xF40u, TAG('P', 'W', 'V', '5')), section(t + 0xF40u, TAG('P', 'W', 'V', '4')));
}

/* The firmware's own overview, or our blue waveforms, are not to flash up: the old one when
 * a track goes, the new ones before the bands are there. Over LINK those take some
 * pictures more, and the firmware has its overview long before the rest. No longer
 * than 2 s: after that they show, for some tracks have nothing else. The first track after
 * none has no old one that goes: its time starts when its length is known */
static int wave_soon(int overview)
{
    static u32 was;
    u32 now = R32(LENMS) != 0, t;
    if (now != was) wave.since = ui_count[0];
    was = now;
    if (overview && !now) return 1;
    t = ui_count[0] - wave.since;
    return !wave.kind && (t < 4u || (t < 120u && (wave.id ? link.busy : (u32)overview)));
}

/* once per picture: is it still the same track, is its data still there, and is this how it is to look? */
static void wave_track(void)
{
    u32 len = R32(TRACK), copy = R32(COLOURS), n = 0, p = 0, id = 0, want = own(OWN_WAVE);
    int news = link_take();
    u32 from = link_player() ? link.source ^ link.id << 8 : 0;      /* known a moment after the track has come up */
    if (!from && link.now) { link_free(link.now); link.now = 0; }
    if (len && in_ram(copy)) { n = R32(copy); p = R32(copy + 16u); }
    if (in_ram(p) && n > 64u && n < 0x400000u) id = copy ^ n << 8 ^ R32((p + n) & ~3u);
    int same = id == wave.id && len == wave.len && from == wave.from;
    if (same && !news && want == wave.want) {
        if (!id) return;
        int hues = wave.hues && R32(wave.hues) == TAG('P', 'W', 'V', '5'), wait = ui_count[0] & 15u || ui_count[0] - wave.since > 240u;
        if (wave.hues && !hues) wave.nhue = wave.hues = 0;
        if (wave.kind == BLUE) {            /* for want of something better? For a while that may still come */
            if ((want == AS_BLUE && hues) || wait) return;
        } else if (wave.kind && R32(wave.section) == (wave.kind == BANDS ? TAG('P', 'W', 'V', '7') : TAG('P', 'W', 'V', '5')) && (hues || wait)) return;
    }
    if (!same) {
        wave.serial++; wave.since = ui_count[0];
        if (id) { u32 sum = n; for (u32 i = 0; i < 64u; i++) sum = sum * 33u ^ R32((p + (n >> 6) * i) & ~3u); wave.sum = sum | 1u; }
    }
    u32 kind = wave.kind, had = wave.section, hues = wave.hues;
    wave.id = id; wave.len = len; wave.from = from; wave.want = want;
    wave.kind = wave.nbig = wave.nhue = wave.hues = 0;
    if (id && wave.ring) {
        wave_find(n);
        if (!wave.kind && (want == AS_BLUE || !wave_soon(0))) {
            wave.kind = BLUE; wave.section = p; wave.big = (const u8 *)p; wave.nbig = n;
        }
        if (wave.kind == BLUE || wave.kind == RGB) { wave.small = (const u8 *)SMALL; wave.nsmall = NSMALL; wave.smallkind = wave.kind; }
    }
    if (same && wave.kind == kind && wave.section == had && wave.hues == hues) return;
    wave.valid = 0;
    wave.looks++;
}

/* ------------------------------------------------------ the big waveform -- */
/* how far each band reaches from the middle line, over entries [i, e) */
static void heights(const data_t *w, u32 i, u32 e, u32 *h)
{
    u32 lo = 0, mi = 0, hi = 0, most = look()->most;
    if (e > w->nbig) e = w->nbig;
    if (w->kind == BANDS) {
        const u8 *p = w->big + 3u * i;
        for (; i < e; i++, p += 3) {
            if (p[0] > lo) lo = p[0];
            if (p[1] > mi) mi = p[1];
            if (p[2] > hi) hi = p[2];
        }
        h[0] = lo * w->gain[0] >> 8; h[1] = mi * w->gain[1] >> 8; h[2] = hi * w->gain[2] >> 8;
        for (i = 0; i < 3u; i++) if (h[i] > most) h[i] = most;
        return;
    }
    u32 best = 0;                               /* RRRGGGBB BHHHHH00: the highest one, its colours as bands */
    const u8 *p = w->big + 2u * i;
    for (; i < e; i++, p += 2) {
        u32 v = (u32)p[0] << 8 | p[1];
        if ((v & 0x7Cu) > (best & 0x7Cu)) best = v;
    }
    static const u16 part[8] = {0, 256, 128, 85, 64, 51, 43, 37};           /* 256 / strongest */
    u32 r = best >> 13 & 7u, g = best >> 10 & 7u, b = best >> 7 & 7u, m = r > g ? r : g;
    if (b > m) m = b;
    m = (best >> 2 & 31u) * part[m];
    const u16 *k = look()->colour;
    h[0] = (m * r >> 4) * k[0] >> 12; h[1] = (m * g >> 4) * k[1] >> 12; h[2] = (m * b >> 4) * k[2] >> 12;
    for (i = 0; i < 3u; i++) if (h[i] > most) h[i] = most;
}

/* RGB and BLUE: the highest of these entries, in one colour */
static u32 solid(const data_t *w, u32 i, u32 e, u32 *h)
{
    const u8 *p = w->big;
    u32 best = 0, v, high;
    if (e > w->nbig) e = w->nbig;
    if (w->kind == BLUE) {
        for (; i < e; i++) if (((v = p[i]) & 31u) > (best & 31u)) best = v;
        high = best & 31u;
        v = R16(BLUES + 2u * (best >> 5));
    } else {
        for (p += 2u * i; i < e; i++, p += 2) if (((v = (u32)p[0] << 8 | p[1]) & 0x7Cu) > (best & 0x7Cu)) best = v;
        high = best >> 2 & 31u;
        u32 r = best >> 13, g = best >> 10 & 7u, b = best >> 7 & 7u;        /* low, mid, high */
        v = opaque((r << 2 | r >> 1) << 11 | (g << 3 | g) << 5 | b << 2 | b >> 1);
    }
    *h = high * look()->most / 31u;
    return v;
}

/* Is there any sound in these entries, that are too low for a row? rekordbox draws a thin line there, and nothing in silence.
 * PWV7 may say 0 for both, but the colour in PWV5 tells them apart: it is worked out from the bands' shares, and white, all
 * of them alike, where there is nothing to share. In real tracks a stretch of that never touches a loud part, always the
 * faintest or the track's ends. A few white ones between others are no silence */
#define SILENT 0xFF80u
static int faint(const data_t *w, u32 i, u32 e)
{
    if (w->kind == BANDS) for (u32 k = 3u * i; k < 3u * e && k < 3u * w->nbig; k++) if (w->big[k]) return 1;
    for (i = i > 4u ? i - 4u : 0, e += 4u; i < e && i < w->nhue; i++) if (((u32)w->hue[2u * i] << 8 | w->hue[2u * i + 1u]) != SILENT) return 1;
    return 0;
}
#define LINE 1u                     /* rows, up and down */
static u32 line_of(const data_t *w, u32 i, u32 e, u32 *h)       /* for heights of 0: that line, if there has to be one. Its colour, for one of one colour */
{
    if (!faint(w, i, e)) return 0;
    h[0] = h[1] = h[2] = LINE;
    return 0xFFFFu;
}

#define NEVER 0x3FFFFFFF         /* the column of a beat after the last one. Room to add to it: a sum that turned negative once kept tick() busy for ever */
static u32 our_beats(void) { u32 n = R32(TRACK + 12u); return n <= 24000u ? n : 0; }       /* there is room for so many */
static int beat_at(u32 i) { return (int)((R32(TRACK + 16u + 8u * i) * 3u / 20u << 8) / wave.step); }

/* the first beat that shows in column c or after it */
static void beat_seek(int c)
{
    u32 lo = 0, hi = our_beats();
    while (lo < hi) {
        u32 m = (lo + hi) >> 1;
        if (beat_at(m) + 1 < c) lo = m + 1u; else hi = m;
    }
    wave.beat = lo;
    wave.beat_col = lo < our_beats() ? beat_at(lo) : NEVER;
}

static u32 tick(int c)                          /* columns in rising order: 0, or the colour of the beat here */
{
    while (c > wave.beat_col + 1) {
        wave.beat++;
        wave.beat_col = wave.beat < our_beats() ? beat_at(wave.beat) : NEVER;
    }
    if (c < wave.beat_col) return 0;
    return R32(TRACK + 20u + 8u * wave.beat) == 1u ? look()->bar : look()->beat;
}

/* a digest of the cues and loops on the entries of column c */
static u16 marked(int c)
{
    u32 i = (u32)c * wave.step >> 8, e = (u32)(c + 1) * wave.step >> 8, d = 0;
    if (c < 0 || !wave.marks) return 0;
    if (e == i) e++;
    if (e > wave.len) e = wave.len;
    for (const u32 *p = (const u32 *)(wave.marks + 12u * i); i < e; i++, p += 3)
        if (p[0]) d = d * 33u + (p[0] ^ p[0] >> 13 ^ p[1] << 5 ^ p[2] >> 9 ^ p[2] << 3);
    return (u16)(d ^ d >> 16);
}

/* columns c and c + 1 (c even), both in one 32-bit write per row */
static void pair(int c)
{
    const look_t *k = look();
    u32 h[2][3], one[2] = {0, 0}, bg[2], t[2], in[2][2] = {{0, 0}, {0, 0}}, top = 0;
    for (int j = 0; j < 2; j++) {
        u32 i = 0, e = 0;
        h[j][0] = h[j][1] = h[j][2] = 0;
        bg[j] = k->band[0];
        t[j] = 0;
        if (c + j < 0) continue;
        i = (u32)(c + j) * wave.step >> 8; e = (u32)(c + j + 1) * wave.step >> 8;
        if (e == i) e++;
        if (i >= wave.len) continue;
        in[j][0] = i; in[j][1] = e;
        if (wave.kind < SPLIT) one[j] = solid(&wave.d, i, e, h[j]); else heights(&wave.d, i, e, h[j]);
        for (int b = 0; b < 3; b++) if (h[j][b] > top) top = h[j][b];
        u32 m = wave.marks ? R32(wave.marks + 12u * i) : 0;
        if (m & 0x18u) bg[j] = m & 8u ? k->looped : k->stored;
        t[j] = tick(c + j);
    }
    if (tall < WH) {
        top = top * LOWER >> 8;
        for (int b = 0; b < 3; b++) { h[0][b] = h[0][b] * LOWER >> 8; h[1][b] = h[1][b] * LOWER >> 8; }
    }
    for (int j = 0; j < 2; j++) if (in[j][1] && !(h[j][0] | h[j][1] | h[j][2]) && (one[j] = line_of(&wave.d, in[j][0], in[j][1], h[j])) && top < LINE) top = LINE;
    u32 mid = (u32)tall / 2u, from = tall < WH ? mid - 5u : mid - 18u, to = tall < WH ? mid : mid - 8u;      /* the beats' lines */
    u32 at = (u32)(c + RING * 4096) % RING;
    wave.seen[at] = marked(c); wave.seen[at + 1u] = marked(c + 1);
    volatile u32 *up = (volatile u32 *)(wave.ring + at + (mid - 1u) * PITCH), *down = up + PITCH / 2;
    u32 d = 0, none = bg[0] | bg[1] << 16;
    if (wave.kind < SPLIT) for (; d < top; d++) {
        u32 v = (h[0][0] > d ? one[0] : bg[0]) | (h[1][0] > d ? one[1] : bg[1]) << 16;
        *up = v; *down = v;
        up -= PITCH / 2; down += PITCH / 2;
    }
    for (; d < top; d++) {
        u32 a = (h[0][0] > d) | (u32)(h[0][1] > d) << 1 | (u32)(h[0][2] > d) << 2;
        u32 b = (h[1][0] > d) | (u32)(h[1][1] > d) << 1 | (u32)(h[1][2] > d) << 2;
        u32 v = (a ? k->band[a] : bg[0]) | (b ? k->band[b] : bg[1]) << 16;
        *up = v; *down = v;
        up -= PITCH / 2; down += PITCH / 2;
    }
    for (; d < mid; d++) {
        u32 v = none;
        if ((t[0] | t[1]) && d >= from && d < to) v = (t[0] ? t[0] : bg[0]) | (t[1] ? t[1] : bg[1]) << 16;
        *up = v; *down = v;
        up -= PITCH / 2; down += PITCH / 2;
    }
    ui_count[7] += 2;
}

/* Cues and loops, from the firmware's table. flags: 1 memory point, 2 the one
 * the cue point is on, 4 cue point, 8 in the loop, 0x10 in a stored loop,
 * LETTER[k] hot cue k. kind: 1 a hot cue, 2 a hot loop (4, 8: the same, for the lower edge).
 * colour: of a memory point 0..8; of a hot cue 9 | rekordbox's RGB << 8, or none */
static u32 letter(const u32 *p, u32 *col)       /* the hot cue of an entry, 8 = none */
{
    static const u32 LETTER[8] = {0x20, 0x40, 0x80, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000};
    u32 c = p[2];
    int n = 7;
    if (!(p[1] & 3u)) return 8;
    while (n >= 0 && !(p[0] & LETTER[n])) n--;
    *col = (c & 255u) == 9u ? opaque((c >> 16 & 0xF800u) | (c >> 13 & 0x7E0u) | (c >> 11 & 31u)) : p[1] & 1u ? 0x07E0u : 0xFB80u;
    return n < 0 ? 8u : (u32)n;
}
/* For the one the player stands on, and for one under a hot cue, the table does not say. The firmware's list does */
#define POINTS   0x0DAACA48u        /* ten: {colour 0..35, flags: 0x40 there is one, where, end of a loop} */
#define HUE      0x13BC9068u        /* its colours -> 0..8 */
static u32 memory(const u32 *p, u32 *col)       /* has the entry a memory point? */
{
    u32 c = p[2], at = ((u32)p - wave.marks) / 12u;
    if (!(p[0] & 3u)) return 0;
    if (p[0] & 2u || p[1] & 3u) {
        c = 0;
        for (u32 q = POINTS; q < POINTS + 160u; q += 16u)
            if (R32(q + 8u) == at && R8(q + 4u) & 0x40u && R32(q) < 36u) c = R32(HUE + 4u * R32(q));
    }
    *col = look()->memory[c < 9u ? c : 0];
    return 1;
}

static void stamp(u32 shape, int from, int x, int y, u32 col, int a, int b) /* rows from.., the part inside columns [a, b) */
{
    const u8 *m = look()->shape[shape] + 13 * from;
    for (int j = from; j < 13 && y + j < tall; j++, m += 13)
        for (int i = 0; i < 13; i++) {
            if (!m[i] || x + i < a || x + i >= b) continue;
            u16 *q = wave.ring + (u32)(x + i + RING * 4096) % RING + (y + j) * PITCH;
            *q = mix(mix(*q, (u16)col, m[i] >> 4), 0, m[i] & 15u);
        }
}

/* A memory point under a hot cue (rekordbox users often have both at one place)
 * would not be seen: it hangs 8 rows lower, so that its tip shows, with an edge */
#define HANG 8
#define TIP 5                                   /* the first of its rows that the letter leaves free */

static void markers(int a, int b)
{
    int y = tall < WH ? 1 : 6;                      /* the letters */
    u32 i = a > 7 ? (u32)(a - 7) * wave.step >> 8 : 0, e = b > -7 ? ((u32)(b + 7) * wave.step >> 8) + 1u : 0, c, n;
    if (!wave.marks) return;
    if (e > wave.len) e = wave.len;
    for (const u32 *p = (const u32 *)(wave.marks + 12u * i); i < e; i++, p += 3) {
        if (!(p[0] & ~0x18u)) continue;
        int x = (int)((i << 8) / wave.step) - 6;
        n = letter(p, &c);
        if (memory(p, &c)) {
            if (n == 8u) stamp(8, 0, x, y, c, a, b);
            else {
                stamp(8, TIP, x - 1, y + HANG, 0, a, b);
                stamp(8, TIP, x + 1, y + HANG, 0, a, b);
                stamp(8, TIP, x, y + 1 + HANG, 0, a, b);
                stamp(8, TIP, x, y + HANG, c, a, b);
            }
        }
        if (n < 8u) { letter(p, &c); stamp(n, 0, x, y, c, a, b); }
        if (p[0] & 4u) stamp(9, 0, x, tall - 8, look()->cue, a, b);
    }
}

/* columns [a, b), both even */
static void draw(int a, int b)
{
    if (a >= b) return;
    beat_seek(a);
    for (int c = a; c < b; c += 2) pair(c);
    markers(a, b);
}

/* Is the table still what columns [a, b) were drawn from? If not, widens [*lo, *hi) */
static u32 changed(int a, int b, int *lo, int *hi)
{
    u32 any = 0;
    if (a < wave.lo) a = wave.lo;
    if (b > wave.hi) b = wave.hi;
    for (u32 at = (u32)(a + RING * 4096) % RING; a < b; a++, at = at + 1u < RING ? at + 1u : 0) {
        if (marked(a) == wave.seen[at]) continue;
        if (a < *lo) *lo = a;
        if (a + 1 > *hi) *hi = a + 1;
        any = 1;
    }
    return any;
}

/* Whenever a cue or a loop is set, moved, left or deleted, the firmware wipes that whole table, 6 MB, and fills it again. That
 * takes longer than a picture, and who looks meanwhile sees a loop vanish and come back. So we know when it does */
#define REMARK 0x09520C72u
static struct { volatile u32 busy, since, done; } remark;
int ui_marks(u32 a, u32 b, u32 c, u32 d)
{
    remark.since = ui_count[0];
    remark.busy = 1;
    int r = ((int (*)(u32, u32, u32, u32))REMARK)(a, b, c, d);
    remark.done++;
    remark.busy = 0;
    return r;
}
static int remarking(void) { return remark.busy && ui_count[0] - remark.since < 60u; }      /* it never takes that long */

/* Once that is done, everything is compared. Without it, it may be another change, so look all the same: where the playhead
 * is in every picture, the rest a part per picture. When something changed, everything, and only that is drawn again */
static void sweep(int left)
{
    int lo = 0x7FFFFFFF, hi = -0x7FFFFFFF;
    if (remarking()) return;
    u32 done = remark.done, any;
    if (wave.sweep < wave.lo || wave.sweep >= wave.hi) wave.sweep = wave.lo;
    if (done != wave.marked) any = changed(wave.lo, wave.hi, &lo, &hi);
    else any = changed(left + look()->head - 4, left + look()->head + 8, &lo, &hi) | changed(wave.sweep, wave.sweep + 64, &lo, &hi);
    wave.marked = done;
    wave.sweep += 64;
    if (!any) return;
    over_look();                                    /* the overview shows it too */
    changed(wave.lo, wave.hi, &lo, &hi);
    lo = (lo - 7) & ~1; hi = (hi + 7) & ~1;         /* a marker is 13 wide, its middle here or one to the left */
    draw(lo > wave.lo ? lo : wave.lo, hi < wave.hi ? hi : wave.hi);
}

/* bring the ring up to date; the column at the left edge of the box */
static int wave_scroll(void)
{
    u32 z = R32(WAVEZOOM), pos = R32(WAVEPOS), step = look()->step[z < 5u ? z : 2u];
    if (step != wave.step) { wave.step = step; wave.valid = 0; }
    wave.marks = R32(MARKS);
    if (!in_ram(wave.marks)) wave.marks = 0;
    int left = (int)((pos << 8) / step) - look()->head, a = left & ~1, b = (left + 801) & ~1;
    if (!wave.valid || a >= wave.hi || b <= wave.lo) {
        draw(a, b);
        wave.lo = a; wave.hi = b; wave.valid = 1;
        ui_count[8]++;
        return left;
    }
    if (b > wave.hi) { draw(wave.hi, b); wave.hi = b; if (wave.lo < b - RING) wave.lo = b - RING; }
    if (a < wave.lo) { draw(a, wave.lo); wave.lo = a; if (wave.hi > a + RING) wave.hi = a + RING; }
    sweep(left);
    return left;
}

/* one copy: w columns and h rows, from column x, row y of the ring to column `to`, row t of the screen */
static volatile u32 *copy(volatile u32 *q, u32 cmd, u32 x, int y, u32 to, int top, u32 w, int h)
{
    u32 t = (u32)top, e = t + (u32)h - 1u, r = to + w - 1u;
    q[0] = cmd; q[1] = x << 16 | (u32)y; q[2] = w << 16 | (u32)h; q[3] = 0;
    q[4] = to << 16 | t; q[5] = r << 16 | t; q[6] = r << 16 | e; q[7] = to << 16 | e;
    return q + 8;
}

/* the same, but for what the menu is over: the rows under it, and beside it what is left of it */
static volatile u32 *copy_around(volatile u32 *q, u32 cmd, u32 x, int y, u32 to, int top, u32 w, int h)
{
    const s16 *m = B->drop;
    if (!hangs((int)to, top, (int)(to + w), top + h)) return copy(q, cmd, x, y, to, top, w, h);
    int cut = m[3] - top < h ? m[3] - top : h;
    if ((int)to < m[0]) q = copy(q, cmd, x, y, to, top, (u32)m[0] - to, cut);
    return cut < h ? copy(q, cmd, x, y + cut, to, top + cut, w, h - cut) : q;
}

#include "mate.c"

/* the list that copies the firmware's waveform to the screen, its copy command
 * at i: from our ring instead, and the other player's. If its memory has no room for so many more, ours alone */
static void wave_show(u32 req, volatile u32 *w, u32 i, u32 n)
{
    volatile u32 *q = w + i;
    u32 cmd = q[0], got = 0, room = (R32(req + 8u) - ((u32)w & 0x1FFFFFFFu)) / 4u, more = menu_up ? 16u : 0;
    if (n != i + 10u || q[8] >> 24 != 0x12u || q[9] || n + 16u + more > room) return;
    for (u32 k = 0; k + 2u < i; k += w[k] >> 24 == 0x18u ? 3u : w[k] >> 24 == 0x40u || w[k] >> 24 == 0x48u ? 2u : 1u) {
        if (w[k] >> 24 != 0x18u) continue;
        if (w[k + 1u] == 0x4Cu) { w[k + 2u] = (u32)wave.ring & 0x1FFFFFFFu; got |= 1u; }
        else if (w[k + 1u] == 0x58u) { w[k + 2u] = PITCH; got |= 2u; }
    }
    if (got != 3u) return;
    u32 sync = q[8], x = (u32)(wave_scroll() + RING * 4096) % RING, first = RING - x;
    int top = B->wave[1];
    if (first >= 800u) q = copy_around(q, cmd, x, 0, 0, top, 800, tall);
    else { q = copy_around(q, cmd, x, 0, 0, top, first, tall); q = copy_around(q, cmd, 0, 0, first, top, 800u - first, tall); }
    q = copy(q, cmd, RING, 0, look()->head - 2u, top, 4, tall); /* the playhead */
    if (n + 56u + more <= room) q = mate_show(q, cmd); else mate.view = 0;
    q[0] = sync; q[1] = 0;
    R32(req - 4u) = (u32)(q + 2);
    ui_count[3]++;
}

static void wave_head(u16 colour)               /* the four spare columns: the playhead and its edge */
{
    playhead = colour;
    if (!wave.ring) return;
    volatile u32 *q = (volatile u32 *)(wave.ring + RING);
    for (int y = 0; y < WH + SH; y++, q += PITCH / 2) { q[0] = (u32)colour << 16; q[1] = colour; }
}

static u16 stem;                                /* the colour of the line's ends above and under the box, in the UI picture */
static void stem_paint(void)
{
    if (stem == playhead) return;
    stem = playhead;
    for (int top = B->wave[1], y = top - 3, x = look()->head; y < top + tall + 3; y++) {     /* rows as in design.py */
        if (y == top) y += tall;
        L[y * 800 + x - 1] = L[y * 800 + x] = stem;
    }
}

/* once: 406 KB of the firmware's heap (it has 66 MB free) */
static void wave_place(u32 a, u32 b)
{
    u32 m = keep(PITCH * (WH + SH) * 2 + 64);
    (void)a; (void)b;
    if (!m) return;
    m = (m + 63u) & ~63u;
    for (u32 at = m & ~31u; at < m + PITCH * (WH + SH) * 2; at += 32) __asm__ volatile("ocbp @%0" : : "r"(at));
    wave.ring = (u16 *)RAW(m);
    wave_head(playhead);
    wave.id = 0;
}

/* in place of the firmware's painter: its picture is not seen, so it is not
 * drawn; locking and unlocking it still sends the list wave_show() waits for */
void ui_wave(void)
{
    if (active() && !wave.ring) SAFELY(IN_WAVE, wave_place, 0, 0);
    if (!active() || !wave.ring) { ((void (*)(void))PAINTER)(); return; }
    u32 layer = R32(LAYER), pixels = 0, pitch = 0;
    ((int (*)(u32, u32 *, u32 *))LOCK)(layer, &pixels, &pitch);
    ((int (*)(u32))UNLOCK)(layer);
    ui_count[9]++;
}
