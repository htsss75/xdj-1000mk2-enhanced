/* heap.c -- memory that is given back at a moment when it must not be (part of ui.c).
 *
 * All tasks take their memory from one heap, whose lists only the one who has its lock may change. When a track goes, though, the
 * firmware holds all tasks still and gives the track's memory back meanwhile. The lock is refused then, the firmware does not look,
 * and changes the lists all the same: perhaps those that another task, held still in the middle of it, has just begun to change.
 * From then on a place can have two owners. The player may stop for it much later, anywhere. It is so in the original as well.
 *
 * ui_give() comes in place of the function that gives memory back. Refused, it puts the memory aside; the next one who gives something
 * back and gets the lock gives that back too. What is aside is linked through its first word, and its end mark is changed: given back
 * a second time meanwhile, it is not taken for good, just as in the heap itself. */
#define HEAP_LOCK   0x0958D478u     /* (lock, how long; -1 for ever) -> 0: it is ours */
#define HEAP_UNLOCK 0x0958D6BCu     /* (lock) */
#define HEAP_GIVE   0x0942FD6Eu     /* (heap, memory): the firmware's, lock and all */
#define HEAP_GIVEN  0x0942FC00u     /* (heap, the word its list begins with, memory): what that does once it has the lock */
#define HEAP_READY  0x494E4954u
#define END_MARK    0x48454150u     /* the last word of what is somebody's; the first, before the memory, is its size, both included */
#define ASIDE_MARK  0x4C415445u
typedef struct { u32 from, to, free, size, left, pieces, ready, mistakes, lock; } heap_t;

u32 ui_late[3];                     /* what is aside, how often something was put there, how often it was given back */

static volatile u32 *heap_end(u32 m) { return (volatile u32 *)(m - 8u + R32(m - 4)); }

void ui_give(volatile heap_t *h, u32 m)
{
    if (h->ready != HEAP_READY || !h->lock || (m & 3u) || m < h->from + 4u || m >= h->from + h->size) {
        ((void (*)(volatile heap_t *, u32))HEAP_GIVE)(h, m);
        return;
    }
    void (*given)(volatile heap_t *, volatile u32 *, u32) = (void (*)(volatile heap_t *, volatile u32 *, u32))HEAP_GIVEN;
    if (((int (*)(u32, u32))HEAP_LOCK)(h->lock, ~0u) == 0) {
        for (u32 a = swap(&ui_late[0], 0), next; a; a = next) {
            next = R32(a);
            *heap_end(a) = END_MARK;
            given(h, &h->free, a);
            ui_late[2]++;
        }
        given(h, &h->free, m);
        ((int (*)(u32))HEAP_UNLOCK)(h->lock);
        return;
    }
    u32 size = R32(m - 4), sr;
    if ((size & 3u) || size < 12u || size > h->from + h->size - (m - 4u) || *heap_end(m) != END_MARK) {
        h->mistakes++;              /* not the start of what somebody has: the firmware counts that too, and leaves it */
        return;
    }
    __asm__ volatile("stc sr,%0\n\tmov %0,r0\n\tor #0xF0,r0\n\tldc r0,sr\n\tnop\n\tnop" : "=r"(sr) : : "r0", "t", "memory");
    *heap_end(m) = ASIDE_MARK;
    R32(m) = ui_late[0]; ui_late[0] = m; ui_late[1]++;
    __asm__ volatile("ldc %0,sr\n\tnop\n\tnop" : : "r"(sr) : "t", "memory");
}
