/* dspload.c -- change words of the sound processor's program while it runs. Emulator only: tryui.py puts this in the way of the
 * function that sends the tempo, once. On a player the program would not be seen to change: it is read through a cache. There the
 * words have to be right before the main processor sends the program, at power-on.
 *
 * After it in memory: state (0 not yet, 1 done, 2 something else was there), then {address, words, those that were there,
 * the new ones}, up to an address 0. */
typedef unsigned u32;
#define R32(a)    (*(volatile u32 *)(a))
#define ADDRESS   0xB8040000u           /* the sound processor's host port */
#define DATA      0xB80C0000u
#define TAKE      0x0931A6BCu           /* (): the port is ours */
#define PORT      0x0B5E4A94u           /* +8 whose it is, +20 taken */
#define GIVE      0x0958D6BCu           /* (that) */
#define SENDTEMPO 0x0931B392u

extern u32 list[];

__attribute__((section(".entry"))) int load(u32 *block)
{
    if (!list[0]) {
        u32 *p = list + 1, ok = 1;
        ((void (*)(void))TAKE)();
        for (; p[0]; p += 2 + 2 * p[1])
            for (u32 i = 0; i < p[1]; i++) { R32(ADDRESS) = p[0] + 4 * i; if (R32(DATA) != p[2 + i]) ok = 0; }
        for (p = list + 1; ok && p[0]; p += 2 + 2 * p[1])
            for (u32 i = 0; i < p[1]; i++) { R32(ADDRESS) = p[0] + 4 * i; R32(DATA) = p[2 + p[1] + i]; }
        R32(PORT + 20) = 0;
        ((void (*)(u32))GIVE)(R32(PORT + 8));
        list[0] = ok ? 1 : 2;
    }
    return ((int (*)(u32 *))SENDTEMPO)(block);
}
