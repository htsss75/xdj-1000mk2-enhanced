/* cards.c -- LINK INFO: a card for each other player that is linked (part of ui.c).
 *
 * A page like SHORTCUT, opened by holding INFO. What a player does (playing,
 * master, in step, its tempo) is in the packets it sends five times a second,
 * see SAID in mate.c. What its track is called has to be asked for, once per
 * track and only while the page is up: the same question as the firmware's when
 * it loads a track from another player, with the album and the cover's number,
 * which the firmware leaves out. Covers come the way of cover.c. */
#define MENU     0x092A29CAu        /* (server, player, 5, {source, track}): how many records there are about it */
#define RENDER   0x09291F0Eu        /* (player, 5, &x, number, 0, number, 0): have them sent */
#define NEXT     0x092920E4u        /* (player, record, 0) -> 0 = no more */
#define RELEASE  0x0929233Cu        /* (record): its texts */
#define LEAVE    0x0929235Au        /* (player): those that were not read */
#define DETAILS  98u                /* a question of ours, like QUESTION */
#define NAME     0x0Bu              /* in SAID: what the player calls itself, empty when it is gone */
#define CARDS    3u

typedef struct { u32 value; const u16 *text; u32 type, x[2], art, more[6]; } record_t;
typedef struct { u32 source, id, art, bpm, secs; u16 title[64], artist[64], key[12]; } detail_t;       /* bpm x100 */
/* the first card; the others are pitch further down. The last field is for when there is none */
typedef struct { s16 top, high, art[2]; u16 pitch, nf, nl, pad; u32 fields, lamps; } cards_t;

static struct { u32 source, id, asked, tries, news; volatile u32 fresh; detail_t *now; } about[5];       /* by player; 0 is for the lists, see facts.c */
static struct { u32 who[CARDS], last[CARDS][8], lit[CARDS]; art_t art[CARDS]; u16 *small; } cards;
#define ART_W    54
#define ART_H    58

static void copy_text(u16 *o, const u16 *from, u32 max)
{
    if (in_ram((u32)from & ~2u)) while (--max && *from) *o++ = *from++;
    *o = 0;
}

/* in the task that talks to other players */
static int cards_fetch(u32 server, u32 message)
{
    u32 n = R32(message + 40u), at[2] = {R32(message + 44u), R32(message + 48u)}, source = at[0], x = 0;
    detail_t *d = (detail_t *)((u32 (*)(u32))MALLOC)(sizeof *d);
    if (!d) return 0;
    for (u32 i = 0; i < sizeof *d / 4u; i++) ((u32 *)d)[i] = 0;
    u32 player = ((u32 (*)(u32, u32 *))REACH)(server, &source);
    if (player) {
        int count = ((int (*)(u32, u32, u32, u32 *))MENU)(server, player, 5, at), i = 0;
        if (count > 0 && ((int (*)(u32, u32, u32 *, int, u32, int, u32))RENDER)(player, 5, &x, count, 0, count, 0)) {
            for (; i < count; i++) {
                record_t r;
                if (!((int (*)(u32, record_t *, u32))NEXT)(player, &r, 0)) break;
                if (r.type == 4u) { copy_text(d->title, r.text, 64); d->art = r.art; d->source = at[0]; d->id = at[1]; }
                else if (r.type == 7u) copy_text(d->artist, r.text, 64);
                else if (r.type == 15u) copy_text(d->key, r.text, 12);
                else if (r.type == 13u) d->bpm = r.value;
                else if (r.type == 11u) d->secs = r.value;
                ((void (*)(record_t *))RELEASE)(&r);
            }
            if (i < count) ((void (*)(u32))LEAVE)(player);
        }
        drop(player);
    }
    drop(swap(&about[n].fresh, (u32)d));
    return 0;
}

/* what is known of the track player n has; asks when there is nothing yet. said: n too, or 0 for this player */
static const detail_t *about_track(u32 n, u32 said)
{
    u32 source = R32(SAID(said) + SOURCE) & 0xFFFFFFu, id = R32(SAID(said) + ID);
    if (about[n].source != source || about[n].id != id) {
        drop((u32)about[n].now);
        about[n].now = 0; about[n].tries = 0; about[n].news++;
        about[n].source = source; about[n].id = id;
    }
    if (about[n].fresh) {
        detail_t *d = (detail_t *)swap(&about[n].fresh, 0);
        if (d && id && d->id == id && d->source == source) { drop((u32)about[n].now); about[n].now = d; about[n].news++; }
        else drop((u32)d);
    }
    if (id && !about[n].now && about[n].tries < 8u && (!about[n].tries || ui_count[0] - about[n].asked > 100u)) {
        about[n].tries++; about[n].asked = ui_count[0];
        link_send(DETAILS, n, source, id);
    }
    return about[n].now;
}

#define NONE 0xFFFFFFFFu
static u32 cards_bpm(u32 n)         /* as it plays, x10 */
{
    u32 bpm = R16(SAID(n) + ITSBPM), pitch = R32(SAID(n) + PITCH1);
    return bpm - 1u < 60000u && pitch < 0x400000u ? (bpm * (pitch >> 8) / 4096u + 5u) / 10u : NONE;
}

/* one card: 0 player, 1 title, 2 artist, 3 BPM, 4 its decimal, 5 key */
static void card_values(u32 slot, const cards_t *c)
{
    u32 n = cards.who[slot];
    const detail_t *t = about_track(n, n);
    const field_t *d = (const field_t *)(BLOB + c->fields);
    u32 bpm = cards_bpm(n), id = R32(SAID(n) + ID), news = about[n].news << 3 | 4u;
    for (u32 i = 0; i + 1u < c->nf && i < 8u; i++, d++) {
        u32 k = 2u * d->src;
        switch (d->src - 40u) {
        case 0: k = n; break;
        case 1: k = !id ? 1u : news; break;             /* (not where it is in memory: the next one may be given the same place) */
        case 2: k = news; break;
        case 3: case 4: k = bpm; break;
        case 5: k = news ^ own(OWN_KEY); break;
        }
        k = k << 1 | 1u;
        if (cards.last[slot][i] == k) continue;
        cards.last[slot][i] = k;
        char s[96], *o = s;
        s16 down = (s16)(slot * c->pitch);
        field_t f = {d->src, d->font, d->align, 0, d->x, (s16)(d->y + down), d->x0, (s16)(d->y0 + down), d->x1, (s16)(d->y1 + down), d->col, d->back};
        switch (d->src - 40u) {
        case 0: *o++ = (char)('0' + n); break;
        case 1:
            if (!id) { f.col = 0x632Cu; for (const char *r = "No track"; *r; ) *o++ = *r++; }
            else if (t) o = letters(t->title, 64, o);
            break;
        case 2: if (t) o = letters(t->artist, 64, o); break;
        case 3: if (bpm != NONE) o = num(o, bpm / 10u); else { *o++ = '-'; *o++ = '-'; *o++ = '-'; } break;
        case 4: if (bpm != NONE) { *o++ = '.'; *o++ = (char)('0' + bpm % 10u); } break;
        case 5: if (t && t->key[0]) o = key_text(t->key, o, own(OWN_KEY), 0); break;
        }
        *o = 0;
        field(&f, s);
        ui_count[5]++;
    }
    art_t *a = &cards.art[slot];
    if (!a->small) return;
    art_want(a, t && t->art ? t->source : 0, t ? t->art : 0);
    if (!a->drawn) art_draw(a, BLOB + sheet(2)->pic, 0);
}

static u32 card_lit(u32 n, u32 which)       /* 0 plays, 1 stands still, 2 master, 3 in step */
{
    u32 f = R8(SAID(n) + FLAGS);
    return which == 0 ? f >> 6 & 1u : which == 1u ? !(f & 0x40u) && R32(SAID(n) + ID) : which == 2u ? f >> 5 & 1u : f >> 4 & 1u;
}

static void card_lamps(u32 slot, const cards_t *c)
{
    const lamp_t *l = (const lamp_t *)(BLOB + c->lamps);
    u32 on = 0, down = slot * c->pitch;
    for (u32 i = 0; i < c->nl; i++) on |= card_lit(cards.who[slot], l[i].which - 40u) << i;
    u32 change = on ^ cards.lit[slot];
    cards.lit[slot] = on;
    if (!change) return;
    for (u32 i = 0; i < c->nl; i++)
        if (change & ~on & 1u << i) rows(BLOB + sheet(2)->pic, l[i].x, l[i].y + (int)down, l[i].x + l[i].w, l[i].y + l[i].h + (int)down, 0);
    for (u32 i = 0; i < c->nl; i++) {
        if (!(change & on & 1u << i)) continue;
        stamp_lamp(&l[i], down);
    }
}

/* while the page is up, once per picture. again: nothing of it is on the picture */
static void cards_paint(u32 again)
{
    const cards_t *c = (const cards_t *)(BLOB + B->cards);
    u32 who[CARDS] = {0, 0, 0}, n = 0, us = R32(PLAYERNO), new = again;
    if (!cards.small && (cards.small = (u16 *)keep(CARDS * ART_W * ART_H * 2u)))      /* once, and kept */
        for (u32 i = 0; i < CARDS; i++) {
            art_t *a = &cards.art[i];
            a->w = ART_W; a->h = ART_H; a->by = 8;
            a->x = c->art[0]; a->y = (s16)(c->art[1] + (int)(i * c->pitch));
            a->small = cards.small + i * ART_W * ART_H;
        }
    for (u32 i = 1; i < 5u && n < CARDS; i++) if (i != us && R8(SAID(i) + NAME)) who[n++] = i;
    for (u32 i = 0; i < CARDS; i++) {
        if (!again && who[i] == cards.who[i]) continue;
        new = 1;
        cards.who[i] = who[i]; cards.lit[i] = 0;
        cards.art[i].drawn = cards.art[i].tries = cards.art[i].asked = about[who[i]].tries = 0;    /* opened again: worth asking again */
        for (u32 k = 0; k < 8u; k++) cards.last[i][k] = 0;
        int y = c->top + (int)(i * c->pitch), e = y + c->high;
        if (who[i]) rows(BLOB + sheet(2)->pic, 0, y, 800, e, 0);
        else for (; y < e; y++) for (int x = 0; x < 800; x += 2) *(volatile u32 *)(L + y * 800 + x) = 0;
    }
    if (new && !n) {
        const field_t *d = (const field_t *)(BLOB + c->fields) + c->nf - 1;
        char s[] = "No other player is linked";
        field(d, s);
    }
    for (u32 i = 0; i < n; i++) {
        card_lamps(i, c);
        if (again || (ui_count[0] + i) % 3u == 0) card_values(i, c);     /* one card per picture */
    }
}
