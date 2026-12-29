/* page.c -- SHORTCUT: the player's settings on one page (part of ui.c).
 *
 * It takes the rows above the info row; what is under them (time, tempo, the
 * whole track) stays up and stays touchable. The settings are the firmware's
 * own, out of UTILITY, and are read and set with the functions UTILITY uses:
 * one puts the value in its place, STORE has all of them written to the flash
 * if they are not what is there.
 *
 * Those of ours are kept with them. The firmware packs its own into 8 bytes, of
 * which it never uses the last and writes it back as it was. There: 0x40, or
 * 0x80 with the instant VINYL release, and two bits for each other one of ours.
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

enum { S_TIME = 1, S_ACUE, S_KEY, S_LOCK, S_HOTLOAD, S_HOTCOLOUR, S_QUANTIZE, S_SLIPFLASH, S_LIGHT, S_WAVE, S_PHASE, S_VINYL };  /* as in design.py */
static const struct { u32 at, set; } SET[] = {
    [S_LOCK] = {0x0C7A48C0u, 0x0943E64Cu},      /* EJECT/LOAD LOCK */
    [S_HOTLOAD] = {0x0C7A48CCu, 0x0943E6E6u},   /* 0 off, 1 on, 2 as set in rekordbox */
    [S_HOTCOLOUR] = {0x0C7A48D0u, 0x0943E702u},
    [S_QUANTIZE] = {BEATVALUE, 0x0943E684u},
    [S_SLIPFLASH] = {0x0C7A48A4u, 0x0943E584u},
    [S_LIGHT] = {0x0C7A4854u, 0x0943E610u},
};

#define OTHER 255u                  /* as a value: on if it is off, and off if it is on */
static u32 chosen[2];               /* one bit per lit button */

static u32 own(u32 shift)           /* 0..2 each. A byte that starts with neither was not written by us */
{
    u32 v = R8(PACKED + 7u), by = v >> 6;
    v = by == 1u || by == 2u ? v >> shift & 3u : 0;
    return v < 3u ? v : 0;
}

static u32 setting(u32 s)
{
    if (s == S_TIME) return R32(TIMEMODE) == 1;
    if (s == S_ACUE) return R8(ACUEON) == 1;
    if (s == S_KEY) return own(OWN_KEY);
    if (s == S_WAVE) return own(OWN_WAVE);
    if (s == S_PHASE) return own(OWN_PHASE);
    if (s == S_VINYL) return R8(PACKED + 7u) >> 6 == 2u;
    return R32(SET[s].at);
}

static void set(u32 s, u32 v)
{
    if (setting(s) == v) return;
    if (s == S_TIME) {
        ((void (*)(u32))SETTIME)(v);
        ((void (*)(u32, u32))NOTE)(1, v);
    } else if (s == S_ACUE) {
        ((void (*)(u32))SETACUE)(v);
    } else if (s == S_KEY || s == S_WAVE || s == S_PHASE || s == S_VINYL) {
        u32 at = s == S_KEY ? OWN_KEY : s == S_WAVE ? OWN_WAVE : OWN_PHASE, vinyl = s == S_VINYL ? v : setting(S_VINYL);
        u32 all = own(OWN_KEY) << OWN_KEY | own(OWN_WAVE) << OWN_WAVE | own(OWN_PHASE) << OWN_PHASE;
        if (s != S_VINYL) all = (all & ~(3u << at)) | v << at;
        const u16 *p = (const u16 *)(PACKED + (R32(TURN) ? 0 : NEXTPACK));
        R8(PACKED + 7u) = R8(PACKED + NEXTPACK + 7u) = (u8)((vinyl ? 0x80u : 0x40u) | all);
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
    u32 ask = page_ask;
    if (ask) { u32 s = ask >> 8 & 255u, v = ask & 255u; page_ask = 0; set(s, v == OTHER ? !setting(s) : v); }
    if (shown_keys) page_want = 0;              /* no room for one over the keyboard */
    if (ui_page == page_want) return 0;
    int high = sheet(1)->rows, old = ui_page ? sheet(ui_page)->top : high;      /* all end in the same row */
    ui_page = page_want;
    int top = ui_page ? sheet(ui_page)->top : high, from = top < old ? top : old, much = ui_page >= PADS ? top - 3 - B->wave[1] : WH;
    if (from < top) picture(0, from, 800, top);
    if (ui_page) { rows(BLOB + sheet(ui_page)->pic, 0, top, 800, high, 0); chosen[0] = chosen[1] = 0; }
    if (up) {                                   /* the lists go on under it */
        if (ui_page) fill(0, high, 800, V->over[1], 0); else picture(0, high, 800, V->over[1]);
        lists_renew();
    }
    if (tall != much) { tall = much; wave.valid = 0; }
    if (ui_page >= PADS) shift.open = 0;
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
        rows(BLOB + s->pic, c->x, c->y, c->x + c->w, c->y + c->h, on ? s->lit[c->under] : 0);
    }
}
