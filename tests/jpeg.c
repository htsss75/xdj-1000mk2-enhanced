/* deck/jpeg.c on the computer: jpeg FILE...        a line for each: "w h" and the colours as hex, or "no"
 *                              jpeg damage N FILE...    N damaged copies of each; the compiler's checks end the program at the first mistake */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
#include "../deck/jpeg.c"

static u8 *load(const char *name, u32 *n)
{
    FILE *f = fopen(name, "rb");
    if (!f) exit(2);
    fseek(f, 0, SEEK_END); *n = (u32)ftell(f); rewind(f);
    u8 *d = malloc(*n);                 /* of exactly that size: a step beyond is seen */
    if (fread(d, 1, *n, f) != *n) exit(2);
    fclose(f);
    return d;
}

int main(int argc, char **argv)
{
    u32 n, w, h;
    u16 *o = malloc(JPEG_MOST * JPEG_MOST * 2);
    int damage = argc > 3 && !strcmp(argv[1], "damage"), tries = damage ? atoi(argv[2]) : 0, came = 0;
    for (int i = damage ? 3 : 1; i < argc; i++) {
        u8 *d = load(argv[i], &n);
        if (!damage) {
            if (!jpeg(d, n, o, JPEG_MOST * JPEG_MOST, &w, &h)) { puts("no"); continue; }
            printf("%u %u ", w, h);
            for (u32 k = 0; k < w * h; k++) printf("%04x", o[k]);
            puts("");
        } else for (int t = 0; t < tries; t++) {
            srand((unsigned)(t * 7919 + i));
            u32 m = rand() % 4 ? n : 1u + (u32)rand() % n, changes = 1u + (u32)rand() % 8u;
            u8 *c = malloc(m);
            memcpy(c, d, m);
            for (u32 k = 0; k < changes; k++) c[rand() % 3 ? (u32)rand() % (m < 700u ? m : 700u) : (u32)rand() % m] = (u8)(rand() % 3 ? rand() : 255);    /* mostly in the tables at its start */
            came += jpeg(c, m, o, JPEG_MOST * JPEG_MOST, &w, &h);
            free(c);
        }
        free(d);
    }
    if (damage) printf("%d of them made a picture\n", came);
    return 0;
}
