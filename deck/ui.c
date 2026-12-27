/* ui.c -- our own playing screen on the XDJ-1000MK2 (firmware 1.45).
 *
 * The firmware draws with command lists for the 2D engine. We see every list
 * just before it is sent. While the playing screen is up:
 *  - lists that draw the firmware's own buttons and labels into the UI picture
 *    lose their draw commands, so our picture stays;
 *  - the list that puts the finished screen together is our clock: before it
 *    goes out we paint our background once, then only the values that changed;
 *  - the firmware's live waveform pictures are kept, moved and stretched into
 *    our boxes.
 *  - its messages ("SYNC ON") are kept too, over our overview.
 * On every other screen nothing is touched, and coming back repaints.
 *
 * The method comes from XDJ Mod Studio (MIT, see THIRD-PARTY.md); this code and
 * the screen format (design.py) are our own. */
typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned int u32;
#define R32(a) (*(volatile u32 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R8(a)  (*(volatile u8 *)(a))
#define RAW(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)       /* past the cache */

#ifndef BLOB
#define BLOB 0x0A020000u
#endif
/* firmware 1.45 */
#define MODEW    0x13BCB740u        /* screen: 1 playing, 2 browse, 4 info, 7 perform */
#define UILAYER  0x0B613A00u        /* the firmware's UI picture, 800 px a row */
#define POSMS    0x0B5DF804u        /* play position, ms */
#define LENMS    0x0B5E5088u        /* track length, ms */
#define BPM100   0x0B5E5050u        /* track BPM x100, 16 bit */
#define TITLE    0x0B5F1308u        /* UTF-16 */
#define TRACKNO  0x0B5DF874u        /* 8 bit read; 01.. as the firmware shows it */
#define RANGE    0x0D5AEA84u        /* tempo range: 0 +-6, 1 +-10, 2 +-16, 3 WIDE */
#define TEMPO    0x0D5AEA80u        /* s16, the tempo in use, 0.01 % (fader alone: 0x0D5AE920) */
#define QUANTON  0x0C7A485Cu        /* the next four: 1 = on */
#define SLIPON   0x0D5AE8DCu
#define SYNCON   0x0D5AE918u
#define MTON     0x0D5B0E64u

#define NOP 0x08000000u
#define MAXF 32

typedef struct {
    u32 magic, size, pic, fields, nf, fonts, nfonts, lamps, nlamps;
    s16 wave[4], over[4];
} blob_t;
typedef struct { u8 src, font, align, pad; s16 x, y, x0, y0, x1, y1; u16 col, pad2; } field_t;
typedef struct { u16 bits; u8 w, h; s8 dx, dy; u8 adv, pad; } glyph_t;
typedef struct { u16 which, x, y, w, h, pad; u32 lit; } lamp_t;
#define B ((const blob_t *)BLOB)

u32 ui_on = 1;
u32 ui_count[8];                    /* 0 frames, 1 full paints, 2 commands off, 3 pictures moved, 4 texts off, 5 fields */
static u32 painted, last[MAXF], shown;     /* shown: one bit per lit lamp */
static u16 *const L = (u16 *)(UILAYER | 0xA0000000u);

static int active(void) { return ui_on == 1 && B->magic == 0x31304B44u && R32(RAW(MODEW)) == 1; }

/* ------------------------------------------------------------- painting -- */
static void picture(int x0, int y0, int x1, int y1)
{
    u32 pic = BLOB + B->pic;
    for (int y = y0; y < y1; y++) {
        const u16 *r = (const u16 *)(pic + R32(pic + 4u * (u32)y));
        u16 *row = L + y * 800;
        for (int x = 0; x < x1; r += 2) {
            int e = x + r[0], a = x > x0 ? x : x0, b = e < x1 ? e : x1;
            for (; a < b; a++) row[a] = r[1];
            x = e;
        }
    }
}

static u16 mix(u16 bg, u16 fg, u32 a)       /* a 0..15 */
{
    if (a == 15) return fg;
    u32 b = (bg | (u32)bg << 16) & 0x07E0F81Fu, f = (fg | (u32)fg << 16) & 0x07E0F81Fu;
    a = (a * 32u + 7u) / 15u;
    b = (b + (((f - b) * a) >> 5)) & 0x07E0F81Fu;
    return (u16)(b | b >> 16);
}

static u32 font(int i) { return BLOB + B->fonts + (u32)i * (4u + 96u * 8u); }
static const glyph_t *glyph(u32 f, u8 c) { return (const glyph_t *)(f + 4u + (u32)((c < 32 || c > 127 ? '?' : c) - 32) * 8u); }

static void letter(u32 f, const glyph_t *g, int x, int y, const field_t *d)
{
    const u8 *bits = (const u8 *)(BLOB + R32(f) + g->bits * 4u);
    u32 p = 0;
    for (int j = 0; j < g->h; j++) {
        int yy = y + g->dy + j, in = yy >= d->y0 && yy < d->y1;
        u16 *row = L + yy * 800;
        for (int i = 0; i < g->w; i++, p++) {
            u32 a = p & 1 ? bits[p >> 1] >> 4 : bits[p >> 1] & 15u;
            int xx = x + g->dx + i;
            if (a && in && xx >= d->x0 && xx < d->x1) row[xx] = mix(row[xx], d->col, a);
        }
    }
}

/* --------------------------------------------------------------- values -- */
static char *two(char *o, u32 v) { *o++ = (char)('0' + v / 10u % 10u); *o++ = (char)('0' + v % 10u); return o; }
static char *num(char *o, u32 v) { if (v > 9u) o = num(o, v / 10u); *o++ = (char)('0' + v % 10u); return o; }
static char *minsec(char *o, u32 ms)
{
    u32 s = ms / 1000u, m = s / 60u;
    o = two(o, m > 99u ? 99u : m); *o++ = ':';
    return two(o, s % 60u);
}

/* our letters are ASCII: Latin-1 accents lose the accent, the rest shows '?' */
static char *title(char *o)
{
    static const char latin[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYPsaaaaaaaceeeeiiiidnooooo/ouuuuypy";
    for (int i = 0; i < 90; i++) {
        u32 c = R16(RAW(TITLE + 2u * (u32)i));
        if (!c) break;
        if (c == 0x2019u || c == 0x2018u || c == '`') c = '\'';
        else if (c == 0x2013u || c == 0x2014u) c = '-';
        else if (c >= 0xC0u && c < 0x100u) c = (u8)latin[c - 0xC0u];
        *o++ = (char)(c < 32u || c > 126u ? '?' : c);
    }
    return o;
}

typedef struct { u32 len, left, bpm; int tempo; } now_t;      /* bpm: as played, x10, 0 = none */

static void value(int src, const now_t *n, char *o)
{
    u32 bpm = (R16(RAW(BPM100)) + 5u) / 10u, ok = n->len != 0;
    if (src >= 11) bpm = n->bpm;
    if (bpm > 6000u) bpm = 0;           /* 0xFFFF: not analysed */
    switch (src) {
    case 1: o = title(o); break;
    case 2: if (ok) o = minsec(o, n->left); else { *o++ = '-'; *o++ = '-'; *o++ = ':'; *o++ = '-'; *o++ = '-'; } break;
    case 3: if (ok) { *o++ = '.'; *o++ = (char)('0' + n->left / 100u % 10u); o = two(o, n->left % 100u); } break;
    case 4: if (ok) o = minsec(o, n->len); break;
    case 5: case 11:
        if (ok && bpm) o = num(o, bpm / 10u);
        else if (src == 11) { *o++ = '-'; *o++ = '-'; *o++ = '-'; }
        break;
    case 6: case 12: if (ok && bpm) { *o++ = '.'; *o++ = (char)('0' + bpm % 10u); } break;
    case 7: {                           /* two decimals, one in the WIDE range, like the firmware */
        int v = n->tempo;
        if (v) *o++ = v < 0 ? '-' : '+';
        if (v < 0) v = -v;
        o = num(o, (u32)v / 100u); *o++ = '.'; *o++ = (char)('0' + v / 10 % 10);
        if ((R8(RAW(RANGE)) & 3u) != 3u) *o++ = (char)('0' + v % 10);
        break;
    }
    case 8: {                           /* ` is drawn as plus-minus */
        const char *r = "`6\0\0\0`10\0\0`16\0\0WIDE" + 5u * (R8(RAW(RANGE)) & 3u);
        while (*r) *o++ = *r++;
        break;
    }
    case 10: if (ok) o = two(o, R8(RAW(TRACKNO))); else { *o++ = '-'; *o++ = '-'; } break;
    default: *o++ = '-'; break;         /* player number: not found in this firmware yet */
    }
    *o = 0;
}

static void field(const field_t *d, char *s)
{
    u32 f = font(d->font);
    int w = 0, k, room = d->x1 - d->x;
    for (k = 0; s[k]; k++) w += glyph(f, (u8)s[k])->adv;
    if (d->src == 1 && w > room) {      /* a long title: cut, with three dots */
        int e = glyph(f, 127)->adv;
        for (w = 0, k = 0; w + glyph(f, (u8)s[k])->adv + e <= room; k++) w += glyph(f, (u8)s[k])->adv;
        s[k] = 127; s[k + 1] = 0;
    }
    int x = d->align == 0 ? d->x : d->align == 1 ? d->x - w / 2 : d->x - w;
    picture(d->x0, d->y0, d->x1, d->y1);
    for (; *s; s++) {
        const glyph_t *g = glyph(f, (u8)*s);
        letter(f, g, x, d->y, d);
        x += g->adv;
    }
}

static u32 lit(u32 which)
{
    static const u32 at[] = {QUANTON, SLIPON, SYNCON, MTON};
    return which - 1u < 4u && R8(RAW(at[which - 1u])) == 1;
}

static void lamps(void)
{
    const lamp_t *l = (const lamp_t *)(BLOB + B->lamps);
    for (u32 i = 0; i < B->nlamps && i < 32; i++, l++) {
        u32 on = lit(l->which);
        if (on == (shown >> i & 1u)) continue;
        shown ^= 1u << i;
        if (!on) { picture(l->x, l->y, l->x + l->w, l->y + l->h); continue; }
        const u16 *p = (const u16 *)(BLOB + l->lit);
        for (int y = 0; y < l->h; y++)
            for (int x = 0; x < l->w; x++) L[(l->y + y) * 800 + l->x + x] = *p++;
    }
}

static void paint(void)
{
    char s[96];
    now_t n;
    u32 pos = R32(RAW(POSMS));
    n.len = R32(RAW(LENMS));
    if (n.len > 100u * 60000u) n.len = 0;
    n.left = n.len > pos ? n.len - pos : 0;
    n.tempo = (s16)R16(RAW(TEMPO));
    n.bpm = R16(RAW(BPM100));
    n.bpm = n.bpm > 60000u ? 0 : (n.bpm * (u32)(10000 + n.tempo) + 50000u) / 100000u;
    if (!painted) {
        picture(0, 0, 800, 480);
        for (int i = 0; i < MAXF; i++) last[i] = 0;
        shown = 0;
        painted = 1;
        ui_count[1]++;
    }
    const field_t *d = (const field_t *)(BLOB + B->fields);
    for (u32 i = 0; i < B->nf && i < MAXF; i++, d++) {
        u32 h = 5381u;
        value(d->src, &n, s);
        for (const char *p = s; *p; p++) h = h * 33u ^ (u8)*p;
        if (h == last[i]) continue;
        last[i] = h;
        field(d, s);
        ui_count[5]++;
    }
    lamps();
}

/* ------------------------------------------------------- command lists -- */
/* a live picture the firmware lays over the screen: into our boxes */
static void live(volatile u32 *q)
{
    u32 size = q[2];
    int x0 = (s16)(q[4] >> 16), y0 = (s16)q[4], x1 = (s16)(q[6] >> 16), y1 = (s16)q[6];
    int sx, sy, sw, sh;
    const s16 *b;
    if (size == 0x0210002Bu && x0 == 108 && y0 == 380) {    /* a message: same size, middle of the overview */
        u32 l = 136, t = (u32)(B->over[1] + 4), r = l + 527, e = t + 42;
        q[4] = l << 16 | t; q[5] = r << 16 | t; q[6] = r << 16 | e; q[7] = l << 16 | e;
        ui_count[3]++;
        return;
    }
    if (size == 0x01F8008Fu) { b = B->wave; sx = 116; sy = 170; sw = 504; sh = 143; }       /* the waveform */
    else if ((size == 0x01F80022u || size == 0x02000005u || size == 0x0008002Bu || size == 0x01F40006u ||
              size == 0x0210003Cu) && x0 >= 100 && x1 < 640 && y0 >= 380 && y1 < 450) {
        b = B->over; sx = 108; sy = 385; sw = 528; sh = 60;                                 /* the overview's parts */
    } else return;
    if (x1 - x0 + 1 != (int)(size >> 16) || y1 - y0 + 1 != (int)(size & 0xFFFFu)) return;   /* moved already */
    int w = b[2] - b[0], h = b[3] - b[1];
    u32 l = (u32)(b[0] + (x0 - sx) * w / sw), r = (u32)(b[0] + (x1 + 1 - sx) * w / sw - 1);
    u32 t = (u32)(b[1] + (y0 - sy) * h / sh), e = (u32)(b[1] + (y1 + 1 - sy) * h / sh - 1);
    q[4] = l << 16 | t; q[5] = r << 16 | t; q[6] = r << 16 | e; q[7] = l << 16 | e;
    ui_count[3]++;
}

static void list(u32 req, int ours)
{
    volatile u32 *w = (volatile u32 *)R32(req);
    u32 end = R32(req - 4u), n;
    if (((u32)w >> 29) != 5u || end <= (u32)w || end - (u32)w > 0x4000u) return;
    n = (end - (u32)w) >> 2;
    for (u32 i = 0, len; i < n; i += len) {
        u32 op = w[i] >> 24;
        switch (op) {
        case 0x08: case 0x12: len = 1; break;
        case 0x40: case 0x48: len = 2; break;
        case 0x18: len = 3; break;
        case 0x80: case 0xA0: case 0xA2: len = 6; break;
        case 0x82: len = 8; break;
        case 0xB0: len = 3 + (i + 1 < n ? w[i + 1] & 0xFFFFu : 0); break;
        default: return;                /* not a list we know: leave it alone */
        }
        if (i + len > n) return;
        if (ours && op >= 0x80) {
            for (u32 k = 0; k < len; k++) w[i + k] = NOP;
            ui_count[2]++;
        } else if (op == 0x82) live(&w[i]);
    }
}

/* the list that puts the finished screen together: a whole-screen copy of the UI picture */
static int composes(u32 req)
{
    volatile u32 *w = (volatile u32 *)R32(req);
    u32 end = R32(req - 4u);
    if (((u32)w >> 29) != 5u || end <= (u32)w || end - (u32)w > 0x4000u) return 0;
    return w[13] == 0x4Cu && (w[14] & 0x1FFFFFFFu) == UILAYER && w[27] >> 24 == 0x82u && w[29] == 0x032001E0u;
}

int ui_flush(u32 dev, u32 req)
{
    (void)dev;
    if (!active()) { painted = 0; return 0; }
    if (composes(req)) { ui_count[0]++; paint(); }
    list(req, (R32(req + 12u) & 0x1FFFFFFFu) == UILAYER && R32(req + 32u) == 1600u);
    return 0;
}

/* t = the firmware's text job: +8 = size of the picture it draws into. Only the
 * whole-screen one is ours; messages have their own */
int ui_text_off(u32 t)
{
    if (!active() || R32(t + 8u) != 0x01E00320u) return 0;
    ui_count[4]++;
    return 1;
}
