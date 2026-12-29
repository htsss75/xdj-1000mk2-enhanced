/* rescue.c -- what happens when the processor cannot go on in our code (part of ui.c).
 *
 * A word read from an odd address, an instruction that is none: the processor jumps to one place, and what the firmware has
 * there writes down where it was and stops everything, sound included, until the power is switched off. For its own mistakes
 * that stays so. For ours there is a way out: ui_safely() (entry.S) notes where it was called before it calls a function of
 * ours, and ui_fault(), which now comes first at that one place, goes back there. The task that made the mistake goes on as if
 * ours had returned, the other tasks have not noticed anything, the track plays on, and from then on all screens and keys are the
 * original's (ASIDE), until the player is switched off.
 *
 * The firmware's reading of a track's analysis files goes through it too, see ui_read() in ui.c: a damaged file may still have a way
 * to stop the player that our checks do not know. Then that file is one that could not be read.
 *
 * What it cannot help with: a wrong number written into the firmware's memory, and a loop that never ends. */
enum { IN_PAINT, IN_WAVE, IN_REPORT, IN_KEYS, IN_TOUCH, IN_PAD, IN_LINK, IN_LOAD, WAYS_OUT = IN_LOAD + 4 };     /* one task each; loading: whoever comes */
static u32 way_out[WAYS_OUT];       /* its stack at that moment, 0: it is not in ours */
int ui_safely(u32 *way, void (*f)(u32, u32), u32 a, u32 b);        /* 1: it could not go on */
#define SAFELY(way, f, a, b) ui_safely(&way_out[way], (f), (u32)(a), (u32)(b))

void ui_loader(u32 files, u32 none);
static struct { u32 file, folder, room; } loader_left[WAYS_OUT - IN_LOAD];     /* what it had open and taken; file 0: nothing */
#define LOADERS 616u                /* what the loader has on the stack, and ui_loader() above it */
#define ITS_FILE   120u             /* below where ui_safely() had the stack: the file the loader has open, */
#define ITS_FOLDER 228u             /* the folder it goes through, */
#define ITS_ROOM   452u             /* and the memory for a path */
#define IN_FILE 0x09453DBAu         /* where the function returns to that reads all parts of that file */

/* how often, then of the last one: what (the processor's number for it), where, from where it was called, its stack, in which of the above */
u32 ui_rescued[6];

/* what the firmware's code at the one place has noted */
#define FAULT(i) R32(0x0D737D58u + 4u * (i))
enum { F_PR, F_STACK, F_WHERE, F_STATUS, F_WHAT };
extern u8 ui_out[];                 /* where to go on, on that stack: the end of ui_safely(), or of what the exFAT layer has for that */
u32 ui_back;
/* that layer has a stack of its own, and its own way out: that read has failed, and from then on it writes nothing to the stick */
#define EXFAT       0x0A050000u     /* {'EF01', ..., +24 -> its caller's stack, +28 where to go on}, see exfat/entry.S */
#define EXFAT_STACK 0x0A07E000u
/* the tasks' stacks: the firmware's list of them, for its own check */
#define NSTACKS  0x0D737D40u
#define STACKS   0x0D737DECu       /* {where it begins, task, name[24], lost} */
#define UTILITY_TEXT 0xA9BEB692u    /* "Ver %s E1", see tools/bootscreen.py; zeros after it */

static u32 stack_of(u32 at)
{
    u32 best = 0, n = R32(NSTACKS);
    for (u32 i = 0; i < n && i < 100u; i++) {
        u32 begin = R32(STACKS + 36u * i) & 0x1FFFFFFFu;
        if (begin <= at && begin > best) best = begin;
    }
    return best;
}

static void note(u32 which)
{
    ui_rescued[0]++;
    ui_rescued[1] = FAULT(F_WHAT); ui_rescued[2] = FAULT(F_WHERE); ui_rescued[3] = FAULT(F_PR); ui_rescued[4] = FAULT(F_STACK); ui_rescued[5] = which;
}

/* the processor has stopped the task and all interrupts: short, and nothing that could go wrong again. The stack to go back to, or 0:
 * it was not in ours, or in an interrupt */
u32 ui_rescue(void)
{
    u32 at = FAULT(F_STACK), found = WAYS_OUT;
    if (FAULT(F_STATUS) & 0x100000F0u) return 0;
    if ((at & 0x1FFFFFFFu) - EXFAT_STACK < 0x2000u && R32(EXFAT) == 0x31304645u && R32(R32(EXFAT + 24u))) {
        note(WAYS_OUT);
        ui_back = R32(EXFAT + 28u);
        return R32(R32(EXFAT + 24u));
    }
    ui_back = (u32)ui_out;
    u32 stack = stack_of(at & 0x1FFFFFFFu);
    for (u32 i = 0; i < WAYS_OUT; i++)
        if (way_out[i] >= at && stack_of(way_out[i] & 0x1FFFFFFFu) == stack && (found == WAYS_OUT || way_out[i] < way_out[found])) found = i;
    if (!stack || found == WAYS_OUT) return 0;
    note(found);
    if (found >= IN_LOAD) {                                     /* the firmware's own mistake, over a damaged file: ours can stay */
        u32 way = way_out[found];
        loader_left[found - IN_LOAD].file = 0;
        for (u32 s = at; s < way - LOADERS; s += 4) {
            if ((R32(s) & 0x1FFFFFFFu) != IN_FILE) continue;
            loader_left[found - IN_LOAD].file = R32(way - ITS_FILE);
            loader_left[found - IN_LOAD].folder = R32(way - ITS_FOLDER);
            loader_left[found - IN_LOAD].room = R32(way - ITS_ROOM);
        }
        return way;
    }
    ui_on = ASIDE;
    if (R32(UTILITY_TEXT + 2u) == 0x73252072u) {               /* "r %s": UTILITY shows where, for whoever is to find out why */
        for (u32 i = 0; i < 8u; i++) {
            u32 d = ui_rescued[2] >> (28u - 4u * i) & 15u;
            R8(UTILITY_TEXT + 10u + i) = (u8)(d + (d < 10u ? '0' : 'A' - 10));
        }
        R8(UTILITY_TEXT + 9u) = ' ';
    }
    return way_out[found];
}
