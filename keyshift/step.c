/* SPDX-License-Identifier: GPL-2.0-or-later */
/* step.c -- the sound processor's program, MASTER TEMPO's step only, on the emulator's core, for tests/test_keyshift.py:
 *
 *   step PROGRAM SOURCE OUT < script     PROGRAM: 0xC0000000 on; SOURCE: frames of two floats; OUT: the frames it hands on
 *
 * A line of the script is "STEPS SPEED SHIFT": so many steps at that speed (1048576 = as recorded) and shift. Prints per step
 * "step, frames taken, cycles, and those of them in its own code". The spectrum part is left out: it does not touch the frames. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "c66x.h"

enum { L2 = 0x11800000, SHARED = 0x80000000u, SDRAM = 0xC0000000u, STEP = 0xC001CD20u, COPY = 0xC004FEB8u, SPECTRUM = 0xC0013680u,
       FIFO = 0x1182A868, SHIFT = 0x1182D078, DP = 0x11838000, STACK = 0x1183F000, BACK = 0x11830000 };
static uint8_t l2[0x40000], shared[0x20000], sdram[0x1000000];
static FILE *out;
static uint64_t ours, before;

static uint8_t *at(uint32_t a)
{
    if (a - L2 < sizeof l2) return l2 + (a - L2);
    if (a - SHARED < sizeof shared) return shared + (a - SHARED);
    if (a - SDRAM < sizeof sdram) return sdram + (a - SDRAM);
    fprintf(stderr, "address %08x\n", a); exit(1);
}
static void w32(uint32_t a, uint32_t v) { memcpy(at(a), &v, 4); }
static int back(c66x_core *c) { c66x_set_pc(c, c66x_get_reg(c, 32 + 3)); return 0; }
static int stop(c66x_core *c, void *o) { (void)c; (void)o; return 1; }
static int spectrum(c66x_core *c, void *o) { (void)o; return back(c); }

/* a4 channel, a6 bytes at a time, b6 so many, a8 -> b8 left, a10 -> b10 right. Channel 4, 5: a hop's frames go on */
static int copy(c66x_core *c, void *o)
{
    uint32_t n = c66x_get_reg(c, 6) * c66x_get_reg(c, 38), l = c66x_get_reg(c, 8), r = c66x_get_reg(c, 10);
    uint32_t to = c66x_get_reg(c, 40), to2 = c66x_get_reg(c, 42);
    (void)o;
    memmove(at(to), at(l), n); memmove(at(to2), at(r), n);
    c66x_invalidate(c, to, n); c66x_invalidate(c, to2, n);
    if (l == SHARED) for (uint32_t i = 0; i < n; i += 4) { fwrite(at(to) + i, 1, 4, out); fwrite(at(to2) + i, 1, 4, out); }
    return back(c);
}

static void trace(c66x_core *c, void *o, uint32_t pc)
{
    static int in; uint64_t now = c66x_get_cycle(c);
    (void)o;
    if (in) ours += now - before;
    in = pc >= 0xC0059080u && pc < 0xC005A000u; before = now;
}

int main(int n, char **v)
{
    if (n != 4) return 2;
    FILE *p = fopen(v[1], "rb"), *s = fopen(v[2], "rb");
    out = fopen(v[3], "wb");
    if (!p || !s || !out || !fread(sdram, 1, sizeof sdram, p)) return 1;
    c66x_core *c = c66x_new(NULL);
    c66x_map_ram(c, L2, sizeof l2, l2); c66x_map_ram(c, SHARED, sizeof shared, shared); c66x_map_ram(c, SDRAM, sizeof sdram, sdram);
    c66x_reset(c, STEP);
    c66x_hook_pc(c, BACK, stop, NULL); c66x_hook_pc(c, COPY, copy, NULL); c66x_hook_pc(c, SPECTRUM, spectrum, NULL);
    c66x_set_trace(c, trace, NULL);
    long steps; unsigned speed, state = 0; int shift;
    static uint8_t fifo[256 * 8]; size_t full = 0;
    while (scanf("%ld %u %d", &steps, &speed, &shift) == 3)
        for (; steps > 0; steps--) {
            full += fread(fifo + full, 1, sizeof fifo - full, s);
            memcpy(at(FIFO), fifo, sizeof fifo);
            w32(DP + 748, speed); w32(SHIFT, (uint32_t)(uint16_t)shift << 16);
            uint16_t h = (uint16_t)state; memcpy(at(DP + 1018), &h, 2);
            c66x_set_reg(c, 32 + 14, DP); c66x_set_reg(c, 32 + 15, STACK); c66x_set_reg(c, 32 + 3, BACK);
            /* what is kept for the caller has to be there afterwards */
            for (unsigned r = 10; r < 16; r++) { c66x_set_reg(c, r, 0xA0000000u + r); if (r < 14) c66x_set_reg(c, 32 + r, 0xB0000000u + r); }
            c66x_set_pc(c, STEP);
            uint64_t t = c66x_get_cycle(c), ran; ours = 0;
            c66x_stop why = c66x_step(c, 2000000, &ran);
            if (why != C66X_STOP_HOOK) { printf("stopped: %d at %08x\n", why, c66x_get_pc(c)); return 3; }
            for (unsigned r = 10; r < 16; r++)
                if (c66x_get_reg(c, r) != 0xA0000000u + r || (r < 14 && c66x_get_reg(c, 32 + r) != 0xB0000000u + r)) { printf("register %u\n", r); return 4; }
            if (c66x_get_reg(c, 47) != STACK || c66x_get_reg(c, 46) != DP) { printf("stack\n"); return 4; }
            uint32_t took = c66x_get_reg(c, 4) & 0xFFFF;
            printf("%u %u %llu %llu\n", state, took, (unsigned long long)(c66x_get_cycle(c) - t), (unsigned long long)ours);
            if (took * 8 > full) { printf("too many\n"); return 5; }
            memmove(fifo, fifo + took * 8, full - took * 8); full -= took * 8;
            state = (state + 1) % 32;
        }
    fclose(out);
    return 0;
}
