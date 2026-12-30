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
#define IMAGE    0x09293BB0u        /* (player, cover's number, &size, &JPEG): ask another player; the JPEG is to be freed. 0x09293C98 is the same by the track's number */
#define COVERBOX 0x157F8044u        /* -> mailbox of the task that keeps the covers */
#define PICTURE  97u                /* a question of ours, like QUESTION in mate.c */
#define LARGEST  0x8000u            /* bytes; covers of 80 x 80 have less than 10000 */

#define TRIES    40u                /* 4 times a second: a stick needs less than a second, a player on the network more */
#define WIDEST   54                 /* w at most */

/* a cover on the screen, w and x even; design.py draws a note there. by: so many of the firmware's columns and rows,
 * skip rows at its top left out, become 4. small: w * h colours */
typedef struct { u32 player, id, tries, when; u8 asked, there, drawn, w, h, by, skip; s16 x, y; u16 *small; } art_t;
static u16 cover_small[40 * 41];
static art_t cover = {.w = 40, .h = 41, .by = 11, .skip = 2, .x = 70, .y = 12, .small = cover_small};
static struct { u32 player, id, count; volatile u32 again; } wanted;       /* the cover's name: player (the low byte), device and kind in one word; 0 = the track has none. again, count: a new track, and from another stick the same name is another cover */

/* in the interface's task. line: {kind, name (2 words), u16 length, text}; the first is the header's own */
u32 ui_header(u32 line, u32 lines)
{
    int ok = in_ram(line) && (R32(line) & 0xFFu) == 0x54u;
    wanted.player = ok ? R32(line + 4u) : 0;
    wanted.id = ok ? R32(line + 8u) : 0;
    wanted.again = 1;
    wanted.count++;
    settled = ui_count[0] + SETTLE;
    return ((u32 (*)(u32, u32))HEADER)(line, lines);
}

static u32 art_find(const art_t *a)
{
    for (u32 p = COVERS; p < COVERS + 512u * COVER_ST; p += COVER_ST)
        if (R32(p) == 1 && R32(p + 20u) == a->id && R32(p + 16u) == a->player) return p;
    return 0;
}

/* from: the first column and row that count, pitch: bytes from a row to the next, sx, sy: so many of its columns
 * and rows, x256, become one */
static void art_shrink(u16 *o, u32 w, u32 h, u32 from, u32 pitch, u32 sx, u32 sy)
{
    u32 y = 0;
    for (u32 j = 1; j <= h; j++) {
        u32 r[WIDEST], g[WIDEST], b[WIDEST], rows = 0;
        for (u32 i = 0; i < w; i++) r[i] = g[i] = b[i] = 0;
        for (; y < j * sy >> 8; y++, rows++, from += pitch) {
            u32 at = from & ~3u, odd = from >> 1 & 1u, x = odd, two = odd ? R32(at) >> 16 : 0;      /* two at a time: past the cache each access counts */
            for (u32 i = 0; i < w; i++)
                for (u32 e = ((i + 1u) * sx >> 8) + odd; x < e; x++) {
                    if (!(x & 1u)) two = R32(at + 2u * x);
                    r[i] += two >> 11 & 31u; g[i] += two >> 5 & 63u; b[i] += two & 31u;
                    two >>= 16;
                }
        }
        for (u32 i = 0; i < w; i++) {
            u32 n = rows * (((i + 1u) * sx >> 8) - (i * sx >> 8)), k = 65536u / n + 1u;
            *o++ = (u16)opaque((r[i] * k >> 16) << 11 | (g[i] * k >> 16) << 5 | b[i] * k >> 16);
        }
    }
}

/* once per picture or so: which cover it is to be, id 0 = none. It comes as soon as the firmware has it */
static void art_want(art_t *a, u32 player, u32 id)
{
    if (id != a->id || player != a->player) {
        a->id = id;
        a->player = player;
        a->tries = a->asked = 0;
        if (a->there) a->there = a->drawn = 0;
    }
    if (!id || a->there || a->tries >= TRIES || (a->tries && ui_count[0] - a->when < 16u)) return;
    u32 at = art_find(a);
    a->tries++;
    a->when = ui_count[0];
    if (at) {
        art_shrink(a->small, a->w, a->h, RAW((at + 0x11A8u + 15u) & ~15u) + a->skip * 224u, 224u, a->by * 64u, a->by * 64u);   /* the JPEG unit has put it there, not the processor */
        if (art_find(a) == at) a->there = 1, a->drawn = 0;              /* not given to another one meanwhile */
    } else if (!a->asked) {
        static u32 number = 0x4B440000u;
        u32 name[2] = {player, id};
        u16 none[3] = {0, 0, 0};
        a->asked = ((int (*)(u32 *, u16 *, u32))ASK)(name, none, ++number) == 0;
        if (a->asked && player & 255u) link_send(PICTURE, number, player, id);
    }
}

/* In the task that talks to other players. For a track of theirs the firmware does not ask for the cover by its name but
 * for "that of line n of the list that is open", so all it gets for us is a no. We ask by the name and hand the
 * answer to the task that keeps the covers, as if the firmware's had come late: it has kept a place for it. */
static void art_fetch(u32 server, u32 message)
{
    u32 number = R32(message + 40u), source = R32(message + 44u), id = R32(message + 48u), from = source, size = 0, data = 0;
    u32 player = ((u32 (*)(u32, u32 *))REACH)(server, &from);
    if (player) {
        if (!((int (*)(u32, u32, u32 *, u32 *))IMAGE)(player, id, &size, &data) || !data || size > LARGEST) size = 0;
        drop(player);
    }
    u32 *m = (u32 *)((u32 (*)(u32))MALLOC)(0x70u + ((size + 3u) & ~3u));
    if (m) {
        for (u32 i = 0; i < 0x70u / 4u; i++) m[i] = 0;
        m[1] = TAG('_', 'M', 'S', 'G'); m[2] = 0x13C5u; m[3] = number; m[7] = size; m[8] = 0x70u;  /* that task frees it; size 0: there is none */
        m[9] = source; m[10] = id;
        for (u32 i = 0; i < size; i++) ((u8 *)m)[0x70u + i] = R8(data + i);
        ((int (*)(u32, u32))SEND)(R32(COVERBOX), (u32)m);
    }
    drop(data);
}

/* The large one, for INFO of the loaded track. The database names a file of 80 x 80, a7.jpg, and that is all the firmware ever
 * reads; rekordbox writes another one next to it, a7_m.jpg, of 240 x 240. So we ask for the cover once more, with the firmware's own
 * question, and while that is on its way this row's name gets the _m. Only for this player's stick: another player gives what
 * its own database says. If there is no such file, or it is not what we can decode, the small one stays. */
#define LARGER 96u                  /* a question of ours */
static struct {
    volatile u32 state;             /* 0 not asked for, 1 on its way, 2 there, 3 there is none */
    volatile u32 row;               /* the cover whose name is to be the other one's, 0 = none */
    u32 good;                       /* it could be read */
    u32 count, w, h;                /* count: the track's, see wanted */
    u16 *at;                        /* w * h colours; taken once and kept */
} large;

/* in the task that reads the database. A row of its covers: number, text; a short text is {2 * (its length + 1) + 1, letters} */
static u32 large_name(u32 s)
{
    static u8 name[128];
    const u8 *p = (const u8 *)s;
    u32 n = p[0] >> 1, i;
    if (s & 3u || !(p[0] & 1u) || n < 8u || n > 120u || R32(s - 4u) != large.row || p[1] != '/' || p[n - 4u] != '.') return s;
    for (i = 1; i < n - 4u; i++) name[i] = p[i];
    name[i++] = '_'; name[i++] = 'm';
    for (; i < n + 2u; i++) name[i] = p[i - 2u];
    name[0] = (u8)(p[0] + 4u);
    return (u32)name;
}

/* in the task that talks to other players, and to our own database */
static void large_fetch(u32 server, u32 message)
{
    u32 source = R32(message + 44u), id = R32(message + 48u), size = 0, data = 0;
    u32 player = ((u32 (*)(u32, u32 *))REACH)(server, &source);
    if (player) {
        large.row = id;
        int r = ((int (*)(u32, u32, u32 *, u32 *))IMAGE)(player, id, &size, &data);
        large.row = 0;
        if (r && data && size <= 0x40000u) large.good = (u32)jpeg((const u8 *)data, size, large.at, JPEG_MOST * JPEG_MOST, &large.w, &large.h);
        drop(data);
        drop(player);
    }
}

/* after that, however it went */
static void large_end(void)
{
    large.row = 0;
    large.state = large.good ? 2u : 3u;
    large.good = 0;
}

/* in every picture with INFO of the loaded track: 1 = on its way, 2 = there, 0 = the small one has to do */
static u32 large_there(void)
{
    if (large.state != 1u && (!large.state || large.count != wanted.count)) {
        if (!wanted.id || (wanted.player & 255u) != R32(PLAYERNO) || (!large.at && !(large.at = (u16 *)keep(JPEG_MOST * JPEG_MOST * 2u)))) return 0;
        large.count = wanted.count;
        large.state = 1;
        if (!link_send(LARGER, 0, wanted.player, wanted.id)) large.state = 3;
    }
    return large.state == 3u ? 0 : large.count == wanted.count ? large.state : 1u;
}

/* it, or what is under it in the picture */
static void art_draw(art_t *a, u32 pic, u32 hide)
{
    a->drawn = 1;
    if (!a->there || hide) { rows(pic, a->x, a->y, a->x + a->w, a->y + a->h, 0); return; }
    const u16 *p = a->small;
    for (int y = a->y; y < a->y + a->h; y++) {
        volatile u32 *o = (volatile u32 *)(L + y * 800 + a->x);
        for (int x = 0; x < a->w; x += 2, p += 2) *o++ = p[0] | (u32)p[1] << 16;
    }
}

static void cover_paint(void)
{
    if (wanted.again) { wanted.again = 0; cover.id = ~wanted.id; }
    art_want(&cover, wanted.player, R32(LENMS) ? wanted.id : 0);
    if (!cover.drawn) art_draw(&cover, BLOB + V->pic, hidden);
}
