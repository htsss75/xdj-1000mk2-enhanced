/* ui.c -- our own playing screen and lists on the XDJ-1000MK2 (firmware 1.45).
 *
 * The firmware draws with command lists for the 2D engine. We see every list
 * just before it is sent. While the playing screen, BROWSE or TAG LIST is up:
 *  - lists that draw the firmware's own buttons and labels into the UI picture
 *    are not sent, so our picture stays (it sends 70 of them per picture, each
 *    a round trip to the 2D engine, though nothing has changed);
 *  - the list that puts the finished screen together is our clock: before it
 *    goes out we paint our background once, then only the values that changed;
 *  - the firmware's live waveform pictures are kept, moved and stretched into
 *    our boxes.
 *  - its messages ("SYNC ON") are kept too, over our overview;
 *  - a finger on one of our buttons is passed on to the original one;
 *  - the key can be another one than the track's, see shift.c;
 *  - a page of settings can take the place of all that is above the info row;
 *  - BROWSE and TAG LIST have a screen of their own, see lists.c, and a filter, see filter.c.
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
#define RAW(p) (((u32)(p) & 0x1FFFFFFFu) | 0xA0000000u)       /* past the cache: for what the 2D engine reads */
/* the firmware's variables are read at the addresses it uses itself, through the
 * cache: memory can be behind (the emulator has no cache and would not show it) */

#ifndef BLOB
#define BLOB 0x0A090000u
#endif
/* firmware 1.45 */
#define MODEW    0x13BCB740u        /* screen: 1 playing, 2 browse, 3 tag list, 4 info, 7 perform */
#define POPUP    0x0DA77D90u        /* 8 = a window such as MENU's is open; the firmware hides its waveform then */
#define KEYBOARD 0x0DA77DB0u        /* 1: SEARCH's is up, in BROWSE */
#define KEYS_TOP 320                /* the first row of it */
#define COLOUR   0x0DA77D98u        /* of the title bar, a choice kept on each stick: 0 none, 1 pink .. 8 purple */
#define UILAYER  0x0B613A00u        /* the firmware's UI picture, 800 px a row */
#define TITLE    0x0DA77E0Eu        /* UTF-16: what the header of the firmware's screen says */
#define TITLEICON 0x0DA77DF8u       /* what stands in front of it: 4 a note, 0x5E a tick, for a track in the tag list */
#define MESSAGE  0x0DA45848u        /* the number of what it has to say, 0 nothing; from 0x64 to 0xA4 in a blue box over any screen */
#define KEYTEXT  0x0DA78F1Au        /* the same, on the right in it */
#define BPM100   0x0D5B0E98u        /* the track's own BPM, x100; 0 none */
#define RANGE    0x0D5AEA84u        /* tempo range: 0 +-6, 1 +-10, 2 +-16, 3 WIDE */
#define TEMPO    0x0D5AEA80u        /* s16, the speed it runs at, 0.01 %: the tempo while FOLLOWS, else it can be -100 % in a playing player */
#define FOLLOWS  0x0D5AEA88u        /* 1: another player gives the tempo, by SYNC; or it did, and the slider has not come to that tempo yet */
#define SLIDER   0x0D5AEE84u        /* s32, where the tempo slider is, 0.01 %, also while FOLLOWS */
#define QUANTON  0x0C7A485Cu        /* the next four: 1 = on */
#define SLIPON   0x0D5AE8DCu
#define SYNCON   0x0D5AE918u        /* this one: 0 = off, 1, 6 or 7 = on */
#define MTON     0x0D5B0E64u
#define ACUEON   0x0D5B0E51u
#define LOOPON   0x0D5AE89Cu
#define BEATVALUE 0x0C7A48C8u       /* QUANTIZE goes by: 0 a beat, 1 half, 2 a quarter, 3 an eighth */
#define LOOPSIZE 0x0E341438u        /* of the loop, or of the one the player would set: see value() */
/* What the firmware's own screen is drawn from, words. Found with two linked players. (The audio side has a length, a
 * position and a BPM as well, but does not renew them for a track it still has in memory: they are then another track's) */
#define HOTLOAD  0x0E341394u        /* HOT CUE AUTO LOAD: 0 off, 1 as set in rekordbox, 2 on */
#define PLAYERNO 0x0E3413C0u
#define TRACKNO  0x0E3413C4u        /* 1.., 0xBBBBBBBB with no stick */
#define RANGENO  0x0E3413A8u        /* RANGE + 1 */
#define FADER    0x0E3413C8u        /* s32, the tempo it is set to: 0.01 %, 0.1 % in the WIDE range. While FOLLOWS a BPM, x10 */
#define PLAYBPM  0x0E3413CCu        /* as played, x10; 0xFFFFFFFF none */
#define POSMS    0x0E3413DCu        /* play position, ms */
#define LENMS    0x0E3413E0u        /* track length, ms */
#define BEAT     0x0E341400u        /* ours in the bar, 1..4 */
#define SINGLE   0x0C7A48C4u
#define ISMASTER 0x0E341404u        /* 1: this player is the tempo master, or in step with the one that is (MASTER) */
#define MASTER   0x0E341408u        /* another one is: 1..4 a player, 5 the mixer, 6 rekordbox; 0 none */
#define MBEAT    0x0E34140Cu        /* its beat in the bar */
#define COUNT    0x0E341424u        /* beats to the next memory point, or to the needle; -1 none */
#define MCOUNTOF 0x0E341428u        /* the player the next one is about */
#define MCOUNT   0x0E34142Cu        /* the same for the master */
#define NEEDLED  0x0E341430u        /* 1: COUNT is to the place touched on the overview */
#define REMAINS  0x0E3413A4u        /* 1: the time left is shown, 0: the time played */
#define GRIDON   0x0E34143Cu        /* 1: the rotary selector moves the beat grid, 0: it zooms */

#define LOADER   0x094537ECu        /* reads the analysis files: (base, id, {file, extension, 0}[n], n, who) */
#define CLOSE    0x093847DEu        /* (file, who) */
#define GIVEBACK 0x09454AF4u        /* (base, list, n, who): closes the files of the list that are open, and gives the loader's lock back */
#define INMEMORY 0x0944ED94u        /* (base, id) -> the track's analysis if it is in memory, or 0 */
#define LEAVES   0x0944C3DAu        /* where a loader call that ui_load() takes returns to: the only one of these whose caller leaves at an error */
#define EXTNAME  0xA80D2810u        /* its own "EXT" string */

/* what its interrupt does when the 2D engine has finished a list */
#define TARGET   0x09611228u        /* () -> the picture last drawn into */
#define IDLE     0x09610CD8u        /* (picture): no longer being drawn into */
#define SIGNAL   0x0958951Cu        /* (event, bits) */
#define FINISHED 0x13BE5404u        /* the event the drawing code waits for */

#define NOP 0x08000000u
#define MAXF 32

typedef struct { u32 pic, fields, nf, lamps, nlamps, hits, nhits; s16 over[4]; } view_t;
typedef struct {
    u32 magic, size;
    view_t view[2];                 /* the playing screen, the lists */
    u32 fonts, nfonts;
    s16 wave[4];
    u32 look, page;
    s16 mate[4];
    u32 info, cards, pads[3], tones, letters, lists, filter, filters, menu;
    s16 drop[4];                    /* where that menu hangs */
    u32 tabs[2];                    /* SHORTCUT's other two; the first is page */
    u32 titles;                     /* the second font's letters beyond ASCII, as letters_t's head */
} blob_t;
typedef struct { u8 src, font, align, pad; s16 x, y, x0, y0, x1, y1; u16 col, back; } field_t;
typedef struct { u16 bits; u8 w, h; s8 dx, dy; u16 adv; } glyph_t;            /* adv in 1/64 px, as all that has to do with where letters stand */
#define ADDED 0x8000u               /* in adv: an accent only, the plain letter is drawn as well, */
#define ONCE  0x4000u               /* and one shape, for whole pixels. See design.py */
#define ADV(g) ((int)((g)->adv & 0x3FFFu))
typedef struct { u16 which, x, y, w, h, n; u32 lit; } lamp_t;                /* n: how many colours */
typedef struct { u16 band[8], beat, bar, looped, over[3], step[5], on; u16 weight[2][3], colour[3], rows, most, head;
               u16 stored, cue, memory[9], its, ours, pad2; u8 shape[10][169]; } look_t;
typedef struct { s16 area[4], box[4], x, y; u16 wide; u8 kind, byte, mask, pad[3]; } hit_t;
typedef struct { u8 setting, value, upto, under; u16 x, y, w, h; } choice_t;     /* upto: lit for higher values too; under: which lit[] */
typedef struct { u32 pic, hits; u16 rows, n, nhits, top; u16 lit[4][64]; choice_t choice[]; } page_t;      /* lit: dark theme, light theme */
typedef struct { u16 n, npairs; u32 pairs; glyph_t head[128]; u8 plain[128]; u16 table[][2]; } letters_t;     /* see marks.py */
#define B ((const blob_t *)BLOB)
static u32 up;                      /* the screen that is painted: 0 the playing one, 1 the lists */
#define V (&B->view[up])

/* The light theme. Each picture has its colours twice, and so have lamps, values (all of them for one theme, then for the other)
 * and lists. What the waveforms are drawn on is dark in both */
typedef struct { u16 body, ink, panel, button, line, dim, frame, orange, nothing, pad; } tones_t;
static u32 light;                   /* 1: that theme is what is painted, see page.c */
#define T ((const tones_t *)(BLOB + B->tones) + light)

/* 1: the screen is ours. Every other number: the original's. STARTING until the start-up picture is over; ASIDE until the
 * player is switched off, see asleep() in panel.c; 0 for a test */
#define STARTING 2u
#define ASIDE    3u
u32 ui_on = STARTING;
/* 0 frames, 1 full paints, 2 stock lists not sent, 3 pictures moved, 4 texts off, 5 fields, 6 tracks loaded,
 * 7 waveform columns drawn, 8 whole waveforms drawn, 9 stock waveforms saved */
u32 ui_count[10];
#include "rescue.c"
static u32 painted, last[MAXF], shown[2];  /* shown: one bit per lit lamp */
#define SHOWN(i) (shown[(i) >> 5] >> ((i) & 31u) & 1u)
#define MAXL 64u
static u32 over_shown;              /* the track whose overview is on the picture */
static u32 settled;                 /* until this picture the header's texts may still change */
#define SETTLE 60u
#define TITLE_X 126                 /* a column of the title's box, see design.py */
static u16 *const L = (u16 *)(UILAYER | 0xA0000000u);
#define PADS 3u
#define FILTER 8u
#define ARE_PADS(page) ((page) - PADS < 3u)
u32 ui_page;                        /* 1: the page of settings is up, see page.c; 2: that about the other players, see cards.c; 3..5: the pads, see pads.c; 8: TRACK FILTER, see filter.c */
static u32 page_want, page_ask;     /* what a finger asked for: the page to be up, 0 = none; a setting, 0x10000 | which << 8 | value */
static u32 pads, pads_last = PADS, jumps_last = PADS + 1u;          /* the pads are up (3..5), or will be when the page over them closes; which was the last; and with jumps */
static u32 menu_want, menu_up;      /* the menu under the three lines is to be there, and is, see menu.c */
static u32 hidden, hid;             /* the title and the cover are not to be seen, are not seen */
static u32 ending;                  /* 1: 30 s or less are left; 2: the same, and the bar under the overview is dark for the moment */
static u32 choosing(void);          /* a loop's length is being chosen with the rotary selector, see panel.c */
static u32 link_player(void);       /* the other player the track is on, 0 = it is on this one */

/* the firmware's screen that is to be ours: 0 none, 1 the playing one, 2 a list, or INFO of the loaded track */
static inline __attribute__((always_inline)) u32 screen_now(void)
{
    u32 m = R32(MODEW);
    if (ui_on != 1 || B->magic != 0x31304B44u) return 0;
    if (R8(POPUP) & 8u) return m - 1u < 3u ? 2u : 0;        /* a window over a list. That over the playing screen has the tracks loaded before: a list too */
    return m == 1u ? 1u : m - 2u < 3u ? 2u : 0;
}
static u32 screen(void) { return screen_now(); }
static int typing(void) { return R32(KEYBOARD) == 1u && R32(MODEW) == 2u; }        /* SEARCH: the keyboard is the firmware's, what is above it ours */
static int active(void) { return screen() == 1u; }
static int passing(void);           /* the playing screen is only on the way from a list to INFO, or back */

/* ------------------------------------------------------------- painting -- */
/* a part of a packed picture. map: other colours for its greys (red as much as blue), by their green in the dark theme, or 0 */
static void moved(u32 pic, int x0, int y0, int x1, int y1, const u16 *map, int down)      /* down: this many rows lower than it is in the picture */
{
    const u16 *dark = (const u16 *)(pic + R32(pic)), *colour = dark + (light << 8);
    for (int y = y0; y < y1; y++) {
        const u8 *r = (const u8 *)(pic + R32(pic + 4u + 4u * (u32)(y - down)));
        u16 *row = L + y * 800;
        for (int x = 0; x < x1; r += 2) {
            int e = x + r[0], a = x > x0 ? x : x0, b = e < x1 ? e : x1;
            u32 c = colour[r[1]], g = dark[r[1]];
            if (map && g >> 11 == (g & 31u)) c = map[g >> 5 & 63u];
            if (a < b && a & 1) row[a++] = (u16)c;
            for (c |= c << 16; a + 1 < b; a += 2) *(volatile u32 *)(row + a) = c;      /* two at a time: past the cache each write counts */
            if (a < b) row[a] = (u16)c;
            x = e;
        }
    }
}
static void rows(u32 pic, int x0, int y0, int x1, int y1, const u16 *map) { moved(pic, x0, y0, x1, y1, map, 0); }
#define ICON_W 54                   /* the stick at the top left, */
#define ICON_H 53
#define NUMBERED 14                 /* the square in its corner, */
#define ICON_BLUE 10u               /* and how green its blue is, see design.py */
static u32 tinted;                  /* the colour it has, see lists.c; 0: that of the picture, perhaps not everywhere */
static void picture(int x0, int y0, int x1, int y1)
{
    if (x0 < ICON_W && y0 < ICON_H) tinted = 0;
    rows(BLOB + V->pic, x0, y0, x1, y1, 0);
}

static void fill(int x0, int y0, int x1, int y1, u32 c)
{
    for (int y = y0; y < y1; y++) {
        u16 *row = L + y * 800;
        int x = x0;
        if (x < x1 && x & 1) row[x++] = (u16)c;
        for (; x + 1 < x1; x += 2) *(volatile u32 *)(row + x) = c | c << 16;
        if (x < x1) row[x] = (u16)c;
    }
}

/* the display shows nothing of ours where this magenta is: colours that come with a track go one step beside it */
static u32 opaque(u32 c) { return c == 0xF81Fu ? 0xF83Fu : c; }

static u16 mix(u16 bg, u16 fg, u32 a)       /* a 0..15 */
{
    if (a == 15) return fg;
    u32 b = (bg | (u32)bg << 16) & 0x07E0F81Fu, f = (fg | (u32)fg << 16) & 0x07E0F81Fu;
    a = (a * 32u + 7u) / 15u;
    b = (b + (((f - b) * a) >> 5)) & 0x07E0F81Fu;
    return (u16)(b | b >> 16);
}

static const look_t *look(void) { return (const look_t *)(BLOB + B->look); }
static u32 font(int i) { return BLOB + B->fonts + (u32)i * (8u + 96u * 8u); }
static const letters_t *beyond(void) { return (const letters_t *)(BLOB + B->letters); }
static const glyph_t *glyph(u32 f, u8 c)
{
    if (c > 127u) {                 /* beyond ASCII: the first two fonts have shapes for them, the others show a plain letter */
        if (f == font(0)) return &beyond()->head[c - 128u];
        if (f == font(1)) return (const glyph_t *)(BLOB + B->titles) + (c - 128u);
        c = beyond()->plain[c - 128u];
    }
    return (const glyph_t *)(f + 8u + (u32)((c < 32 ? '?' : c) - 32) * 8u);
}

/* Fonts for words have a table of how much closer or wider two letters stand than others: {how many columns, the row
 * of each first letter, the column of each second one, values}; and every shape four times, a quarter of a pixel further right each.
 * Without that each gap was a whole number of pixels, so words looked torn */
static int step(u32 f, const char *s)       /* from this letter to the next */
{
    u32 a = (u8)s[0], b = (u8)s[1], t = R32(f + 4u);
    int w = ADV(glyph(f, (u8)a));
    if (!t || !b) return w;
    if (a > 127u) a = beyond()->plain[a - 128u];
    if (b > 127u) b = beyond()->plain[b - 128u];
    if (a - 32u > 95u || b - 32u > 95u) return w;
    const u8 *k = (const u8 *)(BLOB + t);
    return w + (s8)k[196u + k[4u + a - 32u] * R32(k) + k[100u + b - 32u]];
}

/* --------------------------------------------------------------- values -- */
#include "key.c"
enum { OWN_KEY, OWN_WAVE, OWN_PHASE, OWN_VINYL, OWN_TIMES, OWN_ARTISTS, OWN_THEME };
static u32 own(u32 which);          /* settings of ours, see page.c: how the key is written, the waveform's colours, how the other player is shown, the instant release, two more columns in lists */
/* a mixer or rekordbox is the tempo master: the player it counts for, which then stands after "Bars" */
static u32 counts_for(void) { u32 n = R32(MASTER) >= 5u ? R32(MCOUNTOF) : 0; return n < 10u ? n : 0; }
static struct { u32 who, known; int ms; } partner;     /* see mate.c. Whose waveform or beats are seen, 0: nobody's; our beat so much after its beat, known for so many pictures */
static char *two(char *o, u32 v) { *o++ = (char)('0' + v / 10u % 10u); *o++ = (char)('0' + v % 10u); return o; }
static char *num(char *o, u32 v) { if (v > 9u) o = num(o, v / 10u); *o++ = (char)('0' + v % 10u); return o; }
static char *minsec(char *o, u32 ms)
{
    u32 s = ms / 1000u, m = s / 60u;
    o = two(o, m > 99u ? 99u : m); *o++ = ':';
    return two(o, s % 60u);
}

/* the firmware's text in our letters: ASCII, and from 128 on some more. One we have not is '?', and some are left out */
static char *letters(const volatile u16 *from, int most, char *o)
{
    const letters_t *t = beyond();
    char *start = o;
    for (int i = 0; i < most; i++) {
        u32 c = from[i];
        if (!c) break;
        if (c >= 0x300u && c < 0x370u) {            /* an accent for the letter before it */
            const u8 *p = (const u8 *)(BLOB + t->pairs);
            for (u32 k = 0; o > start && k < t->npairs; k++, p += 4)
                if (R16(p) == c && p[2] == (u8)o[-1]) { o[-1] = (char)p[3]; break; }
            continue;
        }
        if (c == '`') c = '\'';
        else if (c > 126u) {
            u32 a = 0, b = t->n;
            while (a < b) { u32 m = (a + b) >> 1; if (t->table[m][0] < c) a = m + 1u; else b = m; }
            c = a < t->n && t->table[a][0] == c ? t->table[a][1] : '?';
            if (!c) continue;
        } else if (c < 32u) c = '?';
        *o++ = (char)c;
    }
    return o;
}

typedef struct { u32 len, clock, follows; int tempo; } now_t;        /* clock: the time that is shown */

/* the bar counters' colours, as on the original: red for the last four bars */
#define SOON  0xE9C6u
#define GREEN 0x07E0u
#define ORANGE 0xF425u               /* design.py's */
static u16 tone(int src, u16 col)
{
    if (src == 18) return shifted() ? T->orange : col;
    if (src == 23) return shifted() ? ORANGE : col;
    if (src == 2 || src == 3) return ending ? SOON : col;
    if (src == 22) return partner.ms < 6 && partner.ms > -6 ? GREEN : col;
    if (src == 21) return R32(FOLLOWS) ? T->orange : col;
    if (src == 13) return R8(LOOPON) == 1 ? col : choosing() ? T->ink : look()->beat;         /* no loop running: its length in grey */
    if (src == 20) return R8(QUANTON) == 1 ? look()->on : col;
    if (src == 14 || src == 16) return R32(COUNT) <= 16u ? SOON : R32(NEEDLED) == 1 ? GREEN : col;
    if (src == 15 || src == 17) return R32(MCOUNT) <= 16u ? SOON : R32(MASTER) >= 5u ? 0xFFFFu : col;
    return col;
}

/* changes when the text would; never 0. Much cheaper than the text */
static u32 key(int src, const now_t *n)
{
    u32 v = 0, ok = n->len != 0;
    switch (src) {
    case 1:
        for (u32 i = 0, c; !hidden && i < 90u && (c = R16(TITLE + 2u * i)); i++) v = v * 33u ^ c;
        break;
    case 2: v = ok ? n->clock / 1000u << 1 | (ending != 0) : 0x7FFFFFu; break;
    case 3: v = ok ? n->clock << 1 | (ending != 0) : 0x7FFFFFu; break;
    case 4: v = n->len; break;
    case 5: case 6: v = ok << 16 | (R32(BPM100) & 0xFFFFu); break;
    case 7: v = (u32)(n->tempo & 0xFFFF) << 2 | (R8(RANGE) & 3u); break;
    case 9: v = R32(PLAYERNO); break;
    case 19: v = link_player() << 16 | (R32(PLAYERNO) & 0xFFFFu); break;
    case 10: v = R32(TRACKNO) & 0xFFFFu; break;
    case 11: case 12: v = ok << 16 | (R32(PLAYBPM) & 0xFFFFu); break;
    case 13: v = choosing(); v = v ? v << 8 | 2u | R8(LOOPON) : R32(LOOPSIZE) << 8 | R8(LOOPON); break;
    case 14: v = R32(COUNT) << 1 | (R32(NEEDLED) == 1); break;
    case 15: v = R32(MCOUNT) << 1 | (R32(MASTER) >= 5u); break;
    case 16: v = tone(src, 0); break;
    case 17: v = tone(src, 0) | counts_for() << 16; break;
    case 18:
        v = own(OWN_KEY) | (u32)(shifted() + 16) << 2;
        for (u32 i = 0, c; i < 11u && (c = R16(KEYTEXT + 2u * i)); i++) v = v * 33u ^ c;
        break;
    case 23: v = shift.open ? (u32)(shifted() + 16) : 0; break;
    case 20: v = R32(BEATVALUE) << 1 | (R8(QUANTON) == 1); break;
    case 22: v = partner.known > 8u ? 1u << 16 | (partner.ms & 0xFFFF) : 0; break;
    case 21: v = n->follows ? 1u << 18 | (R32(SLIDER) & 0xFFFFu) << 2 | (R8(RANGE) & 3u) : 0; break;
    }
    return v << 1 | 1u;
}

/* two decimals, one in the WIDE range, like the firmware */
static char *percent(char *o, int v)
{
    if (v) *o++ = v < 0 ? '-' : '+';
    if (v < 0) v = -v;
    o = num(o, (u32)v / 100u); *o++ = '.'; *o++ = (char)('0' + v / 10 % 10);
    if ((R8(RANGE) & 3u) != 3u) *o++ = (char)('0' + v % 10);
    return o;
}

static void value(int src, const now_t *n, char *o)
{
    u32 ok = n->len != 0, bpm = src >= 11 ? R32(PLAYBPM) : R32(BPM100), no = R32(TRACKNO);
    if (src < 11) bpm = (bpm + 5u) / 10u;
    int beats = ok && bpm < 6000u && (bpm || src >= 11);
    switch (src) {
    case 1: if (!hidden) o = letters((const volatile u16 *)TITLE, 90, o); break;
    case 2: if (ok) o = minsec(o, n->clock); else { *o++ = '-'; *o++ = '-'; *o++ = ':'; *o++ = '-'; *o++ = '-'; } break;
    case 3: if (ok) { *o++ = '.'; *o++ = (char)('0' + n->clock / 100u % 10u); o = two(o, n->clock % 100u); } break;
    case 4: if (ok) o = minsec(o, n->len); break;
    case 5: case 11:
        if (beats) o = num(o, bpm / 10u);
        else if (src == 11) { *o++ = '-'; *o++ = '-'; *o++ = '-'; }
        break;
    case 6: case 12: if (beats) { *o++ = '.'; *o++ = (char)('0' + bpm % 10u); } break;
    case 7: o = percent(o, n->tempo); break;
    case 10: if (no - 1u < 9999u) o = no > 99u ? num(o, no) : two(o, no); else { *o++ = '-'; *o++ = '-'; } break;
    case 13: {                          /* its number for a length in beats; never seen: 2, 3, 9 and 11 */
        static const char size[22][5] = {"--", "--", "--", "--", "1/64", "1/32", "1/16", "1/8", "1/4", "--", "1/2", "--",
                                         "1", "2", "4", "8", "16", "32", "64", "128", "256", "512"};
        u32 i = choosing();
        if (!i) i = R32(LOOPSIZE);
        for (const char *r = size[i < 22u ? i : 0]; *r; ) *o++ = *r++;
        break;
    }
    case 9: case 19:                    /* 19: the player whose stick the track is on; rekordbox has numbers from 17 on, not shown */
        no = src == 19 ? link_player() : 0;
        if (no > 9u) break;
        if (!no) no = R32(PLAYERNO);
        *o++ = no - 1u < 9u ? (char)('0' + no) : '-';
        break;
    case 14: case 15: {                 /* bars.beats, a full bar being beat 4 of the one before */
        u32 v = R32(src == 14 ? COUNT : MCOUNT);
        if (v == 0xFFFFFFFFu) { *o++ = '-'; *o++ = '-'; *o++ = '.'; *o++ = '-'; break; }
        u32 beat = v & 3u;
        if (v && !beat) { beat = 4; v -= 4u; }
        o = two(o, v >> 2); *o++ = '.'; *o++ = (char)('0' + beat);
        break;
    }
    case 16: case 17:
        *o++ = 'B'; *o++ = 'a'; *o++ = 'r'; *o++ = 's';
        if (src == 17) { u32 p = counts_for(); if (p) { *o++ = ' '; *o++ = 'P'; *o++ = (char)('0' + p); } }
        break;
    case 18: o = key_text((const volatile u16 *)KEYTEXT, o, own(OWN_KEY), shifted()); break;
    case 23: if (shift.open) o = semitones(o, shifted()); break;
    case 20: {
        static const char part[4][4] = {"1", "1/2", "1/4", "1/8"};
        for (const char *r = part[R32(BEATVALUE) & 3u]; *r; ) *o++ = *r++;
        break;
    }
    case 21:                            /* above the tempo: its name, or where the slider is while the tempo is not the slider's */
        for (const char *r = n->follows ? "SLIDER " : "TEMPO"; *r; ) *o++ = *r++;
        if (n->follows) o = percent(o, (s16)R32(SLIDER));
        break;
    case 22:                            /* our beat against the other player's */
        if (partner.known <= 8u) break;
        o = num(o, (u32)(partner.ms < 0 ? -partner.ms : partner.ms));
        for (const char *r = !partner.ms ? " ms" : partner.ms < 0 ? " ms EARLY" : " ms LATE"; *r; ) *o++ = *r++;
        break;
    }
    *o = 0;
}

/* The text is put together one row at a time in the cache, coverage only, and
 * goes out as finished pixels: nothing is read back from the picture, and no
 * pixel is written twice. The box is one colour and starts and ends on an even
 * column (design.py sees to that) */
#define MOST_LETTERS 160u          /* accents count */
static void field(const field_t *d, char *s)
{
    static u32 line[800 / 4];
    static struct { const u8 *bits; s16 at, y; u8 w, h; } put[MOST_LETTERS];
    u8 *a = (u8 *)line;
    u16 ink[16];
    u32 f = font(d->font), words = R32(f + 4u), n = 0;
    int w = 0, k, room = (d->x1 - d->x) * 64, wide = d->x1 - d->x0;
    for (k = 0; s[k]; k++) w += step(f, s + k);
    if ((d->src == 1 || d->src == 41 || d->src == 42) && w > room) {     /* a long title or artist: cut, with three dots */
        int e = glyph(f, 127)->adv;
        for (w = 0, k = 0; w + ADV(glyph(f, (u8)s[k])) + e <= room; k++) w += step(f, s + k);
        s[k] = 127; s[k + 1] = 0;
    }
    int x = (d->x - d->x0) * 64 + (d->align == 0 ? d->pad : d->align == 1 ? -(w / 2) : -w);
    for (; *s && n + 2u <= MOST_LETTERS; x += step(f, s), s++) {
        for (u32 c = (u8)*s; c; ) {
            const glyph_t *g = glyph(f, (u8)c);
            int q = words && !(g->adv & ONCE) ? (x + 8) >> 4 : (x + 32) >> 6 << 2, at = (q >> 2) + g->dx;      /* in quarters */
            c = g->adv & ADDED ? beyond()->plain[c - 128u] : 0;
            if (!g->w || at >= wide || at + g->w <= 0) continue;
            put[n].bits = (const u8 *)(BLOB + R32(f) + g->bits * 4u + (u32)(q & 3) * ((g->w * g->h + 7u) >> 3 << 2));
            put[n].at = (s16)at; put[n].y = (s16)(d->y + g->dy); put[n].w = g->w; put[n++].h = g->h;
        }
    }
    u16 col = tone(d->src, d->col);
    for (k = 0; k < 16; k++) ink[k] = mix(d->back, col, (u32)k);
    for (int y = d->y0; y < d->y1; y++) {
        for (k = 0; k < (wide + 3) >> 2; k++) line[k] = 0;
        for (u32 c = 0; c < n; c++) {
            int j = y - put[c].y, at = put[c].at;
            if ((unsigned)j >= put[c].h) continue;
            const u8 *bits = put[c].bits;
            u32 p = (u32)(j * put[c].w);
            for (int i = 0; i < put[c].w; i++, p++, at++) {
                u8 v = p & 1u ? bits[p >> 1] >> 4 : bits[p >> 1] & 15u;
                if (v && (unsigned)at < (unsigned)wide && v > a[at]) a[at] = v;
            }
        }
        volatile u32 *o = (volatile u32 *)(L + y * 800 + d->x0);
        for (k = 0; k < wide; k += 2) *o++ = ink[a[k]] | (u32)ink[a[k + 1]] << 16;
    }
}

/* its picture is packed: its colours for each theme, then {so many pixels, colour}, row after row */
static void stamp_lamp(const lamp_t *l, u32 down)
{
    const u16 *colour = (const u16 *)(BLOB + l->lit);
    const u8 *p = (const u8 *)(colour + 2u * l->n);
    u32 n = 0, c = 0;
    if (light) colour += l->n;
    for (u32 y = l->y + down; y < l->y + down + l->h; y++)
        for (u32 x = l->x; x < (u32)l->x + l->w; x++) {
            if (!n) { n = p[0]; c = colour[p[1]]; p += 2; }
            n--;
            L[y * 800u + x] = (u16)c;
        }
}

static int info_open(void), card_open(void);        /* lists.c */
static u32 filter_button(void);     /* filter.c */
static u32 lit(u32 which)
{
    static const u32 at[] = {QUANTON, SLIPON, SYNCON, MTON, ACUEON, LOOPON};
    if (which == 75u) return R32(SINGLE) == 1u;             /* PLAY MODE: after this track it stops, as the original says too */
    if (which > 70u) return (R8(RANGE) & 3u) == which - 71u;            /* 71..74 the tempo range */
    if (which == 7u) return R32(ISMASTER) == 1 && !R32(MASTER);
    if (which < 8u) return which == 3u ? R8(SYNCON) != 0 : R8(at[which - 1u]) == 1;
    if (which < 10u) return R32(HOTLOAD) == which - 7u;                 /* 8 as set in rekordbox, 9 on */
    if (which < 16u) return R32(MASTER) == which - 9u;                  /* 10..15 who the master is */
    if (which < 20u) return R32(MBEAT) == which - 15u && R32(MASTER);   /* 16..19 its beat */
    if (which == 20u) return R32(BEAT) == 1;                            /* 20..23 ours; from the second on, */
    if (which < 24u) return R32(BEAT) == which - 19u && R32(ISMASTER) != 1;
    if (which < 27u) return R32(BEAT) == which - 22u && R32(ISMASTER) == 1;                 /* 24..26 another colour as the master, or with it */
    if (which == 29u) return link_player() != 0;
    if (which == 30u) return R32(REMAINS) != 1;
    if (which == 31u) return hidden;
    if (which == 44u) return pads != 0;                                 /* PERFORM */
    if (which == 45u) return choosing() != 0;
    if (which == 46u) return R16(TITLEICON) == 0x5Eu;                   /* in the tag list */
    if (which == 49u) return (u32)(info_open() || card_open());
    if (which > 49u) return filter_button() == which - 49u;             /* 50 TRACK FILTER can be used, 51 is on */
    if (which > 46u) return R32(MODEW) == which - 45u;                  /* 47 BROWSE, 48 TAG LIST */
    if (which > 35u) return shift.open && (which == 36u || shift.can == which - 37u);                /* 36 the row of buttons, 37..39 KEY SYNC */
    if (which > 31u) return partner.who == which - 31u && R32(MASTER) != partner.who;            /* 32..35: as the master there is a lamp for it already */
    return which == 27u ? R32(GRIDON) == 1 : R16(KEYTEXT) != 0;         /* 28: the line in front of the key */
}

static const field_t *fields_at(u32 at, u32 n) { return (const field_t *)(BLOB + at) + light * n; }      /* n values, as they are in this theme */

/* what is painted over: its values have to be painted again */
static void refresh(int x0, int y0, int x1, int y1)
{
    const field_t *d = (const field_t *)(BLOB + V->fields);
    for (u32 i = 0; i < V->nf && i < MAXF; i++, d++) if (d->x0 < x1 && d->x1 > x0 && d->y0 < y1 && d->y1 > y0) last[i] = 0;
}

static u32 tab;                     /* of SHORTCUT, 0..2 */
static const page_t *sheet(u32 page) { return (const page_t *)(BLOB + (page == FILTER ? B->filter : page >= PADS ? B->pads[page - PADS] : page == 2u ? B->info : tab ? B->tabs[tab - 1u] : B->page)); }

/* a page covers these rows. Noted once a picture: what is asked for every value and lamp has to be quick */
static int under, below;
static u32 shown_keys;              /* the keyboard is under what is painted */
static int hangs(int x0, int y0, int x1, int y1)    /* the menu is over it */
{
    const s16 *m = B->drop;
    return menu_up && x1 > m[0] && y1 > m[1] && y0 < m[3] && x0 < m[2];
}
static void menu_mend(int x0, int y0, int x1, int y1);       /* that has been painted: the menu again */
static int covered(int y) { return (y >= under && y < below) || (shown_keys && y >= KEYS_TOP); }

/* the lamps there are painted again when they are looked at next */
static void unlit(int x0, int y0, int x1, int y1)
{
    const lamp_t *l = (const lamp_t *)(BLOB + V->lamps);
    for (u32 i = 0; i < V->nlamps && i < MAXL; i++, l++) if (l->x < x1 && l->x + l->w > x0 && l->y < y1 && l->y + l->h > y0) shown[i >> 5] &= ~(1u << (i & 31u));
}

static void lamps(void)
{
    const lamp_t *l = (const lamp_t *)(BLOB + V->lamps);
    u32 n = V->nlamps < MAXL ? V->nlamps : MAXL, on[2] = {0, 0}, change[2];
    under = ui_page ? sheet(ui_page)->top : 0;
    below = ui_page ? sheet(ui_page)->rows : 0;
    for (u32 i = 0; i < n; i++) if (!covered(l[i].y)) on[i >> 5] |= lit(l[i].which) << (i & 31u);
    for (int k = 0; k < 2; k++) { change[k] = on[k] ^ shown[k]; shown[k] = on[k]; }
    if (!(change[0] | change[1])) return;
    for (u32 i = 0; i < n; i++, l++)    /* those that go out first: another may light up in the same place */
        if (change[i >> 5] & ~on[i >> 5] & 1u << (i & 31u)) {
            picture(l->x, l->y, l->x + l->w, l->y + l->h);
            refresh(l->x, l->y, l->x + l->w, l->y + l->h);
            menu_mend(l->x, l->y, l->x + l->w, l->y + l->h);
        }
    l -= n;
    for (u32 i = 0; i < n; i++, l++) {
        if (!(change[i >> 5] & on[i >> 5] & 1u << (i & 31u))) continue;
        refresh(l->x, l->y, l->x + l->w, l->y + l->h);
        stamp_lamp(l, 0);
        menu_mend(l->x, l->y, l->x + l->w, l->y + l->h);
    }
}

#include "wave.c"
#include "heap.c"
#include "sound.c"
#include "over.c"
#include "jpeg.c"
#include "cover.c"
#include "touch.c"
#include "cards.c"
#include "shift.c"
#include "pads.c"
#include "lists.c"
#include "why.c"
#include "page.c"
#include "drive.c"
#include "menu.c"
#include "filter.c"
#include "panel.c"

/* 0.01 %. FADER is a picture behind FOLLOWS, so for one more picture after it, it may still be a BPM */
static int tempo(void)
{
    static u32 was;
    u32 follows = R32(FOLLOWS), either = follows | was;
    was = follows;
    if (either) return (s16)R16(TEMPO);
    return (int)R32(FADER) * (R32(RANGENO) == 4u ? 10 : 1);
}

static u32 moves;                   /* the track does */

/* the original's warning: from 30 s before the end the bar under the overview flashes, while the track plays */
#define WARNING 30000u
static u32 near_end(u32 len, u32 pos)
{
    static u32 was, moved;
    if (pos != was) { was = pos; moved = ui_count[0]; }
    moves = ui_count[0] - moved < 12u;
    u32 left = len > pos ? len - pos : 0;
    if (!len || left > WARNING) return 0;
    return moves && left >> 8 & 1u ? 2 : 1;
}

static void paint(u32 view)          /* the playing screen or the lists: 0, 1 */
{
    char s[96];
    now_t n;
    u32 pos = R32(POSMS);
    n.len = R32(LENMS);
    if (n.len > 100u * 60000u) n.len = 0;
    n.clock = R32(REMAINS) != 1 ? pos : n.len > pos ? n.len - pos : 0;
    n.tempo = tempo();
    n.follows = R32(FOLLOWS);
    ending = near_end(n.len, pos);
    mate_frame(moves, n.tempo);
    shift_frame();
    light = own(OWN_THEME);
    u32 keys = view && typing(), what = view + 1u + 2u * keys + 4u * light;
    if (painted != what) {
        if ((painted ^ what) != 4u) page_want = view ? 0 : pads;        /* only another theme: the page it was chosen on stays */
        menu_want = menu_up = 0;
        up = view;
        shown_keys = keys;
        picture(0, 0, 800, keys ? KEYS_TOP : 480);
        ui_page = 0;                        /* the pads come over it, below */
        for (int i = 0; i < MAXF; i++) last[i] = 0;
        shown[0] = shown[1] = 0;
        over_shown = 0; over.told = 0;
        over.serial = 0;                    /* its marks are in other columns */
        stem = 0xFFFF;
        glowing = 0;
        stale = held;                       /* a button of the other screen */
        lists_renew();
        cover.drawn = !cover.there;
        settled = ui_count[0] + SETTLE;     /* for some pictures the texts are still those of the other screen */
        painted = what;
        ui_count[1]++;
    }
    unglow();
    u32 turned = page_turn();
    menu_close(turned);
    if (view) filter_look();
    if (hid != hidden) { hid = hidden; cover.drawn = 0; refresh(TITLE_X, 0, TITLE_X + 2, 30); }
    lamps();                                /* before the values: some stand on a lamp */
    int now = (int)(settled - ui_count[0]) > 0;
    const field_t *d = fields_at(V->fields, V->nf);
    for (u32 i = 0; i < V->nf && i < MAXF; i++, d++) {
        if (covered(d->y0)) continue;
        /* often enough: title and key 4 times a second, the milliseconds 30 times */
        if (last[i] && (d->src == 1 || d->src == 18 ? !now && ui_count[0] & 15u : d->src == 3 ? ui_count[0] & 1u : 0)) continue;
        u32 h = key(d->src, &n);
        if (h == last[i]) continue;
        last[i] = h;
        value(d->src, &n, s);
        field(d, s);
        ui_count[5]++;
    }
    glow();
    if (ui_page == 2u) cards_paint(turned);
    else if (ui_page == 1u) page_paint();
    else if (ui_page == FILTER) filter_paint(turned);
    else if (view) { if (!menu_up) lists_paint(); }
    else {
        if (ui_page) pads_paint(turned);
        cover_paint(); stem_paint();
    }
    if (!ui_page || ARE_PADS(ui_page)) tint_icon();
    if (!keys) over_paint();
    menu_paint();
}

/* ------------------------------------------------------- command lists -- */
static int overview(volatile u32 *q)    /* waveform, bar, playhead, minutes, cues */
{
    u32 size = q[2];
    int x0 = (s16)(q[4] >> 16), y0 = (s16)q[4], x1 = (s16)(q[6] >> 16), y1 = (s16)q[6];
    return (size == 0x01F80022u || size == 0x02000005u || size == 0x0008002Bu || size == 0x01F40006u ||
            size == 0x0210003Cu) && x0 >= 100 && x1 < 640 && y0 >= 380 && y1 < 450;
}

/* the blue box of a message: as large as its text, always around the same place. It stays until it is touched, most only for
 * some 4 s, and takes that touch: so it has to be seen. We leave it as it is, in the language that is set */
static int boxed(volatile u32 *q)
{
    u32 a = q[4], b = q[6];
    return (a >> 16) + (b >> 16) - 796u < 3u && (a & 0xFFFFu) + (b & 0xFFFFu) - 414u < 3u && a >> 16;
}

/* a live picture the firmware lays over the screen: into our boxes */
static void live(volatile u32 *q)
{
    u32 size = q[2];
    int x0 = (s16)(q[4] >> 16), y0 = (s16)q[4], x1 = (s16)(q[6] >> 16), y1 = (s16)q[6];
    int sx, sy, fx, fy;                 /* corner of the firmware's box; ours / its size, Q20, rounded up */
    const s16 *b;
#define FIT(sw, sh) (fx = ((b[2] - b[0]) * (1 << 20) + sw - 1) / sw, fy = ((b[3] - b[1]) * (1 << 20) + sh - 1) / sh)
    if (size == 0x0210002Bu && x0 == 108 && y0 == 380) {    /* a message: same size, middle of the overview */
        u32 l = (u32)MSG_X, t = (u32)(V->over[1] + 14), r = l + (u32)MSG_W - 1u, e = t + (u32)MSG_W * 43u / 528u - 1u;
        ui_count[3]++;
        over.said = why();
        if (over.said > 1u) { for (u32 k = 0; k < 8u; k++) q[k] = NOP; return; }        /* we write it, and more */
        q[4] = l << 16 | t; q[5] = r << 16 | t; q[6] = r << 16 | e; q[7] = l << 16 | e;
        return;
    }
    s16 wide[4] = {B->wave[0], B->wave[1], B->wave[2], (s16)(B->wave[1] + tall)};
    if (size == 0x01F8008Fu) { b = wide; sx = 116; sy = 170; FIT(504, 143); }          /* the waveform, should there be no memory for ours */
    else if (overview(q)) {                                 /* a track without colours: the firmware's own */
        static const s16 box[2][4] = {{70, 398, 790, 472}, {198, 398, 602, 472}};
        b = box[up]; sx = 108; sy = 385; FIT(528, 60);
    } else return;
    if (x1 - x0 + 1 != (int)(size >> 16) || y1 - y0 + 1 != (int)(size & 0xFFFFu)) return;   /* moved already */
    u32 l = (u32)(b[0] + ((x0 - sx) * fx >> 20)), r = (u32)(b[0] + ((x1 + 1 - sx) * fx >> 20) - 1);
    u32 t = (u32)(b[1] + ((y0 - sy) * fy >> 20)), e = (u32)(b[1] + ((y1 + 1 - sy) * fy >> 20) - 1);
#undef FIT
    q[4] = l << 16 | t; q[5] = r << 16 | t; q[6] = r << 16 | e; q[7] = l << 16 | e;
    ui_count[3]++;
}

static void list(u32 req)
{
    volatile u32 *w = (volatile u32 *)R32(req);
    u32 end = R32(req - 4u), n, from = 0;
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
        if (op == 0x18 && w[i + 1] == 0x4Cu) from = w[i + 2];
        if (op == 0x82) {
            if (w[i + 2] == 0x01F8008Fu && (up || (ui_page && !ARE_PADS(ui_page)))) { for (u32 k = 0; k < len; k++) w[i + k] = NOP; continue; }
            if (w[i + 2] == 0x01F8008Fu && wave.ring) { wave_show(req, w, i, n); return; }
            if (up && !overview(&w[i]) && w[i + 2] != 0x0210002Bu && w[i + 2] != 0x032001E0u && !boxed(&w[i])) {      /* covers and bars of the original's lists */
                for (u32 k = 0; k < len; k++) w[i + k] = NOP;
                continue;
            }
            if (!overview(&w[i])) { live(&w[i]); continue; }
            if (w[i + 2] == 0x0008002Bu && in_ram(from)) {
                u16 c = R16(RAW(from) + 2u * (20u * 8u + 2u));
                if (c == NEEDLE) over.needle = 1u + ((w[i + 4] >> 16) - 113u) * (u32)WIDTH / 504u;
                else {                  /* the playhead comes first, the needle after it if there is one */
                    over.needle = 0;
                    if (c != playhead) wave_head(c);
                }
            }
            if (over_ours() || wave_soon(1)) for (u32 k = 0; k < len; k++) w[i + k] = NOP;
            else live(&w[i]);
        }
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

/* one that draws the keyboard: a key's picture, or the black under all of them. Each list draws one thing */
static int on_keyboard(u32 req)
{
    volatile u32 *w = (volatile u32 *)R32(req);
    u32 end = R32(req - 4u);
    if (((u32)w >> 29) != 5u || end <= (u32)w) return 0;
    u32 n = (end - (u32)w) >> 2;
    if (n == 37u && w[27] >> 24 == 0x82u) return (s16)w[31] >= KEYS_TOP;
    if (n == 23u && w[15] >> 24 == 0xA0u) return (s16)w[20] - (s16)(w[19] >> 16) >= KEYS_TOP;      /* its middle, half its height */
    return 0;
}

/* 0: the list goes out. 1: it does not, and for the firmware it is finished: the
 * same three calls as in the interrupt that ends a list. Every list sets all the
 * engine's registers it uses, so none misses one that was not sent */
static int kept_back;
static void flush(u32 now, u32 req)
{
    if ((R32(req + 12u) & 0x1FFFFFFFu) == UILAYER && R32(req + 32u) == 1600u) {
        if (now == 2u && shown_keys && typing() && on_keyboard(req)) return;
        ((void (*)(u32))IDLE)(((u32 (*)(void))TARGET)());
        ((void (*)(u32, u32))SIGNAL)(R32(FINISHED), 1);
        ui_count[2]++;
        kept_back = 1;
        return;
    }
    if (composes(req)) {
        static u32 waited;
        ui_count[0]++;
        wave_track();
        if (passing()) waited = 1;              /* the list stays on the display, see menu.c */
        else { if (waited) waited = painted = 0; paint(now - 1u); }
    }
    list(req);
}

int ui_flush(u32 dev, u32 req)
{
    (void)dev;
    u32 now = screen_now();             /* some 50 lists in every picture */
    if (!now) { painted = 0; ui_page = page_want = pads; page_ask = menu_want = menu_up = 0; return 0; }
    kept_back = 0;
    SAFELY(IN_PAINT, flush, now, req);
    return kept_back;
}

/* ------------------------------------------------ the 3-band analysis file -- */
/* The firmware loads ANLZ0000.DAT and .EXT with every track. rekordbox writes the
 * 3-band waveform in a third file, .2EX. The firmware's loader takes a list of
 * extensions and keeps unknown ones in slots of their own (room for three), so
 * one more entry is all it takes: it reads, stores and frees the data itself.
 * It leaves the files open, their handles in the list, for the caller to close:
 * so the caller gets its two back, and ours is closed here. (Miss that, and after
 * some ten tracks there are no handles left and the player hangs.)
 * In place of the loader for the track load and for the neighbour the deck reads
 * ahead; only requests for both .DAT and .EXT are widened. */
typedef int load_t(u32 base, u32 id, u32 *list, u32 n, u32 who);
#define READ_IT(base, file) (R32((base) + 0x434u + (file)) == 1u)       /* 3: it could not be, or makes no sense */
static const u16 ext2ex[4] = {'2', 'E', 'X', 0};


/* One file read is enough for the loader to keep its lock, until its caller has closed the files. But when it also says that
 * something went wrong (damaged files, or gone), many callers think that nothing is open, and leave it at that. Nobody gives
 * the lock back then: no track, no list, nothing any more until power-off. On the original too, by looking at a track with a
 * damaged .DAT file in a list. So it is done here for them */
static void give_back(u32 base, u32 *list, u32 n, u32 who, u32 open)
{
    for (u32 i = 0; i < n; i++) open |= list[3u * i];
    if (!open) return;                  /* it was given back */
    ((void (*)(u32, u32 *, u32, u32))GIVEBACK)(base, list, n, who);
    for (u32 i = 0; i < n; i++) list[3u * i] = 0;
}

#define CUTSHORT (-3)               /* what the firmware says itself of a file that ends too soon */
typedef struct { u32 base, id, *list, n, who; int r; } files_t;       /* as ui_loader() has it */

/* the firmware's loader; if the processor cannot go on in it, something is wrong with the file, and its caller hears that. The loader
 * has its lock then, the file and its folder are open, and there are only some ten files and six folders that can be: with none
 * left no track has an analysis any more */
#define CLOSE_FOLDER 0x09384BA6u    /* (folder, whose) */
#define FOLDERS      0xA80D6F2Cu    /* whose: as the loader opens it */
#define GIVE_ROOM    0x09382A9Au    /* free() */
int ui_read(u32 base, u32 id, u32 *list, u32 n, u32 who)
{
    files_t f = {base, id, list, n, who, CUTSHORT};
    static u32 taken[WAYS_OUT - IN_LOAD];
    for (u32 i = 0; i < WAYS_OUT - IN_LOAD; i++) {
        if (swap(&taken[i], 1)) continue;                       /* by another task */
        if (SAFELY(IN_LOAD + i, ui_loader, &f, 0)) {
            if (loader_left[i].file) {
                ((int (*)(u32, u32))CLOSE)(loader_left[i].file, who);
                ((int (*)(u32, u32))CLOSE_FOLDER)(loader_left[i].folder, FOLDERS);
                if (loader_left[i].room) ((void (*)(u32))GIVE_ROOM)(loader_left[i].room);
            }
            give_back(base, list, n, who, 1);
        }
        taken[i] = 0;
        return f.r;
    }
    return ((load_t *)LOADER)(base, id, list, n, who);
}

int ui_load(u32 base, u32 id, u32 *list, u32 n, u32 who)
{
    u32 l[9], left = ((u32)__builtin_return_address(0) & 0x1FFFFFFFu) == LEAVES;
    int r;
    if (n == 2 && ui_on == 1 && list[4] == EXTNAME) {
        for (int i = 0; i < 6; i++) l[i] = list[i];
        l[6] = l[8] = 0;
        l[7] = (u32)ext2ex;
        r = ui_read(base, id, l, 3, who);
        if (left ? r != 0 : !READ_IT(base, 0x270u) && !READ_IT(base, 0xE10u)) give_back(base, l, 3, who, 0);
        else if (l[6]) ((int (*)(u32, u32))CLOSE)(l[6], who);
        for (int i = 0; i < 6; i++) list[i] = l[i];
        ui_count[6]++;
        return r;
    }
    r = ui_read(base, id, list, n, who);
    if (left && r) give_back(base, list, n, who, 0);
    return r;
}

/* in place of the loader for callers that go away at once when it says that something went wrong. Those that ask for one file
 * do close it if the track is not in memory at all */
int ui_lend(u32 base, u32 id, u32 *list, u32 n, u32 who)
{
    int r = ui_read(base, id, list, n, who);
    if (r && (n != 1u || ((u32 (*)(u32, u32))INMEMORY)(base, id))) give_back(base, list, n, who, 0);
    return r;
}

/* A damaged analysis file. The original believes the lengths and the numbers that are in it: with a wrong one it wrote
 * over other things, or cleared "less than nothing" of the memory, that is all of it, and the player stopped dead,
 * sound included. These two look first, and say what it says itself of a file that is cut short: the track then comes
 * without what that file holds */
#define POSITION(file) R32((file) + 0x4010u)
#define LEFT(file) (R32((file) + 0x4014u) - POSITION(file))

/* in place of what reads the start of each section: name, length of its header, length of it all. The first one, around
 * all the others, the original checks itself; and an error there would make it give up the track's other files too */
#define READHEAD 0x09452B3Au
#define PWAV 0x56415750u        /* the small waveforms are read into a place of this size */
#define PWV2 0x32565750u
int ui_section(u32 file, u32 *head)
{
    int r = ((int (*)(u32, u32 *))READHEAD)(file, head);
    if (r || POSITION(file) == 14) return r;
    u32 data = head[2] - head[1];
    if (head[1] < 12 || head[2] < head[1] || head[2] > LEFT(file) + 14) return CUTSHORT;    /* 14: read already */
    return (head[0] == PWAV && data > 400) || (head[0] == PWV2 && data > 100) ? CUTSHORT : 0;
}

/* in place of what reads how many beats the grid has, 8 bytes each */
#define READWORD 0x09452D40u
int ui_beats(u32 file, u32 *n)
{
    int r = ((int (*)(u32, u32 *))READWORD)(file, n);
    return r ? r : *n > LEFT(file) / 8 ? CUTSHORT : 0;
}

/* A damaged database, in place of what takes a text out of one of its rows: in memory of its own, as UTF-16. The text says itself how
 * long it is. The original believes "less than nothing", gets no memory for so much, and writes all the same: from address 0 on, over
 * the processor's registers. A longer kind that does not begin at an even word stops the processor. Such texts are empty now */
#define ROWTEXT 0x095A44C6u
u32 ui_words(u32 s, u32 upper)
{
    static const u32 none = 3;                  /* the usual empty one */
    if (large.row && s) s = large_name(s);
    if (s) {
        u32 kind = *(const volatile u8 *)s;     /* odd: short, twice its length and 3. Or one byte or two for each letter; then the bytes, with these 4 */
        if (kind & 1 ? kind == 1 : (s & 3u) || ((kind & 0xC0u) != 0x40 && (kind & 0xC0u) != 0x80) || R32(s) >> 8 < 4 || R32(s) >> 8 > 0x10000u) s = (u32)&none;
    }
    return ((u32 (*)(u32, u32))ROWTEXT)(s, upper);
}

/* t = the firmware's text job: +8 = size of the picture it draws into. Only the
 * whole-screen one is ours; messages have their own */
int ui_text_off(u32 t)
{
    if (!screen() || R32(t + 8u) != 0x01E00320u) return 0;
    ui_count[4]++;
    return 1;
}
