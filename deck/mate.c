/* mate.c -- the other player, above our waveform (part of ui.c).
 *
 * Which one: the tempo master; when that is this player, or nobody, the one
 * shown last, or the first that has a track. How it looks is a setting: its
 * waveform (WAVE), the four boxes of the original (TYPE 1, and whenever there is
 * nobody to show), or its beats and ours as two rows of lines (TYPE 2).
 *
 * What each linked player says of itself five times a second (track, whose
 * stick, number of the beat, playing or not) the firmware keeps in SAID. Too
 * coarse to scroll by. But a player also sends a packet on every beat: where it
 * is now is the time of that beat in its track's beat grid, and what has passed
 * since. Its waveform and beat grid are asked for like those of a track over
 * LINK (link.c): a message of our own to the task that does that.
 *
 * Its columns are as wide as ours in time that passes, not in time of the
 * track: two tracks that run at the same speed have their beats as far apart.
 * They are drawn into more rows of our ring, and copied by the same list. */
#define SAID(n)  (0x0C7B6F04u + 0x124u * (n))   /* player n's last status packet, words turned round. In it: */
#define SOURCE   0x28u              /* player, device, kind: of the stick its track is on */
#define ID       0x2Cu              /* the track there, 0 = none */
#define DOES     0x78u              /* 2 it loads a track, 3 it plays, 4 in a loop, 5 stopped, 6 at the cue point, 7 it plays from there while CUE is held */
#define FLAGS    0x89u              /* 0x40: it plays (not while CUE is held), 0x20: it is the master, 0x10: SYNC is on */
#define PITCH1   0x8Cu              /* 0x100000 = as recorded */
#define ITSBPM   0x90u              /* u16, its track's own, x100; 0xFFFF none */
#define BEATNO   0xA0u              /* from the start of the track, 1.. */
#define CLOCK    0x0CFCCED8u        /* ms since power-on */
#define HEARD    0x0948E630u        /* (packet): another player's beat has come */
#define SEND     0x0944675Eu        /* (mailbox, message) */
#define GRID     0x092ACC1Au        /* (player, track, 0, &size, &data): < 0 failed; data to be freed: 28 bytes, the second word the number of beats, then beat_t */
#define PLAIN    0x092CBC1Au        /* (player, track, &size, &data): the same for PWV3: 20 bytes, the first word the number of entries, then those */
#define LINKBOX  0x0B2138C0u        /* -> mailbox of the task that asks other players about tracks */
#define QUESTION 99u                /* a question type the firmware does not have: ours */
#define SH 48                       /* rows of the ring under those of our waveform, = the box in design.py */
#define HALF (SH / 2)

enum { AS_WAVE, AS_BOXES, AS_LINES };       /* the setting, see page.c */

static struct { volatile u32 at, pitch, took, before, beat, bpm; } heard[5];        /* took: ms between its last two beats, before: the two before that; 0 = not known */
typedef struct { u16 inbar, bpm; u32 ms, x[3]; } beat_t;
typedef struct { int lo, hi; u32 step; } lane_t;            /* columns [lo, hi) are in the ring; step: entries per column, Q8 */
static struct {
    u32 pos;                        /* ms in its track, first: tests/test_link.py reads it */
    u32 view;                       /* what is seen: 0 the boxes, 1 its waveform, 2 lines */
    u32 who, source, id;            /* the player, its track */
    u32 look;                       /* the colours that were asked for */
    u32 asked, tries, rank;         /* the picture that was in; again so often; how good the answer was */
    volatile u32 fresh;             /* -> far_t the drawing task has not seen yet: at[] = PWV7, the beat grid, PWVC, PWV5, PLAIN */
    far_t *now;
    data_t d;
    const beat_t *grid; u32 beats;
    u32 beat, said, plays;          /* the beat it is in, by us and by itself */
    u32 from, to;                   /* it is in a loop, and went from this beat back to that one. 0 = not seen yet */
    u32 when, did;                  /* it came to the beat it says, ms; what it did in the last picture */
    u32 scale;                      /* its speed / ours, Q12, when its columns were set */
    lane_t lane[2];                 /* its, ours (lines only) */
    int late;                       /* how much later than its beat ours comes, ms, Q4 */
} mate;

/* in the network task, in place of HEARD: a packet, high bytes first */
int ui_beat(u32 packet)
{
    u32 n = R8(packet + 0x5Fu), now = R32(CLOCK);
    if (n < 5u) {
        u32 took = now - heard[n].at;
        heard[n].before = heard[n].took;
        heard[n].took = took < 3000u ? took : 0;                /* mate_place() says it stands still after as long */
        heard[n].pitch = be32(packet + 0x54u);
        heard[n].bpm = be32(packet + 0x58u) & 0xFFFFu;
        heard[n].beat = R8(packet + 0x5Cu);
        heard[n].at = now;
    }
    return ((int (*)(u32))HEARD)(packet);
}

/* ------------------------------------------------------------ its track -- */
/* in the task that talks to other players */
static void mate_fetch(u32 server, u32 message)
{
    u32 look = R32(message + 40u), source = R32(message + 44u);
    int fails = 0;
    far_t *f = (far_t *)((u32 (*)(u32))MALLOC)(sizeof *f);
    if (!f) return;
    for (u32 i = 0; i < sizeof *f / 4u; i++) ((u32 *)f)[i] = 0;
    f->source = source; f->id = R32(message + 48u);
    u32 player = ((u32 (*)(u32, u32 *))REACH)(server, &source);
    if (player) {
        u32 size = 0, data = 0;
        if (look == AS_BANDS && link_ask(player, f, 0, "PWV7", "2EX", &fails)) link_ask(player, f, 2, "PWVC", "2EX", &fails);
        else if (look == AS_BLUE || !link_ask(player, f, 3, "PWV5", "EXT", &fails)) {
            fails = ((int (*)(u32, u32, u32 *, u32 *))PLAIN)(player, f->id, &size, &data) < 0;
            if (!fails && in_ram(data) && size >= 20u && R32(data) <= size - 20u) f->at[4] = data;
            f->data[4] = fails ? 0 : data;                  /* it frees that itself */
        }
        size = data = 0;
        fails = ((int (*)(u32, u32, u32, u32 *, u32 *))GRID)(player, f->id, 0, &size, &data) < 0;
        if (!fails && in_ram(data) && size >= 28u && R32(data + 4u) <= (size - 28u) / 20u) f->at[1] = data;
        f->data[1] = data;
        drop(player);
    }
    link_free((far_t *)swap(&mate.fresh, (u32)f));
}

/* a question of ours to the task that asks other players; 0 = it is not on its way */
static int link_send(u32 question, u32 what, u32 source, u32 id)
{
    u32 *m = (u32 *)((u32 (*)(u32))MALLOC)(0x70u);
    if (!m) return 0;
    for (int i = 0; i < 0x70 / 4; i++) m[i] = 0;
    m[1] = TAG('_', 'M', 'S', 'G'); m[2] = 0xD4u; m[4] = 0x40u; m[8] = 0x70u;       /* as the firmware's, but that task frees it */
    m[9] = question; m[10] = what; m[11] = source; m[12] = id;
    ((int (*)(u32, u32))SEND)(R32(LINKBOX), (u32)m);
    return 1;
}

static void mate_ask(void)
{
    mate.asked = ui_count[0];
    link_send(QUESTION, mate.look, mate.source, mate.id);
}

static void mate_forget(void)
{
    link_free(mate.now);
    mate.now = 0; mate.grid = 0; mate.beats = 0; mate.d.kind = mate.d.nhue = 0; mate.pos = mate.beat = mate.said = mate.from = 0;
    mate.lane[0].hi = mate.lane[0].lo = 0;
}

static void mate_use(far_t *f)
{
    u32 m;
    mate_forget();
    mate.now = f;
    if (f->at[1]) { mate.grid = (const beat_t *)(f->at[1] + 28u); mate.beats = R32(f->at[1] + 4u); }
    data_hue(&mate.d, f->at[3]);
    if (!f->at[0] || !data_bands(&mate.d, f->at[0], f->at[2])) {
        const u8 *q = f->at[3] ? entries(f->at[3], 2, &m) : 0;
        if (q) mate.d.kind = mate.look == AS_BANDS ? SPLIT : RGB;
        else if (f->at[4]) { mate.d.kind = BLUE; q = (const u8 *)(f->at[4] + 20u); m = R32(f->at[4]); }
        else return;
        mate.d.big = q; mate.d.nbig = m;
    }
}

static u32 mate_who(void)
{
    u32 us = R32(PLAYERNO), n = R32(MASTER);
    if (n - 1u < 4u && n != us) return n;
    if (mate.who && mate.who != us && R32(SAID(mate.who) + ID)) return mate.who;
    for (n = 1; n < 5u; n++) if (n != us && R32(SAID(n) + ID) && R32(SAID(n) + SOURCE) & 255u) return n;
    return 0;
}

/* how good an answer is: 0 without the beats, then these alone, PWV3, PWV5, PWV7, this with its gains */
static u32 mate_rank(const far_t *f) { return !f->at[1] ? 0 : f->at[0] ? 4u + (f->at[2] != 0) : f->at[3] ? 3u : f->at[4] ? 2u : 1u; }

/* once per picture */
static void mate_track(void)
{
    u32 who = mate_who(), source = who ? R32(SAID(who) + SOURCE) & 0xFFFFFFu : 0, id = who ? R32(SAID(who) + ID) : 0, look = own(OWN_WAVE);
    if (source >> 16 != 1u) id = 0;                         /* not a track of rekordbox: no analysis */
    if (who && R8(SAID(who) + DOES) == 2u) id = 0;          /* another stick may have another track with the same number */
    if (mate.fresh) {
        far_t *f = (far_t *)swap(&mate.fresh, 0);
        if (f && f->id == id && f->source == source && look == mate.look && mate_rank(f) > mate.rank) { mate_use(f); mate.rank = mate_rank(f); }
        else link_free(f);
    }
    u32 best = look == AS_BANDS ? 5u : look == AS_BLUE ? 2u : 3u;
    if (who != mate.who || source != mate.source || id != mate.id) {
        mate_forget();
        mate.who = who; mate.source = source; mate.id = id; partner.known = 0;
    } else if (look == mate.look) {
        /* while that player loads the track it may not have all of the files yet; or there is no better one */
        if (!id || mate.rank >= best || mate.tries >= (mate.rank ? 2u : 5u) || ui_count[0] - mate.asked < 200u) return;
        mate.tries++;
        mate_ask();
        return;
    }
    mate.look = look; mate.tries = 0; mate.rank = 0;        /* another track or look: what is there stays until the other has come */
    if (id) mate_ask();
}

/* ------------------------------------------------------ where they both are -- */
static u32 its_ms(u32 i) { return mate.grid[i].ms; }
static u32 our_ms(u32 i) { return R32(TRACK + 16u + 8u * i); }

/* its place, once per picture. *since, *length: of the beat it is in, ms of its track */
static u32 mate_place(u32 *since, u32 *length)
{
    u32 said = SAID(mate.who), n = R32(said + BEATNO), clock = R32(CLOCK), now = clock - heard[mate.who].at, beat = heard[mate.who].beat, t = 0, len;
    u32 does = R8(said + DOES);
    mate.plays = (R8(said + FLAGS) & 0x40u || does == 7u) && beat && now < 3000u;
    if (does != 4u) mate.from = 0;
    else if (n - 1u < mate.beats && n < mate.said) { mate.from = mate.said - (clock - mate.when < 150u); mate.to = n; }     /* the beat after the loop can be said for a moment */
    if (n != mate.said) mate.when = clock;
    if (!mate.plays) {                                      /* it stays where it stopped, unless it is put elsewhere */
        if (does == 6u) n++;                                /* on a beat it says the one before, and that is where cue points are as a rule */
        if (does == 6u && mate.did != 6u ? n != 0 : n != mate.beat && n != mate.said) { mate.beat = n; mate.pos = n - 1u < mate.beats ? its_ms(n - 1u) : 0; }
        mate.said = n; mate.did = does;
        return 0;
    }
    mate.said = n; mate.did = does;
    int other = n - 1u < mate.beats && mate.grid[n - 1u].inbar != beat;     /* the packet of a beat comes before the next status, */
    if (mate.from && n - 1u < mate.beats && mate.grid[mate.to - 1u].inbar == beat && (n > mate.from || (n == mate.from && other))) n = mate.to;     /* the end of its loop */
    else if (other) {
        if (n < mate.beats && mate.grid[n].inbar == beat) n++;
        else if (n > 1u && mate.grid[n - 2u].inbar == beat) n--;    /* or a status before it */
    }
    mate.beat = n;
    len = heard[mate.who].bpm ? 6000000u / heard[mate.who].bpm : 500u;
    if (n - 1u < mate.beats) {
        t = its_ms(n - 1u);
        if (n < mate.beats && its_ms(n) - t < 4000u) len = its_ms(n) - t;
    }
    /* as fast as it says; but when its last beats took another time than that, as fast as that: a hand on the platter.
     * One alone says nothing: it has just started, or gone elsewhere */
    u32 rate = heard[mate.who].pitch >> 4, took = heard[mate.who].took, before = heard[mate.who].before, r = rate;
    if (took && before && (took > before ? took - before : before - took) * 4u < took) r = (len << 16) / took;
    if (r > rate + (rate >> 4) || r + (rate >> 4) < rate) rate = r;
    if (rate > 4u << 16) rate = 4u << 16;
    now = now * rate >> 16;
    if (now > len) now = len;
    mate.pos = t + now;
    *since = now; *length = len;
    return 1;
}

/* how far apart the two beats are. In ms that pass, so by the speed of each */
static void mate_apart(u32 speed, u32 pitch, u32 since, u32 length)
{
    u32 n = our_beats(), lo = 0, hi = n, pos = R32(POSMS);
    while (lo < hi) { u32 m = (lo + hi) >> 1; if (our_ms(m) <= pos) lo = m + 1u; else hi = m; }
    if (!lo || lo >= n || our_ms(lo) - our_ms(lo - 1u) > 4000u) { partner.known = 0; return; }
    int per = (int)((our_ms(lo) - our_ms(lo - 1u)) * 10000u / speed), its = (int)((length << 12) / (pitch >> 8));
    int d = (int)((since << 12) / (pitch >> 8)) - (int)((pos - our_ms(lo - 1u)) * 10000u / speed), off = per - its;
    if (off < 0) off = -off;
    if (off * 50 > per) { partner.known = 0; return; }          /* the tempos are too different to speak of it */
    if (d > per / 2) d -= per;
    if (d < -per / 2) d += per;
    off = d * 16 - mate.late;
    if (off > per * 8) off -= per * 16;                     /* half a beat late is half a beat early */
    if (off < -per * 8) off += per * 16;
    if (!partner.known || off > 640 || off < -640) mate.late = d * 16; else mate.late += off / 8;
    partner.known++;
    if (partner.known < 8u || !(ui_count[0] & 7u)) partner.ms = (mate.late + (mate.late < 0 ? -8 : 8)) / 16;
}

/* once per picture, after wave_track(). moves: our own track does. tempo: ours, 0.01 % */
static void mate_frame(u32 moves, int tempo)
{
    u32 since = 0, length = 0, how = own(OWN_PHASE), speed = tempo > -9000 ? (u32)(10000 + tempo) : 10000u;
    mate_track();
    if (!mate.who || !mate.id) { mate.view = partner.known = partner.who = 0; return; }
    u32 pitch = R32(SAID(mate.who) + PITCH1);
    if (pitch - 0x1000u > 0x400000u) pitch = 0x100000u;
    if (mate_place(&since, &length) && moves) mate_apart(speed, pitch, since, length); else partner.known = 0;
    mate.view = !mate.beats || how == AS_BOXES ? 0 : how == AS_LINES ? 2u : mate.d.kind ? 1u : 0;
    partner.who = mate.view ? mate.who : 0;
    u32 scale = (pitch >> 4) * 625u / speed, off = scale > mate.scale ? scale - mate.scale : mate.scale - scale;
    if (!mate.scale || (off * 256u > mate.scale && !(ui_count[0] & 7u))) mate.scale = scale;     /* everything is drawn again then: not for a trifle */
}

/* ---------------------------------------------------------- the two rows -- */
static int beat_col(int ours, u32 i, u32 step) { return (int)(((ours ? our_ms(i) : its_ms(i)) * 3u / 20u << 8) / step); }

/* columns [a, b) of a lane, both even */
static void lane_draw(int ours, int a, int b)
{
    const look_t *k = look();
    u32 step = mate.lane[ours].step, n = ours ? our_beats() : mate.beats, lo = 0, hi = n;
    int wave_ = mate.view == 1u;
    while (lo < hi) { u32 m = (lo + hi) >> 1; if (beat_col(ours, m, step) + 1 < a) lo = m + 1u; else hi = m; }
    int next = lo < n ? beat_col(ours, lo, step) : NEVER;
    for (int c = a; c < b; c += 2) {
        u32 h[2][3], one[2] = {0, 0}, t[2] = {0, 0};
        for (int j = 0; j < 2; j++) {
            h[j][0] = h[j][1] = h[j][2] = 0;
            while (c + j > next + 1) { lo++; next = lo < n ? beat_col(ours, lo, step) : NEVER; }
            if (c + j >= next) t[j] = (ours ? R32(TRACK + 20u + 8u * lo) : mate.grid[lo].inbar) == 1u ? 2u : 1u;
            if (!wave_ || c + j < 0) continue;
            u32 i = (u32)(c + j) * step >> 8, e = (u32)(c + j + 1) * step >> 8;
            if (i >= mate.d.nbig) continue;
            if (e == i) e++;
            if (mate.d.kind < SPLIT) one[j] = solid(&mate.d, i, e, h[j]); else heights(&mate.d, i, e, h[j]);
            for (int m = 0; m < 3; m++) h[j][m] = (h[j][m] * 13u + 32u) >> 6;       /* as high as this strip allows */
            if (!(h[j][0] | h[j][1] | h[j][2])) one[j] = line_of(&mate.d, i, e, h[j]);
        }
        volatile u32 *q = (volatile u32 *)(wave.ring + (u32)(c + RING * 4096) % RING + (WH + (ours ? HALF : 0)) * PITCH);
        if (!wave_) {                                       /* they meet in the middle; the first of a bar is longer */
            u32 col = ours ? k->ours : k->its;
            for (int y = 0; y < HALF; y++, q += PITCH / 2) {
                int d = ours ? y - 1 : HALF - 2 - y;
                q[0] = d < 0 ? 0 : (t[0] && d < (int)t[0] * 10 ? col : 0) | (t[1] && d < (int)t[1] * 10 ? col : 0) << 16;
            }
            continue;
        }
        t[0] = t[0] == 2u ? k->bar : t[0] ? k->beat : 0;
        t[1] = t[1] == 2u ? k->bar : t[1] ? k->beat : 0;
        for (int y = 0; y < SH; y++, q += PITCH / 2) {
            u32 d = (u32)(y < HALF ? HALF - 1 - y : y - HALF), v = 0;
            if (d >= HALF - 6u) v = t[0] | t[1] << 16;
            else if (d < 17u) for (int j = 0; j < 2; j++) {
                u32 x = (h[j][0] > d) | (u32)(h[j][1] > d) << 1 | (u32)(h[j][2] > d) << 2;
                if (x) v |= (mate.d.kind < SPLIT ? one[j] : k->band[x]) << 16 * j;
            }
            q[0] = v;
        }
    }
}

/* brings a lane up to date for this place (1/150 s); the column at the screen's left edge */
static int lane_scroll(int ours, u32 pos, u32 step)
{
    lane_t *l = &mate.lane[ours];
    int left = (int)((pos << 8) / step) - look()->head, a = (left + B->mate[0]) & ~1, b = (left + 801) & ~1;
    if (l->step != step || l->hi <= l->lo || a >= l->hi || b <= l->lo) {
        l->step = step;
        lane_draw(ours, a, b);
        l->lo = a; l->hi = b;
        return left;
    }
    if (b > l->hi) { lane_draw(ours, l->hi, b); l->hi = b; if (l->lo < b - RING) l->lo = b - RING; }
    if (a < l->lo) { lane_draw(ours, a, l->lo); l->lo = a; if (l->hi > a + RING) l->hi = a + RING; }
    return left;
}

/* it begins right after "Bars", and further on after "Bars P2" */
static volatile u32 *lane_copy(volatile u32 *q, u32 cmd, int left, int from, int rows)
{
    u32 to = (u32)B->mate[0] + (counts_for() ? 12u : 0), w = 800u - to, x = (u32)(left + (int)to + RING * 4096) % RING, first = RING - x;
    if (first >= w) return copy_around(q, cmd, x, WH + from, to, B->mate[1] + from, w, rows);
    q = copy_around(q, cmd, x, WH + from, to, B->mate[1] + from, first, rows);
    return copy_around(q, cmd, 0, WH + from, to + first, B->mate[1] + from, w - first, rows);
}

/* the copies for this picture: five at most */
static volatile u32 *mate_show(volatile u32 *q, u32 cmd)
{
    static u32 view, serial;
    if (view != mate.view || serial != wave.serial) { view = mate.view; serial = wave.serial; mate.lane[0].hi = mate.lane[0].lo = mate.lane[1].hi = mate.lane[1].lo = 0; }
    if (!view) return q;
    u32 step = wave.step * mate.scale >> 12;
    if (step < 16u) step = 16u;
    q = lane_copy(q, cmd, lane_scroll(0, mate.pos * 3u / 20u, step), 0, view == 1u ? SH : HALF);
    if (view == 2u) q = lane_copy(q, cmd, lane_scroll(1, R32(WAVEPOS), wave.step), HALF, HALF);
    return copy(q, cmd, RING, WH, look()->head - 2u, B->mate[1], 4, SH);  /* the playhead */
}
