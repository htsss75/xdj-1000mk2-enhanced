/* page.c -- SHORTCUT: the player's settings on three pages, a tab for each (part of ui.c).
 *
 * It takes the rows above the info row; what is under them (time, tempo, the
 * whole track) stays up and stays touchable. The settings are the firmware's
 * own, out of UTILITY, and are read and set with the functions UTILITY uses:
 * one puts the value in its place, STORE has all of them written to the flash
 * if they are not what is there.
 *
 * All of UTILITY is here but for what wants a list, the keyboard or a screen of its own: a button leads there. For
 * most settings we do what UTILITY does when its selector is pushed, with the functions its table has for each
 * line: may it be changed now, change it, or say why not. So PLAY MODE needs the player to stand still, as ever.
 *
 * Those of ours are kept with them. The firmware packs its own into 8 bytes, of
 * which it never uses the last and writes it back as it was. There: all of ours
 * in one number, FIRST + key + 3 * (waveform + 3 * (phase meter + 3 * ...)). That
 * byte is full: the theme is a bit of the one before it, of which the firmware
 * has four, and leaves the others as they are.
 * (PACKED holds the bytes twice, for STORE to see what is new.) */
#define TIMEMODE  0x0E341338u       /* 1: the time left, 0: the time played */
#define SETTIME   0x09547F90u       /* (that) */
#define SETACUE   0x094972F0u       /* (1 = on): and noted */
#define NOTE      0x09390E42u       /* (1, TIMEMODE): the keys' states are kept in another place than the settings */
#define BACKLIGHT 0x0954864Cu       /* (1..5): now. Its setting alone does nothing until the next start */
#define STORE     0x094B842Eu       /* () */
#define PACKED    0x0D737C88u
#define NEXTPACK  40u
#define TURN      0x13BC8304u       /* 0 or 1: the one STORE fills next; the other is the latest */
#define WRITE     0x09390FE8u       /* (4 half words): the 8 bytes to the flash. Does not wait */

enum { S_TIME = 1, S_ACUE, S_KEY, S_LOCK, S_HOTLOAD, S_HOTCOLOUR, S_QUANTIZE, S_SLIPFLASH, S_LIGHT, S_WAVE, S_PHASE, S_VINYL, S_TIMES, S_ARTISTS, S_THEME,
       S_PLAYMODE, S_CUELEVEL, S_ONAIR, S_PLAYER, S_MIDI, S_DIGITAL, S_POWER, S_SAVER, S_TAB, S_UTILITY };  /* as in design.py */
static const struct { u32 at, set; } SET[] = {
    [S_LOCK] = {0x0C7A48C0u, 0x0943E64Cu},      /* EJECT/LOAD LOCK */
    [S_HOTLOAD] = {0x0C7A48CCu, 0x0943E6E6u},   /* 0 off, 1 on, 2 as set in rekordbox */
    [S_HOTCOLOUR] = {0x0C7A48D0u, 0x0943E702u},
    [S_QUANTIZE] = {BEATVALUE, 0x0943E684u},
    [S_SLIPFLASH] = {0x0C7A48A4u, 0x0943E584u},
    [S_LIGHT] = {0x0C7A4854u, 0x0943E610u},
};

/* those of which UTILITY's own functions are used. Its lines are 60 bytes each, one after the other */
#define LINE_OF(n) (0x095F55BCu + 60u * (n))
#define HOW_MANY  8u                /* u16: values it can have */
#define CHANGE    44u               /* -> (a line's first 20 bytes: .., what it is, what it is to be) */
#define MAY_IT    48u               /* -> (): can it be changed now? */
#define WHY_NOT   52u               /* -> (): shows a message */
static const struct { u32 at; u8 line; } UTILITY[] = {              /* from S_PLAYMODE on */
    {0x0C7A48C4u, 0}, {0x0C7A4860u, 5}, {0x0C7A4850u, 7}, {0x0C7A484Cu, 10}, {0x0C7A4888u, 12}, {0x0C7A48A0u, 13}, {0x0C7A4890u, 14}, {0x0C7A4858u, 17},
};

static u32 utility(u32 s)           /* as its line counts them */
{
    u32 v = R32(UTILITY[s - S_PLAYMODE].at);
    return s == S_CUELEVEL ? v == 8u ? v : 7u - v : s == S_MIDI ? v - 1u : v;        /* -78 .. -36 dB, MEMORY */
}

static int utility_set(u32 s, u32 v)
{
    u32 line = LINE_OF(UTILITY[s - S_PLAYMODE].line);
    struct { u32 name, values; u16 many, none; u32 is, to; } it = {0, 0, R16(line + HOW_MANY), 0, utility(s), v};
    if (!((int (*)(void))R32(line + MAY_IT))()) { ((void (*)(void))R32(line + WHY_NOT))(); return 0; }
    return ((int (*)(void *))R32(line + CHANGE))(&it);
}

#define OTHER 255u                  /* as a value: on if it is off, and off if it is on */
static u32 chosen[2];               /* one bit per lit button */

#define FIRST 20u                   /* a byte below, or from FIRST + EVERY on, was not written by us: 0 and 0xFF are not */
#define EVERY 216u
static const u8 of_ours[] = {[S_KEY] = OWN_KEY + 1, [S_WAVE] = OWN_WAVE + 1, [S_PHASE] = OWN_PHASE + 1, [S_VINYL] = OWN_VINYL + 1, [S_TIMES] = OWN_TIMES + 1, [S_ARTISTS] = OWN_ARTISTS + 1, [S_THEME] = OWN_THEME + 1};
static const u8 worth[] = {[OWN_KEY] = 1, [OWN_WAVE] = 3, [OWN_PHASE] = 9, [OWN_VINYL] = 27, [OWN_TIMES] = 54, [OWN_ARTISTS] = 108};

#define LIGHTBIT 0x10u              /* of the byte before ours */

static u32 own(u32 which)           /* 0..2, from OWN_VINYL on 0 or 1 */
{
    u32 v = R8(PACKED + 7u) - FIRST;
    if (which == OWN_THEME) return v < EVERY && R8(PACKED + 6u) & LIGHTBIT;
    return v < EVERY ? v / worth[which] % (which < OWN_VINYL ? 3u : 2u) : 0;
}

static u32 setting(u32 s)
{
    if (s == S_TIME) return R32(TIMEMODE) == 1;
    if (s == S_ACUE) return R8(ACUEON) == 1;
    if (s >= S_PLAYMODE) return s < S_TAB ? utility(s) : s == S_TAB ? tab : 0;
    if (of_ours[s]) return own(of_ours[s] - 1u);
    return R32(SET[s].at);
}

static void page_utility(void);     /* the original's page for the rest, see menu.c */

static void set(u32 s, u32 v)
{
    if (setting(s) == v) return;
    if (s >= S_PLAYMODE) {
        if (s < S_TAB && utility_set(s, v)) ((void (*)(void))STORE)();
        if (s == S_UTILITY) page_utility();
        return;
    }
    if (s == S_TIME) {
        ((void (*)(u32))SETTIME)(v);
        ((void (*)(u32, u32))NOTE)(1, v);
    } else if (s == S_ACUE) {
        ((void (*)(u32))SETACUE)(v);
    } else if (of_ours[s]) {
        u32 which = of_ours[s] - 1u, all = R8(PACKED + 7u) - FIRST;
        u32 day = which == OWN_THEME ? v : own(OWN_THEME);
        if (all >= EVERY) all = 0;
        if (which != OWN_THEME) all += (v - own(which)) * worth[which];
        for (u32 at = PACKED + 6u; at < PACKED + 2u * NEXTPACK; at += NEXTPACK) R8(at) = (u8)((R8(at) & ~LIGHTBIT) | (day ? LIGHTBIT : 0));
        const u16 *p = (const u16 *)(PACKED + (R32(TURN) ? 0 : NEXTPACK));
        R8(PACKED + 7u) = R8(PACKED + NEXTPACK + 7u) = (u8)(FIRST + all);
        ((void (*)(u32, u32, u32, u32))WRITE)(R16(p), R16(p + 1), R16(p + 2), R16(p + 3));
    } else {
        ((void (*)(u32))SET[s].set)(v);
        if (s == S_LIGHT) ((void (*)(u32))BACKLIGHT)(v);
        ((void (*)(void))STORE)();
    }
}

/* first thing in a picture: what the finger asked for since the last one. 1 = another page is up, or none */
static u32 page_turn(void)
{
    u32 ask = page_ask, other = 0;
    if (ask >> 8 == (0x100u | S_TAB)) { page_ask = 0; other = tab != (ask & 255u); tab = ask & 3u; }        /* another tab: all of the page anew */
    else if (ask) { u32 s = ask >> 8 & 255u, v = ask & 255u; page_ask = 0; set(s, v == OTHER ? !setting(s) : v); }
    if (shown_keys) page_want = 0;              /* no room for one over the keyboard */
    if (ui_page == page_want && !(other && ui_page == 1u)) return 0;
    int high = sheet(1)->rows, old = ui_page ? sheet(ui_page)->top : high;      /* all end in the same row, but for one that is only over lists */
    ui_page = page_want;
    int top = ui_page ? sheet(ui_page)->top : high, from = top < old ? top : old, much = ARE_PADS(ui_page) ? top - 3 - B->wave[1] : WH;
    if (ui_page) high = sheet(ui_page)->rows;
    if (from < top) picture(0, from, 800, top);
    if (ui_page) { rows(BLOB + sheet(ui_page)->pic, 0, top, 800, high, 0); chosen[0] = chosen[1] = 0; }
    if (up) {                                   /* the lists go on under it */
        if (ui_page) fill(0, high, 800, V->over[1], T->body); else picture(0, high, 800, V->over[1]);
        lists_renew();
    }
    if (tall != much) { tall = much; wave.valid = 0; }
    if (ARE_PADS(ui_page)) shift.open = 0;
    stem = 0xFFFF;
    if (!from) cover.drawn = !cover.there;
    refresh(0, from, 800, high);
    const lamp_t *l = (const lamp_t *)(BLOB + V->lamps);
    for (u32 i = 0; i < V->nlamps && i < MAXL; i++, l++) if (l->y < high && l->y + l->h > from) shown[i >> 5] &= ~(1u << (i & 31u));
    return 1;
}

static void page_paint(void)
{
    const page_t *s = sheet(1);
    const choice_t *c = s->choice;
    for (u32 i = 0; i < s->n && i < 64u; i++, c++) {
        u32 v = setting(c->setting), on = c->upto ? v >= c->value : v == c->value;
        if (on == (chosen[i >> 5] >> (i & 31u) & 1u)) continue;
        chosen[i >> 5] ^= 1u << (i & 31u);
        rows(BLOB + s->pic, c->x, c->y, c->x + c->w, c->y + c->h, on ? s->lit[c->under + 2u * light] : 0);
    }
}
