/* shift.c -- another key at the same tempo (part of ui.c).
 *
 * The sound processor does it, see keyshift/: it takes the semitones from the
 * low half of the sixth word of the block with the tempo, which is always 0 in
 * the original. That block is sent many times a second; ours goes in between.
 *
 * On the screen a finger on the key opens a row of buttons under the waveform:
 * one semitone down or up, and KEY SYNC, which looks for the smallest shift
 * that makes the key go with the other player's: the same signature (Am and C),
 * or a fifth away with the same mode (Am with Em and Dm). On the wheel: the same
 * number, or the one next to it with the same letter. */
#define SENDTEMPO 0x0931B392u       /* (block): eight words to the sound processor: the speed, 0x100000 = as recorded, flags, ... */
#define STEADY    0x09316B70u       /* (speed, 1, &speed, &on): MASTER TEMPO does not work close to the recorded speed: another one there */
#define WITH_MT   0x40000000u       /* in the flags: MASTER TEMPO is on. The original has done STEADY then */
#define FURTHEST  12                 /* semitones */

enum { S_OPEN = 1, S_DOWN, S_UP, S_SYNC, S_ZERO };      /* what a finger asks for, see design.py */

/* in the task that sends it, in place of SENDTEMPO */
int ui_tempo(u32 *block)
{
    int n = ui_on == 1 ? shifted() : 0;
    if (n) {
        block[5] = (block[5] & 0xFFFF0000u) | ((u32)n & 0xFFFFu);
        if (!(block[1] & WITH_MT)) { u32 speed = block[0], on; ((void (*)(u32, u32, u32 *, u32 *))STEADY)(speed, 1, &block[0], &on); }
    }
    return ((int (*)(u32 *))SENDTEMPO)(block);
}

/* what is to be added to ours to go with theirs. The smallest there is; of two, the one with the same signature */
static int shift_to(const tone_t *ours, const tone_t *theirs)
{
    static const u8 away[3] = {0, 7, 5};
    int best = 12;
    for (u32 i = 0; i < (ours->minor == theirs->minor ? 3u : 1u); i++) {
        int d = (theirs->major + away[i] - ours->major + 12) % 12;
        if (d > 6) d -= 12;
        if ((d < 0 ? -d : d) < (best < 0 ? -best : best)) best = d;
    }
    return best;
}

/* once per picture */
static void shift_frame(void)
{
    u32 ask = shift.ask, track = R32(TRACKID), who = shift.open ? mate.who : 0;
    int n = shifted(), to = 0;
    shift.ask = 0;
    int other = shift.track == track && wave.sum != shift.sum && ui_count[0] - shift.since > 300u;     /* sooner, its waveform may still be the one before's */
    shift.sum = wave.sum;
    if (shift.track != track || other) { shift.n = 0; shift.track = track; shift.synced = 0; shift.since = ui_count[0]; n = 0; }
    if (ask == S_OPEN) shift.open = !shift.open;
    if (!shift.open || !track) { shift.can = 0; return; }
    if (ask == S_DOWN && n > -FURTHEST) shift.n = n - 1;
    if (ask == S_UP && n < FURTHEST) shift.n = n + 1;
    if (ask == S_ZERO) shift.n = 0;
    if (ask && ask != S_SYNC) shift.synced = 0;
    const detail_t *t = who ? about_track(who, who) : 0;
    shift.can = 0;
    if (!t) return;
    tone_t ours, theirs;
    key_read((const volatile u16 *)KEYTEXT, &ours);
    key_read(t->key, &theirs);
    if (ours.major < 0 || theirs.major < 0) return;
    ours.major = (ours.major + shift.n + 12) % 12;
    to = shift_to(&ours, &theirs);                      /* from where it is now: 0 while they go together */
    if (ask == S_SYNC) {
        if (shift.synced && !to) { shift.n = 0; shift.synced = 0; }
        else {
            ours.major = (ours.major - shift.n + 12) % 12;
            shift.n = shift_to(&ours, &theirs); shift.synced = 1; to = 0;
        }
    }
    shift.can = shift.synced && !to ? 2 : 1;
}
