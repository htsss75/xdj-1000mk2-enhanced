/* sound.c -- a "stop" that the sound processor has lost (part of ui.c).
 *
 * To load a track, the main processor tells the sound processor to stop, waits until it has, and sends "load". When the sound
 * processor runs out of music, though, it waits by itself, and goes on by itself once there is some again: it looks whether it waits,
 * does a few other things, then writes that it goes on. A "stop" that is taken between the two is written over. It has been answered,
 * so nobody says it again, and "load" is only taken by a sound processor that has stopped. The main processor asks for two seconds
 * whether it has been taken. Then, depending on where it was in the loading, it says that the track cannot be played, though nothing
 * is wrong with it, or asks on without an end: the player stays at "Now loading", without sound, until it is switched off.
 * It is so in the original's program. In our emulator it came up twice, in thousands of tracks changed as fast as a hand can.
 *
 * ui_taken() comes in place of that question, in the eleven places where a "load" is sent. It is asked every 2 ms, and only while
 * somebody waits for the answer. When a third of a second has gone by and the sound processor does not mean to stop, it is told to
 * stop once more. Then it takes the "load", and the track comes. */
#define TAKEN      0x0931B7DAu      /* () -> the command that is still to be taken, 0: none */
#define SOUND_READ 0x0931A840u      /* (address in the sound processor's memory) -> the word there */
#define SOUND_SAY  0x0931A8A4u      /* (address, word) */
#define SOUND_STOP 0x11837620u      /* what it is to do: 1 = stop. It puts 0 there when it has */
#define SOUND_WILL 0x11837678u      /* what it means to do, as it says itself. 1: stop, 7: wait for more music, 8: go on after that */
#define LOAD_IT    2                /* the command */

u32 ui_stopped;                     /* how often that was needed */

int ui_taken(void)
{
    static u32 since, asked;
    u32 (*look)(u32) = (u32 (*)(u32))SOUND_READ;
    int left = ((int (*)(void))TAKEN)();
    u32 now = R32(CLOCK);
    if (left != LOAD_IT || now - asked > 100u) since = now;     /* nothing to wait for, or another wait than the last time */
    asked = now;
    if (now - since < 300u) return left;
    since = now;
    if (look(SOUND_WILL) != 1u && !look(SOUND_STOP)) { ((void (*)(u32, u32))SOUND_SAY)(SOUND_STOP, 1); ui_stopped++; }
    return left;
}
