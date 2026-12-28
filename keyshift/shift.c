/* SPDX-License-Identifier: GPL-2.0-or-later */
/* shift.c -- another key at the same tempo, in the program of the XDJ-1000MK2's sound processor (C6747, firmware 1.45).
 *
 * After key_shift by the authors of cdj-nxs2-qemu (mods/key_shift/xdj700), which does this on the XDJ-700. From there: that
 * MASTER TEMPO is to run whenever there is a shift, that what it gets is to be read at p = 2^(n/12) of its speed, and
 * the places in the program where both can be done. New: the frames are worked out a few at a time.
 *
 * MASTER TEMPO makes a track slower or faster and leaves its key. Reading the frames p times as fast moves key and tempo;
 * MASTER TEMPO then makes up for the tempo. It works in hops of 512 frames of sound and takes a step every 16 frames, 32
 * to a hop: each step takes some of the hop's frames off the track, the first one of the next hop hands them all on.
 * The program calls these three, see hooks.S. One step has 0.36 ms; all of a hop's frames at once would take half of
 * that in one step out of 32, so each step does those that the one before has brought. */
typedef unsigned u32;

#define SHIFT       (*(const volatile short *)0x1182D07Au)  /* what MAIN asks for, in semitones: the low half of the sixth word of the
                                                             * block with the tempo. The original firmware always has 0 there */
#define SPEED       (dp[748 / 4])                   /* of the track, in 1/ONE */
#define HOP         (dp[1004 / 4])                  /* so many frames MASTER TEMPO is to get for a hop */
#define TAKEN       (((const short *)dp)[1026 / 2]) /* so many of them are there. Those of step 0 are in place after step 1 */
#define LEFT        ((float *)0x80000000u)          /* they are, 1024 at most */
#define RIGHT       ((float *)0x80001000u)
#define TRACK       ((float *)0xC0900000u)          /* and here both channels in turns, after the last ones of the hop before */
#define READY       ((float *)0xC0904000u)          /* what MASTER TEMPO is to get instead. The program has no use for this memory */
#define BEFORE      5u
#define ONE         (1u << 20)
#define FASTEST     (2u * ONE - ONE / 128u)         /* or TAKEN goes past 1024 */

static struct {
    u32 on, p, rest;                                /* rest: of a frame, what the hop before left over, in 1/ONE */
    u32 at, copied, made;                           /* in this hop: the next place to read, in 1/ONE; frames in TRACK and READY */
} s;

static const float RATIO[25] = {                    /* 2^(n/12), n from -12 */
    .5f, .52973155f, .56123102f, .59460356f, .62996052f, .66741993f, .70710678f, .74915354f, .79370053f, .84089642f, .89089872f,
    .94387431f, 1.f, 1.05946309f, 1.12246205f, 1.18920712f, 1.25992105f, 1.33483985f, 1.41421356f, 1.49830708f, 1.58740105f,
    1.68179283f, 1.78179744f, 1.88774863f, 2.f};

/* a hop begins: how fast the frames are to go through MASTER TEMPO */
u32 shift_speed(const u32 *dp)
{
    int n = SHIFT;
    u32 r = SPEED;
    if (!n || n < -12 || n > 12) { s.on = 0; return r; }
    if (r > FASTEST) r = FASTEST;
    float p = RATIO[12 + n] * (float)ONE, want = (float)(int)r * RATIO[12 - n];
    if (want > 2.f * (float)ONE) { want = 2.f * (float)ONE; p = .5f * (float)(int)r; }      /* it cannot do more: less of a shift then */
    s.p = (u32)(int)p;
    if (!s.on) {
        s.on = 1;
        s.rest = 0;
        for (u32 i = 0; i < 2u * BEFORE; i++) TRACK[i] = 0;
    }
    return (u32)(int)want;
}

/* `there` frames of this hop are in place: work out what can be */
static void feed(u32 there, u32 hop)
{
    float *t = TRACK + 2u * (BEFORE + s.copied);
    const float *l = LEFT + s.copied, *r = RIGHT + s.copied;
    for (u32 i = s.copied; i < there; i++, t += 2) { float a = *l++, b = *r++; t[0] = a; t[1] = b; }
    if (there > s.copied) s.copied = there;
    /* a cubic through four frames: the two around the place and one more on either side */
    u32 at = s.at, made = s.made, end = (s.copied + BEFORE - 2u) * ONE, p = s.p;
    float *o = READY + 2u * made;
    for (; made < hop && at < end; made++, at += p, o += 2) {
        const float *x = TRACK + 2u * (at / ONE) - 2;
        float f = (float)(int)(at % ONE) * (1.f / (float)ONE), half = .5f * f, ff = f * f;
        float a = ff - half - half * ff, b = 1.f + ff * (1.5f * f - 2.5f), d = ff * (half - .5f), c = 1.f - a - b - d;
        float x0 = x[0], x1 = x[1], x2 = x[2], x3 = x[3], x4 = x[4], x5 = x[5], x6 = x[6], x7 = x[7];
        float left = a * x0 + b * x2 + (c * x4 + d * x6), right = a * x1 + b * x3 + (c * x5 + d * x7);
        o[0] = left; o[1] = right;
    }
    s.at = at; s.made = made;
}

/* each step, before it takes its share: the frames of the track this hop needs */
u32 shift_take(const u32 *dp, u32 step)
{
    u32 hop = HOP;
    if (!s.on) return hop;
    if (!step) { s.copied = s.made = 0; s.at = 2u * ONE + s.rest; }
    else if (step > 1u) feed((u32)TAKEN, hop);
    return (s.rest + hop * s.p) / ONE;
}

/* the first step of the next hop, before the frames are handed on */
void shift_give(const u32 *dp)
{
    u32 hop = HOP;
    if (!s.on || (int)hop <= 0) return;
    u32 all = s.rest + hop * s.p, n = all / ONE;
    feed(n, hop);
    const float *o = READY;
    float *l = LEFT, *r = RIGHT;
    for (u32 i = 0; i < hop; i++, o += 2) { float a = o[0], b = o[1]; *l++ = a; *r++ = b; }
    for (u32 i = 0; i < 2u * BEFORE; i++) TRACK[i] = TRACK[2u * n + i];
    s.rest = all % ONE;
}
