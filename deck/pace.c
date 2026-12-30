/* pace.c -- 30 pictures a second in place of 20 (included by ui.c)
 *
 * The firmware's task for the screen draws a picture, sleeps until 50 ms are over since it began, and waits until the display
 * shows it. That one has 60 of its own a second: so every picture is there for three of them. Here it is two, wherever the
 * screen is ours, for ours takes little more than half the work of the original's.
 *
 * It asks for the time before and after it draws, and that goes through ui_time(). The second time we do the waiting: until the
 * display has taken the picture, and from there so long that the next one is ready shortly before it is due. Then we say that
 * 50 ms are over, and it goes on at once. When a picture takes too long, there are 20 a second again for a while: something
 * else needs the processor, and has to get it */
#define TIME      ((void (*)(u32 *))0x0958BE88u)    /* (t): t[1] = ms since power-on */
#define SLEEP     ((void (*)(u32))0x0958BECCu)      /* (ms) */
#define PASSED    ((void (*)(u32))0x09469B80u)      /* (ms): so long has it been, for all that blinks, moves or goes away by itself */
#define CLOCK     0x0CFCCED8u                       /* the same time, to be read at once */
#define WAITING   0x13BC8570u                       /* 1: a picture is ready, and the display has not taken it yet */
#define SLOW      50u                               /* ms from picture to picture, as the firmware has it */
#define READY     26u                               /* ms after a picture was taken the next one is to be ready: it is due after 33 */
#define LONGEST   17u                               /* ms a picture may take: about half of the time stays free for all else */
#define CALM      40u                               /* so many pictures at the old pace after one that took longer */
static struct { u32 drawn, begun, took, calm, last, part; } pace;
static u32 ticks;                                   /* 20 of them a second, whatever the pace: what is counted in pictures of 50 ms */

/* before a picture: the firmware always says 50 here */
void ui_passed(u32 ms)
{
    u32 now = R32(CLOCK), d = now - pace.last;
    pace.last = now;
    pace.drawn = 1;
    if (d > ms) d = ms;                             /* it may have been away for long: that never counted */
    pace.part += d;
    if (pace.part >= SLOW) { pace.part -= SLOW; ticks++; }
    PASSED(d);
}

/* in place of what tells the time, called before a picture and after it */
void ui_time(u32 *t)
{
    TIME(t);
    if (!pace.drawn) { pace.begun = t[1]; return; }
    pace.drawn = 0;
    u32 took = t[1] - pace.begun;
    if (took > LONGEST) pace.calm = CALM; else if (pace.calm) pace.calm--;
    pace.took = took >= pace.took || !pace.took ? took : pace.took - 1u;       /* the longest of late */
    if (pace.calm || pace.took > LONGEST || !screen_now()) return;             /* the firmware sleeps as it always did */
    for (u32 i = 0; R32(WAITING) && i < 20u; i++) SLEEP(1);
    SLEEP(READY - pace.took);
    t[1] = pace.begun + SLOW;
}
