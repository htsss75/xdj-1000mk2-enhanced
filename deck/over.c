/* over.c -- the overview: the whole track under the screen (part of ui.c).
 *
 * The firmware lays five pictures over every picture for it: waveform, bar,
 * minutes, cues, playhead. list() takes them out, and all of it is painted here,
 * into the UI picture, and only the columns that changed: two or three times a
 * second those under the playhead.
 *
 * Nothing tells when a cue changes. So the table of marks (see markers() in
 * wave.c) is read a part per picture, and at once when the big waveform finds a
 * change, which is where the player stands: where cues are set and deleted. */
#define X0 (V->over[0])             /* the track's first column */
#define Y0 (V->over[1])
#define WIDTH (V->over[2] - V->over[0])
#define ROWS 80
#define BASE 60                     /* the bands stand on this row, */
#define HIGH 46                     /* this high at most */
#define BAR 62
#define FOOT 67                     /* minutes */
#define CUE 67
#define CHUNK 16
#define NEEDLE 0x07E0u              /* the firmware's colour for it */
#define MOST 48                     /* marks */
#define MSG_W (WIDTH < 528 ? WIDTH : 528)       /* a message such as EMERGENCY LOOP lies over the bands here, and hides them */
#define MSG_X ((V->over[0] + V->over[2] - MSG_W) / 2)

typedef struct { u32 at; u16 colour; s16 x; u8 shape, hang, pad[2]; } mark_t;       /* shape 0..7 hot cue, 8 memory point, 9 cue point */

static struct {
    mark_t mark[2][MOST];
    u32 n[2], shown;                /* mark[shown] is on the picture, the other list is being gathered */
    u32 next, hurry;                /* the entry it goes on from */
    u32 marked;                     /* remark.done when that began, see wave.c */
    u32 serial;                     /* the track they belong to */
    int head;                       /* the playhead's column, from X0 */
    u16 colour;
    u32 said, message;              /* a message was in the lists of this picture, see why.c; the bands are out of its way */
    u32 told, wet;                  /* the one that is written here; columns were painted over it */
    u32 sum;                        /* of the firmware's table, if that is drawn */
    u32 looks;                      /* wave.looks when it was painted */
    u32 bar;                        /* "ending" when the bar was painted */
    u32 needle, drawn;              /* where a finger on the overview would jump to: its column + 1, 0 = none */
} over;

static int over_ours(void) { return wave.kind && wave.small && wave.nsmall && wave.len; }
static void over_look(void) { over.next = 0; over.n[!over.shown] = 0; over.hurry = 1; }

static void tell(u32 which);        /* why.c */

static u16 strip[ROWS][CHUNK];

static u32 bar(void) { return over.bar == 1u ? SOON : over.bar ? look()->beat : 0xFFFFu; }        /* of what is still to be played */

static void put(u32 shape, int from, int x, int y, u32 col, int a, int b)
{
    const u8 *m = look()->shape[shape] + 13 * from;
    for (int j = from; j < 13 && y + j < ROWS; j++, m += 13)
        for (int i = 0; i < 13; i++) {
            if (!m[i] || x + i < a || x + i >= b) continue;
            u16 *q = &strip[y + j][x + i - a];
            *q = mix(mix(*q, (u16)col, m[i] >> 4), 0, m[i] & 15u);
        }
}
static void edged(u32 shape, int from, int x, int y, u32 col, int a, int b)
{
    put(shape, from, x - 1, y, 0, a, b);
    put(shape, from, x + 1, y, 0, a, b);
    put(shape, from, x, shape == 9u ? y - 1 : y + 1, 0, a, b);
    put(shape, from, x, y, col, a, b);
}

static void column(int c, u16 *q)           /* the track itself, in a strip that is black */
{
    const look_t *k = look();
    u32 six = wave.smallkind == 6u, size = six ? 3u : 6u, w = (u32)WIDTH, a = 0, b = 0, t = 0;
    u32 i = (u32)c * wave.nsmall / w, e = (u32)(c + 1) * wave.nsmall / w;
    const u16 *weight = k->weight[!six], *in = k->over;
    u16 two[2];
    if (wave.smallkind < 4u) {              /* two colours: up to the front's height, and above it up to the back's */
        const u16 *p = (const u16 *)wave.small + 3u * i;
        u32 shade = p[2] & 14u;
        two[0] = wave.smallkind == RGB ? (u16)opaque(p[1]) : R16(SHADES + 16u + shade);
        two[1] = wave.smallkind == RGB ? p[0] : R16(SHADES + shade);
        in = two;
        b = t = ((u32)p[2] >> 10) * HIGH * 32u / 5u;        /* 40 is the most there is; Q8 */
        a = ((u32)p[2] >> 4 & 63u) * HIGH * 32u / 5u;
    } else do {                                    /* the highest of the entries that share this column */
        const u8 *p = wave.small + i * size + size - 3u;    /* PWV4 has three more bytes in front */
        u32 l = p[0] * weight[0], m = l + p[1] * weight[1], h = m + p[2] * weight[2];
        if (h >= t) { a = l; b = m; t = h; }
    } while (++i < e);
    a >>= 8; b >>= 8; t >>= 8;
    if (t > HIGH) t = HIGH;
    if (over.message && (u32)(c + X0 - MSG_X) < (u32)MSG_W) t = 0;
    u32 half = c < over.head ? 0x7BEFu : 0;                 /* played: half as bright */
    u16 *o = q + (BASE - 1) * CHUNK;
    for (u32 y = 0; y < t; y++, o -= CHUNK) {
        u32 v = in[y < a ? 0 : y < b ? 1 : 2];
        *o = (u16)(half ? v >> 1 & half : v);
    }
    for (int y = BAR; y < BAR + 3; y++) q[y * CHUNK] = (u16)(half ? k->beat : bar());
    if (!c || (u32)c * wave.len / w / 9000u != (u32)(c - 1) * wave.len / w / 9000u)
        for (int y = FOOT; y < FOOT + 6; y++) q[y * CHUNK] = 0xFFFFu;
}

static void line(int at, u32 col, int a, int b)      /* at: from X0 */
{
    at += X0;
    for (int x = at - 1; x < at + 3; x++) {
        if (x < a || x >= b) continue;
        for (int y = 14; y < BAR + 3; y++) strip[y][x - a] = (u16)(x == at || x == at + 1 ? col : 0);
    }
}

static void over_cols(int a, int b)         /* columns [a, b) of the screen, both even, at most CHUNK */
{
    const mark_t *list = over.mark[over.shown], *end = list + over.n[over.shown];
    for (int y = 0; y < ROWS; y++) for (int x = 0; x < CHUNK; x++) strip[y][x] = 0;
    for (int x = a; x < b; x++) if (x >= X0 && x < X0 + WIDTH) column(x - X0, &strip[0][x - a]);
    line(over.head, over.colour, a, b);
    if (over.drawn) line((int)over.drawn - 1, NEEDLE, a, b);
    for (int pass = 0; pass < 2; pass++)    /* letters over memory points */
        for (const mark_t *m = list; m < end; m++) {
            if (m->x + 14 <= a || m->x - 1 >= b || (m->shape < 8u) != pass) continue;
            if (m->shape == 9u) edged(9, 0, m->x, CUE, m->colour, a, b);
            else if (m->hang) edged(8, TIP, m->x, 1 + HANG, m->colour, a, b);
            else put(m->shape, 0, m->x, 1, m->colour, a, b);
        }
    for (int y = 0; y < ROWS; y++) {
        volatile u32 *o = (volatile u32 *)(L + (Y0 + y) * 800 + a);
        for (int x = 0; x < b - a; x += 2) *o++ = strip[y][x] | (u32)strip[y][x + 1] << 16;
    }
}

static void over_range(int a, int b)
{
    int lo = (X0 - 8) & ~1, hi = (X0 + WIDTH + 9) & ~1;
    a = a < lo ? lo : a & ~1; b = b > hi ? hi : (b + 1) & ~1;
    if (a < MSG_X + MSG_W && b > MSG_X) over.wet = 1;
    for (; a < b; a += CHUNK) over_cols(a, a + CHUNK < b ? a + CHUNK : b);
}

static void bar_paint(void)
{
    u32 c = bar();
    for (int y = Y0 + BAR; y < Y0 + BAR + 3; y++) {
        int x = X0 + over.head + 3, e = X0 + WIDTH;
        if (x < e && x & 1) L[y * 800 + x++] = (u16)c;
        for (; x + 1 < e; x += 2) *(volatile u32 *)(L + y * 800 + x) = c | c << 16;
        if (x < e) L[y * 800 + x] = (u16)c;
    }
    if (over.drawn) over_range(X0 + (int)over.drawn - 2, X0 + (int)over.drawn + 2);
}

static u32 among(const mark_t *m, const mark_t *list, u32 n)
{
    for (; n; n--, list++)
        if (list->at == m->at && list->shape == m->shape && list->colour == m->colour && list->hang == m->hang) return 1;
    return 0;
}

static void gather(void)
{
    u32 to = !over.shown, i = over.next, e = i + (over.hurry ? 2048u : 256u), n = over.n[to], c;
    mark_t *list = over.mark[to], *was = over.mark[over.shown];
    if (!wave.marks) return;
    if (remarking() || over.marked != remark.done) { over.marked = remark.done; over.next = 0; over.n[to] = 0; over.hurry = 1; return; }   /* from the start, when it is complete */
    if (e > wave.len) e = wave.len;
    for (const u32 *p = (const u32 *)(wave.marks + 12u * i); i < e; i++, p += 3) {
        if (!(p[0] & ~0x18u)) continue;
        int x = X0 + (int)(i * (u32)WIDTH / wave.len) - 6;
        for (u32 what = 0; what < 3u && n < MOST; what++) {
            u32 s = what == 0 ? memory(p, &c) ? 8u : 10u : what == 1u ? letter(p, &c) : p[0] & 4u ? 9u : 10u;
            if (what == 2u) c = look()->cue;
            if (what == 1u && s == 8u) continue;
            if (s < 10u) list[n++] = (mark_t){i, (u16)c, (s16)x, (u8)s, 0, {0, 0}};
        }
    }
    over.next = i; over.n[to] = n;
    if (i < wave.len) return;
    for (u32 j = 0; j < n; j++)
        for (u32 k = 0; list[j].shape == 8u && k < n; k++)
            if (list[k].shape < 8u && list[k].x - list[j].x < 8 && list[j].x - list[k].x < 8) list[j].hang = 1;
    over.shown = to;
    for (u32 j = 0; j < n; j++) if (!among(&list[j], was, over.n[!to])) over_range(list[j].x - 1, list[j].x + 14);
    for (u32 j = 0; j < over.n[!to]; j++) if (!among(&was[j], list, n)) over_range(was[j].x - 1, was[j].x + 14);
    over.n[!to] = 0; over.next = 0; over.hurry = 0;
}

static void over_track(u32 said)
{
    u32 pos = R32(WAVEPOS);
    if (wave.smallkind < 4u) {              /* it can come after the rest of the track, and nothing says so */
        u32 sum = 0;
        for (int i = NSMALL * 6 / 4 - 1; i >= 0; i -= 29) sum = sum * 31u ^ ((const u32 *)wave.small)[i];
        if (sum != over.sum) { over.sum = sum; over_shown = 0; }
    }
    int head = (int)((pos < wave.len ? pos : wave.len - 1u) * (u32)WIDTH / wave.len), old = over.head;
    if (over_shown != wave.serial || over.looks != wave.looks) {
        over_shown = wave.serial; over.looks = wave.looks;
        if (over.serial != wave.serial) { over.serial = wave.serial; over.n[over.shown] = 0; over_look(); }
        over.head = head; over.colour = playhead; over.drawn = over.needle; over.message = said;
        over.bar = ending;
        over_range(0, 800);
        return;
    }
    if (said != over.message) { over.message = said; over_range(MSG_X, MSG_X + MSG_W); }
    if (over.bar != ending) { over.bar = ending; bar_paint(); }
    if (head != old || over.colour != playhead) {
        over.head = head; over.colour = playhead;
        over_range(X0 + (head < old ? head : old) - 1, X0 + (head < old ? old : head) + 3);
    }
    if (over.needle != over.drawn) {
        int was = X0 + (int)over.drawn - 1, is = X0 + (int)over.needle - 1;
        u32 gone = over.drawn;
        over.drawn = over.needle;
        if (gone) over_range(was - 1, was + 3);
        if (over.drawn) over_range(is - 1, is + 3);
    }
    gather();
}

static void over_paint(void)
{
    u32 said = over.said, ours = over_ours();
    over.said = 0;
    if (ours) over_track(said);             /* else no data, or none any more: the stick was pulled. The firmware shows its own */
    else {
        if (over_shown || (over.told && over.told != said)) { picture((X0 - 8) & ~1, Y0, (X0 + WIDTH + 9) & ~1, Y0 + ROWS); over.told = 0; }
        over_shown = 0;
    }
    if (said < 2u) over.told = 0;
    else if (over.told != said || over.wet) { tell(said); over.told = said; }
    over.wet = 0;
}
