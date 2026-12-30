/* link.c -- the waveforms of a track that is on another player (part of ui.c).
 *
 * For a track played over LINK the firmware asks the player that has it for a
 * plain blue waveform and a coloured overview, six questions in all. Those players
 * answer for any section of any analysis file, though: an XDJ-1000MK2 with
 * Pioneer's own firmware does too. So after the sixth question we ask for the
 * bands and the colours, with the firmware's own functions, in its own task for
 * this: what is to be seen first, then the rest, for when the setting is changed.
 *
 * What comes is handed to the drawing task as one word, swapped with
 * interrupts off: the one who takes it out has to free it. */
#define REQUEST 0x092CAA82u         /* (server, message): one question about the track to play, to whoever has it */
#define REACH   0x092BBEF8u         /* (server, source) -> that player, to be freed; 0 = not there */
#define SECTION 0x0929626Cu         /* (player, track, tag, extension, &size, &data, &): < 0 failed; data = {length, section}, to be freed */
#define FREE    0x09382A9Au
#define LAST    6u                  /* the beat grid's question */

typedef struct { u32 source, id, load, at[5], data[5]; } far_t;     /* in the order of wave_use(); at = the section in the data. load: which time a track was loaded */
static struct {
    u32 load;                       /* goes up with every track: another stick may have another one with the same number */
    u32 source, id;                 /* the track asked for last. Source: player (0 = this one), device, kind in one word */
    volatile u32 busy;              /* what is to be seen of that track has been asked for, or will be */
    volatile u32 fresh;             /* -> far_t the drawing task has not seen yet */
    far_t *now;                     /* the drawing task's */
} link;

static u32 swap(volatile u32 *p, u32 v)
{
    u32 sr, old;
    __asm__ volatile("stc sr,%0\n\tmov %0,r0\n\tor #0xF0,r0\n\tldc r0,sr\n\tnop\n\tnop\n\t"
                     "mov.l @%2,%1\n\tmov.l %3,@%2\n\tldc %0,sr\n\tnop\n\tnop"
                     : "=&r"(sr), "=&r"(old) : "r"(p), "r"(v) : "r0", "t", "memory");
    return old;
}
static void drop(u32 p) { if (p) ((void (*)(u32))FREE)(p); }
static void link_free(far_t *f)
{
    if (!f) return;
    for (int i = 0; i < 5; i++) drop(f->data[i]);
    drop((u32)f);
}

static int alike(const far_t *a, const far_t *b) { return a->id == b->id && a->source == b->source && a->load == b->load; }

/* two parts of one track into one, the first; the other is gone then */
static far_t *join(far_t *f, far_t *more)
{
    for (int i = 0; i < 5; i++) {
        if (f->data[i]) continue;
        f->data[i] = more->data[i]; f->at[i] = more->at[i];
        more->data[i] = 0;
    }
    link_free(more);
    return f;
}

/* one section, 0 if there is none; fails: the player does not answer such questions */
static u32 link_once(u32 player, far_t *f, int i, const char *tag, const char *ext, int *fails)
{
    typedef int ask_t(u32, u32, const char *, const char *, u32 *, u32 *, u32 *);
    u32 size = 0, data = 0, x = 0;
    if (((ask_t *)SECTION)(player, f->id, tag, ext, &size, &data, &x) < 0) { *fails = 1; size = 0; }
    f->data[i] = data;
    if (!in_ram(data) || size < 16u + 4u) return 0;
    u32 at = data + 4u;
    if (R32(at) != TAG(tag[0], tag[1], tag[2], tag[3]) || be32(at + 8u) > size - 4u) return 0;
    return f->at[i] = at;
}

/* the same, and once more if there is none. An XDJ-1000MK2 looks the answer up in a
 * copy of what it knows of the track, and that copy is not made anew when it has read
 * the file before: then it says there is nothing. It is after a question about another
 * track; the one before this one is there for sure */
static u32 link_ask(u32 player, far_t *f, int i, const char *tag, const char *ext, int *fails)
{
    static u32 source, id, before;
    if (f->source != source) { source = f->source; id = f->id; before = 0; }
    if (f->id != id) { before = id; id = f->id; }
    for (int again = 0; ; again = 1) {
        u32 at = link_once(player, f, i, tag, ext, fails);
        if (at || *fails || again) return at;
        drop(f->data[i]);
        f->id = before ? before : id == 1u ? 2u : 1u;
        if (!link_once(player, f, i, "PWVC", "2EX", fails) && !*fails) {        /* that one has no such file, and then the copy stays: */
            drop(f->data[i]);
            link_once(player, f, i, "PWV3", "EXT", fails);                      /* what every track has */
        }
        drop(f->data[i]);
        f->data[i] = f->at[i] = 0;
        f->id = id;
        if (*fails) return 0;
    }
}

static void mate_fetch(u32 server, u32 message);     /* mate.c */
static void cards_fetch(u32 server, u32 message);    /* cards.c */
static void art_fetch(u32 server, u32 message);      /* cover.c */
static void large_fetch(u32 server, u32 message);
static void large_end(void);

static void link_ours(u32 server, u32 message)      /* a message of our own */
{
    u32 type = R32(message + 36u);
    if (type == 99u) mate_fetch(server, message);
    else if (type == 98u) cards_fetch(server, message);
    else if (type == 96u) large_fetch(server, message);
    else art_fetch(server, message);
}

static void link_waves(u32 server, u32 none)        /* after the firmware's last question about a track */
{
    u32 source = link.source, id = link.id;
    int fails = 0;
    (void)none;
    link.load++;
    u32 player = ((u32 (*)(u32, u32 *))REACH)(server, &source);
    if (!player) return;
    int rgb = own(OWN_WAVE) == AS_RGB;
    for (int step = 0; step < 2 && !fails; step++) {
        far_t *f = (far_t *)((u32 (*)(u32))MALLOC)(sizeof *f), *old;
        if (!f) break;
        for (u32 i = 0; i < sizeof *f / 4u; i++) ((u32 *)f)[i] = 0;
        f->source = source; f->id = id; f->load = link.load;
        if (step != rgb) link_ask(player, f, 3, "PWV5", "EXT", &fails);
        else if (link_ask(player, f, 0, "PWV7", "2EX", &fails)) {
            link_ask(player, f, 1, "PWV6", "2EX", &fails);
            link_ask(player, f, 2, "PWVC", "2EX", &fails);
        } else if (!fails) link_ask(player, f, 4, "PWV4", "EXT", &fails);
        u32 done = f->at[rgb ? 3 : 0];
        old = (far_t *)swap(&link.fresh, 0);            /* not taken yet */
        if (old && alike(f, old)) f = join(f, old); else link_free(old);
        swap(&link.fresh, (u32)f);
        if (done) link.busy = 0;
    }
    drop(player);
}

/* in the task that talks to other players, in place of REQUEST; for tracks on this player's stick too */
int ui_link(u32 server, u32 message)
{
    u32 type = R32(message + 36u), source = R32(message + 44u);
    if (type - 96u < 4u) {
        SAFELY(IN_LINK, link_ours, server, message);
        if (type == 96u) large_end();
        return 0;
    }
    link.busy = ui_on == 1 && source & 255u;
    link.source = source; link.id = R32(message + 48u);
    int r = ((int (*)(u32, u32))REQUEST)(server, message);
    if (type == LAST && link.busy) { SAFELY(IN_LINK, link_waves, server, 0); link.busy = 0; }
    return r;
}

static u32 link_player(void) { return link.source & 255u; }

/* in the drawing task, once per picture: 1 = something new has come */
static int link_take(void)
{
    if (!link.fresh) return 0;
    far_t *f = (far_t *)swap(&link.fresh, 0);
    if (!f) return 0;
    if (link.now && alike(link.now, f)) { join(link.now, f); return 1; }
    link_free(link.now);
    link.now = f;
    return 1;
}
