/* cover.c -- the track's cover, left of the title.
 *
 * The firmware shows covers in its lists and in INFO. A task of its own reads
 * them, has the chip's JPEG unit decode them and keeps the last 512, as they
 * are shown in INFO: 110 x 117, for its pixels are wider than high. We take the
 * picture from there, make it small once and keep that. If it is not there yet
 * (TRACK > to a track no list has shown) the firmware is asked for it, once.
 *
 * Which cover: the answer the header's text comes from names it, and passes
 * through ui_header() for every track, those of other players included. */
#define HEADER   0x095140C4u        /* (answer, lines): fills the playing screen's header */
#define COVERS   0x157F905Cu        /* 512 of these: state (1 = there), 3 words, the cover's name (2 words), a strip for lists, the picture */
#define COVER_ST 0x7818u            /* from one to the next */
#define ASK      0x09411FE8u        /* (name, {0, 0, 0}, number of ours): get this one. Does not wait; 0 = will do */

#define COVER_X  62                 /* design.py draws a note there */
#define COVER_Y  6
#define COVER_W  40
#define COVER_H  41
#define TRIES    40u                /* 4 times a second: a stick needs less than a second, a player on the network more */

static struct { u32 player, id; } wanted;   /* the cover's name: player, device and kind in one word; 0 = the track has none */
static struct { u32 player, id, tries; u8 asked, there, drawn; u16 small[COVER_W * COVER_H]; } cover;

/* in the interface's task. line: {kind, name (2 words), u16 length, text}; the first is the header's own */
u32 ui_header(u32 line, u32 lines)
{
    int ok = in_ram(line) && (R32(line) & 0xFFu) == 0x54u;
    wanted.player = ok ? R32(line + 4u) : 0;
    wanted.id = ok ? R32(line + 8u) : 0;
    settled = ui_count[0] + SETTLE;
    return ((u32 (*)(u32, u32))HEADER)(line, lines);
}

static u32 cover_find(void)
{
    for (u32 p = COVERS; p < COVERS + 512u * COVER_ST; p += COVER_ST)
        if (R32(p) == 1 && R32(p + 20u) == cover.id && R32(p + 16u) == cover.player) return p;
    return 0;
}

/* 11 columns or rows become 4; of the rows, two at the top and at the bottom are left out */
static void cover_shrink(u32 place)
{
    u32 from = RAW((place + 0x11A8u + 15u) & ~15u) + 2u * 224u, y = 0;
    u16 *o = cover.small;
    for (u32 j = 1; j <= COVER_H; j++) {
        u32 r[COVER_W], g[COVER_W], b[COVER_W], rows = 0;
        for (int i = 0; i < COVER_W; i++) r[i] = g[i] = b[i] = 0;
        for (; y < j * 11u / 4u; y++, rows++, from += 224u) {
            u32 two = 0, x = 0;
            for (u32 i = 0; i < COVER_W; i++)
                for (; x < (i + 1u) * 11u / 4u; x++) {
                    two = x & 1u ? two >> 16 : R32(from + 2u * x);
                    r[i] += two >> 11 & 31u; g[i] += two >> 5 & 63u; b[i] += two & 31u;
                }
        }
        for (u32 i = 0; i < COVER_W; i++) {
            u32 n = rows * ((i + 1u) * 11u / 4u - i * 11u / 4u), k = 65536u / n + 1u;
            *o++ = (u16)opaque((r[i] * k >> 16) << 11 | (g[i] * k >> 16) << 5 | b[i] * k >> 16);
        }
    }
}

static void cover_paint(void)
{
    u32 id = R32(LENMS) ? wanted.id : 0;
    if (id != cover.id || wanted.player != cover.player) {
        cover.id = id;
        cover.player = wanted.player;
        cover.tries = cover.asked = 0;
        if (cover.there) cover.there = cover.drawn = 0;
    }
    if (id && !cover.there && cover.tries < TRIES && (!cover.tries || !(ui_count[0] & 15u))) {
        u32 at = cover_find();
        cover.tries++;
        if (at) {
            cover_shrink(at);
            if (cover_find() == at) cover.there = 1, cover.drawn = 0;       /* not given to another one meanwhile */
        } else if (!cover.asked) {
            static u32 number = 0x4B440000u;
            u32 name[2] = {cover.player, id};
            u16 none[3] = {0, 0, 0};
            cover.asked = ((int (*)(u32 *, u16 *, u32))ASK)(name, none, ++number) == 0;
        }
    }
    if (cover.drawn) return;
    cover.drawn = 1;
    if (!cover.there || hidden) { picture(COVER_X, COVER_Y, COVER_X + COVER_W, COVER_Y + COVER_H); return; }
    const u16 *p = cover.small;
    for (int y = COVER_Y; y < COVER_Y + COVER_H; y++) {
        volatile u32 *o = (volatile u32 *)(L + y * 800 + COVER_X);
        for (int x = 0; x < COVER_W; x += 2, p += 2) *o++ = p[0] | (u32)p[1] << 16;
    }
}
