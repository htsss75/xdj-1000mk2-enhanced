/* jpeg.c -- a JPEG picture, small ones only: the covers rekordbox writes in 240 x 240 (part of ui.c).
 *
 * The firmware has the chip decode its covers, straight into places for 110 x 117. For a larger one we do it here, in a
 * task that has time. Baseline only, 8 bits, grey or YCbCr, each colour whole or half as wide and as high; whatever else
 * comes, or makes no sense, is refused, and then there is no picture. Nothing in the file is believed: every length is
 * compared with what is there, and a file that ends too soon is no picture either.
 *
 * Also built for the computer, where tests/test_jpeg.py feeds it thousands of damaged files. */
#define JPEG_MOST 240u              /* columns and rows */

typedef struct { u16 fast[256]; u8 count[17], value[256]; int first[18]; u32 from[17]; } code_t;    /* fast: length << 8 | value, 0 = longer than 8 bits */
static struct {
    const u8 *p, *end;
    u32 bits, nbits, made;          /* made: so many of the last ones are not from the file */
    u16 quant[4][64];
    code_t code[2][4];              /* DC, AC */
    u8 known[2][4], quants;         /* which of them have come */
    struct { u8 id, h, v, q, dc, ac; int last; } part[3];
    u8 y[4][64], c[2][64];
} jp;

static const u8 zigzag[64] = {0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28,
                              35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63};

static int jp_code(code_t *t, const u8 *p, u32 n)       /* a table: 16 counts, then the values. 0 = it makes no sense */
{
    u32 all = 0, code = 0;
    t->count[0] = 0;
    for (u32 i = 1; i <= 16u; i++) all += t->count[i] = p[i - 1u];
    if (all > 256u || n < 16u + all) return 0;
    for (u32 i = 0; i < all; i++) t->value[i] = p[16u + i];
    for (u32 i = 0; i < 256u; i++) t->fast[i] = 0;
    for (u32 i = 1, k = 0; i <= 16u; i++, code <<= 1) {
        t->from[i] = k;
        t->first[i] = (int)code;
        if (code + t->count[i] > 1u << i) return 0;
        for (u32 j = 0; j < t->count[i]; j++, code++, k++)
            if (i <= 8u) for (u32 e = code << (8u - i), last = (code + 1u) << (8u - i); e < last; e++) t->fast[e] = (u16)(i << 8 | t->value[k]);
    }
    return 1;
}

static void jp_fill(void)                               /* 25 bits at least */
{
    while (jp.nbits <= 24u) {
        u32 b = 0;
        if (jp.p < jp.end) {
            b = *jp.p;
            if (b != 0xFFu) jp.p++;
            else if (jp.end - jp.p > 1 && !jp.p[1]) jp.p += 2;
            else b = 0, jp.made += 8u;                  /* a marker: it stays, and zeros come */
        } else jp.made += 8u;
        jp.bits |= b << (24u - jp.nbits);
        jp.nbits += 8u;
    }
}
static u32 jp_take(u32 n)                               /* 1..16 */
{
    if (jp.nbits < n) jp_fill();
    u32 v = jp.bits >> (32u - n);
    jp.bits <<= n; jp.nbits -= n;
    return v;
}
static int jp_value(const code_t *t)                    /* < 0: no such code */
{
    if (jp.nbits < 16u) jp_fill();
    u32 f = t->fast[jp.bits >> 24];
    if (f) { jp.bits <<= f >> 8; jp.nbits -= f >> 8; return (int)(f & 255u); }
    for (u32 n = 9; n <= 16u; n++) {
        u32 k = (jp.bits >> (32u - n)) - (u32)t->first[n];
        if (k >= t->count[n]) continue;
        jp.bits <<= n; jp.nbits -= n;
        return t->value[(t->from[n] + k) & 255u];
    }
    return -1;
}
static int jp_number(u32 n)                             /* of n bits, 0..15 */
{
    if (!n) return 0;
    int v = (int)jp_take(n);
    return v < 1 << (n - 1u) ? v - (1 << n) + 1 : v;
}
static int within(int v, int most) { return v < -most ? -most : v > most ? most : v; }

/* one line of eight, s apart, from the frequencies to the values; 4096 = 1 */
static void jp_turn(int *d, int s, int add, int shift)
{
    int a = (d[2 * s] + d[6 * s]) * 2217, b = a - d[6 * s] * 7567, c = a + d[2 * s] * 3135;
    int e = (d[0] + d[4 * s]) * 4096 + add, f = (d[0] - d[4 * s]) * 4096 + add;
    int x0 = e + c, x3 = e - c, x1 = f + b, x2 = f - b;
    int t0 = d[7 * s], t1 = d[5 * s], t2 = d[3 * s], t3 = d[s];
    int p3 = t0 + t2, p4 = t1 + t3, p1 = t0 + t3, p2 = t1 + t2, p5 = (p3 + p4) * 4816;
    t0 *= 1223; t1 *= 8410; t2 *= 12586; t3 *= 6149;
    p1 = p5 - p1 * 3685; p2 = p5 - p2 * 10497; p3 *= -8034; p4 *= -1597;
    t3 += p1 + p4; t2 += p2 + p3; t1 += p2 + p4; t0 += p1 + p3;
    d[0] = (x0 + t3) >> shift; d[7 * s] = (x0 - t3) >> shift;
    d[s] = (x1 + t2) >> shift; d[6 * s] = (x1 - t2) >> shift;
    d[2 * s] = (x2 + t1) >> shift; d[5 * s] = (x2 - t1) >> shift;
    d[3 * s] = (x3 + t0) >> shift; d[4 * s] = (x3 - t0) >> shift;
}

static int jp_block(u32 which, u8 *o)
{
    int d[64], v = jp_value(&jp.code[0][jp.part[which].dc]);
    const u16 *q = jp.quant[jp.part[which].q];
    if (v < 0 || v > 11) return 0;
    for (u32 i = 0; i < 64u; i++) d[i] = 0;
    jp.part[which].last = within(jp.part[which].last + jp_number((u32)v), 2047);
    d[0] = within(jp.part[which].last * q[0], 2047);
    u32 more = 0;
    for (u32 k = 1; k < 64u; k++) {
        v = jp_value(&jp.code[1][jp.part[which].ac]);
        if (v < 0) return 0;
        if (!(v & 15)) { if (v != 0xF0) break; k += 15u; continue; }        /* no more; or 16 zeros */
        k += (u32)v >> 4;
        if (k > 63u || (v & 15) > 10) return 0;
        d[zigzag[k]] = within(jp_number((u32)v & 15u) * q[k], 2047);
        more = 1;
    }
    if (!more) {                                        /* one colour */
        v = within((d[0] + 4) >> 3, 128) + 128;
        for (u32 i = 0; i < 64u; i++) o[i] = (u8)(v > 255 ? 255 : v);
        return 1;
    }
    for (int i = 0; i < 8; i++) jp_turn(d + i, 8, 2048, 12);
    for (int i = 0; i < 64; i += 8) jp_turn(d + i, 1, (1 << 14) + (128 << 15), 15);
    for (u32 i = 0; i < 64u; i++) o[i] = (u8)(d[i] < 0 ? 0 : d[i] > 255 ? 255 : d[i]);
    return 1;
}

/* n bytes at p into o, 565, w columns to a row. most: so many points fit there. 0 = there is no picture */
static int jpeg(const u8 *p, u32 n, u16 *o, u32 most, u32 *w, u32 *h)
{
    u32 parts = 0, every = 0, high = 1, wide = 1;
    const u8 *end = p + n;
    if (n < 4u || p[0] != 0xFFu || p[1] != 0xD8u) return 0;
    for (u32 a = 0; a < 2u; a++) for (u32 i = 0; i < 4u; i++) jp.known[a][i] = 0;
    jp.quants = 0;
    *w = *h = 0;
    for (p += 2;;) {                                    /* what is before the picture itself */
        while (end - p >= 2 && p[0] == 0xFFu && p[1] == 0xFFu) p++;
        if (end - p < 4 || p[0] != 0xFFu) return 0;
        u32 mark = p[1], len = (u32)p[2] << 8 | p[3];
        if (len < 2u || len > (u32)(end - p) - 2u) return 0;
        const u8 *q = p + 4, *next = p + 2 + len;
        p = next;
        if (mark == 0xDBu) {
            while (q < next) {
                u32 at = *q & 15u, two = *q >> 4;
                if (at > 3u || two > 1u || (u32)(next - q) < 1u + 64u * (two + 1u)) return 0;
                q++;
                for (u32 i = 0; i < 64u; i++, q += two + 1u) { u32 v = two ? (u32)q[0] << 8 | q[1] : q[0]; jp.quant[at][i] = (u16)(v > 2047u ? 2047u : v); }
                jp.quants |= (u8)(1u << at);
            }
        } else if (mark == 0xC4u) {
            while (q < next) {
                u32 kind = *q >> 4, at = *q & 15u, used = 17u;
                if (kind > 1u || at > 3u || (u32)(next - q) < 17u || !jp_code(&jp.code[kind][at], q + 1, (u32)(next - q) - 1u)) return 0;
                for (u32 i = 1; i <= 16u; i++) used += jp.code[kind][at].count[i];
                jp.known[kind][at] = 1;
                q += used;
            }
        } else if (mark == 0xC0u || mark == 0xC1u) {
            if (parts || len < 8u || q[0] != 8u) return 0;
            *h = (u32)q[1] << 8 | q[2]; *w = (u32)q[3] << 8 | q[4]; parts = q[5];
            if (!*w || !*h || *w > JPEG_MOST || *h > JPEG_MOST || *w * *h > most || (parts != 1u && parts != 3u) || len < 8u + 3u * parts) return 0;
            q += 6;
            for (u32 i = 0; i < parts; i++, q += 3) {
                jp.part[i].id = q[0]; jp.part[i].h = q[1] >> 4; jp.part[i].v = q[1] & 15u; jp.part[i].q = q[2];
                if (q[2] > 3u) return 0;
            }
            if (parts == 1u) jp.part[0].h = jp.part[0].v = 1;
            wide = jp.part[0].h; high = jp.part[0].v;
            if (wide - 1u > 1u || high - 1u > 1u) return 0;
            for (u32 i = 1; i < parts; i++) if (jp.part[i].h != 1u || jp.part[i].v != 1u) return 0;
        } else if (mark == 0xDDu) {
            if (len < 4u) return 0;
            every = (u32)q[0] << 8 | q[1];
        } else if (mark == 0xDAu) {
            if (!parts || len < 6u + 2u * parts || q[0] != parts) return 0;
            q++;
            for (u32 i = 0; i < parts; i++, q += 2) {
                jp.part[i].dc = q[1] >> 4; jp.part[i].ac = q[1] & 15u;
                if (q[0] != jp.part[i].id || jp.part[i].dc > 3u || jp.part[i].ac > 3u || !jp.known[0][jp.part[i].dc] || !jp.known[1][jp.part[i].ac] ||
                    !(jp.quants >> jp.part[i].q & 1u)) return 0;
            }
            break;
        } else if (mark - 0xE0u > 15u && mark != 0xFEu) return 0;     /* another kind of JPEG */
    }
    jp.p = p; jp.end = end; jp.bits = jp.nbits = jp.made = 0;
    for (u32 i = 0; i < 3u; i++) jp.part[i].last = 0;
    u32 left = every;
    for (u32 y = 0; y < *h; y += 8u * high)
        for (u32 x = 0; x < *w; x += 8u * wide) {
            if (every && !left--) {                     /* a new start: RST0..7 */
                while (jp.end - jp.p >= 2 && !(jp.p[0] == 0xFFu && jp.p[1] - 0xD0u < 8u)) jp.p++;
                if (jp.end - jp.p < 2) return 0;
                jp.p += 2; jp.bits = jp.nbits = jp.made = 0; left = every - 1u;
                for (u32 i = 0; i < 3u; i++) jp.part[i].last = 0;
            }
            for (u32 i = 0; i < wide * high; i++) if (!jp_block(0, jp.y[i])) return 0;
            for (u32 i = 1; i < parts; i++) if (!jp_block(i, jp.c[i - 1u])) return 0;
            if (jp.made > jp.nbits) return 0;           /* it used what is not there */
            for (u32 j = 0; j < 8u * high && y + j < *h; j++)
                for (u32 i = 0; i < 8u * wide && x + i < *w; i++) {
                    int l = jp.y[(j >> 3) * wide + (i >> 3)][(j & 7u) * 8u + (i & 7u)], r = l, g = l, b = l;
                    if (parts > 1u) {
                        u32 at = (high > 1u ? j >> 1 : j) * 8u + (wide > 1u ? i >> 1 : i);
                        int cb = jp.c[0][at] - 128, cr = jp.c[1][at] - 128;
                        r += cr * 359 >> 8; g -= (cb * 88 + cr * 183) >> 8; b += cb * 454 >> 8;
                        r = r < 0 ? 0 : r > 255 ? 255 : r; g = g < 0 ? 0 : g > 255 ? 255 : g; b = b < 0 ? 0 : b > 255 ? 255 : b;
                    }
                    o[(y + j) * *w + x + i] = (u16)((u32)r >> 3 << 11 | (u32)g >> 2 << 5 | (u32)b >> 3);
                }
        }
    return 1;
}
