/* SPDX-License-Identifier: GPL-2.0-only
 * Copyright (C) 2026 Hervé Tran. See the LICENSE file in the folder above. */
/* faults - the exFAT layer on this computer, on a stick that fails.
 *
 *   faults IMAGE SEED ROUNDS      IMAGE: an exFAT volume without a partition table
 *
 * Each round works on its own copy of the image, in memory. A small FAT driver stands for the player: it reads files, makes
 * them longer, writes over them, makes new ones, deletes some, all through the layer, while reads, writes and allocations
 * fail now and then, or everything does from some moment on (the stick was pulled). Then the stick goes in again, without
 * failures, and is read as exFAT:
 *   - what the layer said was saved is there, and every file that was not being written is as it was;
 *   - no two files share a cluster, and the bitmap knows every cluster in use;
 *   - a read that worked gave the right bytes, before and after the ones that failed;
 *   - all memory was given back.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/x2w.h"

#define SS 512u
#define MAXF 4000
#define DIE(...) (printf("round %u (seed %u): ", g_round, g_seed), printf(__VA_ARGS__), printf("\n"), exit(1))

static unsigned g_round, g_seed;
static uint8_t *g_img, *g_cur;                  /* the image; this round's copy */
static uint32_t g_secs;
static uint32_t p_rd, p_wr, p_al;               /* how often each fails, of 65536 */
static long g_left;                             /* reads and writes until the stick is pulled; < 0: never */
static uint32_t n_rd, n_wr, n_al, n_pull, n_ops, n_bad;
static long g_mem, g_blocks, g_cap;

static uint32_t rnd(uint32_t n) {
    static uint64_t s;
    if (!n) { s = g_seed * 0x9E3779B97F4A7C15ull + 1; return 0; }
    s ^= s << 13; s ^= s >> 7; s ^= s << 17;
    return (uint32_t)((s >> 20) % n);
}
static int gone(void) { if (!g_left) return 1; if (g_left > 0) g_left--; return 0; }

/* ---- the stick, and memory ---- */
static int st_read(void *c, uint32_t lba, uint32_t n, void *b) {
    (void)c;
    if (gone()) return -1;
    if (rnd(65536) < p_rd) { memset(b, 0xA5, n * SS); n_rd++; return -1; }
    if ((uint64_t)lba + n > g_secs) DIE("read past the end: %u + %u", lba, n);
    memcpy(b, g_cur + (size_t)lba * SS, n * SS);
    return 0;
}
static int st_write(void *c, uint32_t lba, uint32_t n, const void *b) {
    (void)c;
    if (gone()) return -1;
    if (rnd(65536) < p_wr) { n_wr++; return -1; }
    if ((uint64_t)lba + n > g_secs) DIE("write past the end: %u + %u", lba, n);
    memcpy(g_cur + (size_t)lba * SS, b, n * SS);
    return 0;
}
static void *m_alloc(void *c, uint32_t n) {
    size_t *p;
    (void)c;
    if (g_mem + n > g_cap) return 0;
    if (rnd(65536) < p_al) { n_al++; return 0; }
    p = malloc(n + 16); p[0] = n; g_mem += n; g_blocks++;
    memset(p + 2, 0xC3, n);
    return p + 2;
}
static void m_free(void *c, void *q) { size_t *p = (size_t *)q - 2; (void)c; g_mem -= p[0]; g_blocks--; free(p); }

typedef struct { exfat_vol v; uint8_t a[SS], b[SS]; x2f_t *x; x2w_t *w; } mnt;
static int mount(mnt *m) {                      /* as probe() in xdj_exfat.c does it */
    x2f_mem mem = { m_alloc, m_free, 0 };
    memset(m, 0, sizeof *m);
    if (exfat_mount(&m->v, st_read, 0, 0, m->a, m->b, SS)) return -1;
    if (x2f_open(&m->x, &m->v, &mem, 4096u << rnd(5))) return -1;
    x2f_set_record_cap(m->x, 300 * 1024);
    if (rnd(3)) x2f_set_body_cap(m->x, 256u << rnd(6));
    if (x2w_open(&m->w, m->x, &m->v, &mem, st_write, 0)) { x2f_close(m->x); return -1; }
    return 0;
}
static void unmount(mnt *m) { x2w_close(m->w); x2f_close(m->x); }

/* ---- what is on the stick: read as exFAT, without failures ---- */
typedef struct { char path[600]; uint8_t *d; uint32_t n; int dir, unsure; } file;
static file g_f[MAXF], g_g[MAXF];
static int g_n;
static uint16_t *g_own;                         /* cluster -> who, + 1 */

static int bit(exfat_vol *v, uint32_t c) {
    static uint32_t first;
    static uint8_t *of;
    if (of != g_cur || !first) {
        const uint8_t *e = g_cur + ((size_t)v->heap_lba + ((size_t)(v->root_cluster - 2) << v->cluster_shift)) * SS;
        while (e[0] != 0x81) e += 32;
        first = e[20] | e[21] << 8 | e[22] << 16 | (uint32_t)e[23] << 24;
        of = g_cur;
    }
    return g_cur[((size_t)v->heap_lba + ((size_t)(first - 2) << v->cluster_shift)) * SS + ((c - 2) >> 3)] >> ((c - 2) & 7) & 1;
}
static void own(exfat_vol *v, const exfat_node *n, int who, const char *path, int strict) {
    uint32_t cs = v->cluster_size, k = (uint32_t)((n->size + cs - 1) / cs), c = n->first_cluster, i, raw;
    for (i = 0; i < k; i++) {
        if (c < 2 || c - 2 >= v->cluster_count) { if (strict) DIE("%s: its chain leaves the stick", path); return; }
        if (strict && !bit(v, c)) DIE("%s: cluster %u is in use but free in the bitmap", path, c);
        if (strict && g_own[c] && g_own[c] - 1 != who) DIE("%s: shares cluster %u with %s", path, c, g_g[g_own[c] - 1].path);
        if (strict) g_own[c] = (uint16_t)(who + 1);
        if (n->no_fat_chain) c++;
        else { if (exfat_fat_entry(v, c, &raw)) return; c = raw; }
    }
}
static file *find(file *f, int n, const char *path) {
    int i;
    for (i = 0; i < n; i++) if (f[i].path[0] && !strcmp(f[i].path, path)) return &f[i];
    return 0;
}
static void scan(exfat_vol *v, const exfat_node *dir, const char *path, file *out, int *n, int data) {
    exfat_dir d;
    exfat_dirent e;
    int r;
    if (exfat_opendir(v, dir, &d)) DIE("%s: cannot be listed", path);
    while ((r = exfat_readdir(&d, &e)) == 1) {
        file *f = &out[*n], *was;
        char name[800];
        if (*n >= MAXF) DIE("too many files");
        exfat_utf16_to_utf8(e.name16, e.name_len, name, sizeof name);
        if (snprintf(f->path, sizeof f->path, "%s/%s", path, name) >= (int)sizeof f->path) DIE("path too long");
        f->dir = (e.node.attr & EXFAT_ATTR_DIR) != 0; f->n = (uint32_t)e.node.size; f->unsure = 0;
        was = data ? find(g_f, g_n, f->path) : 0;
        own(v, &e.node, *n, f->path, !data || (was && !was->unsure));
        (*n)++;
        if (f->dir) { f->d = 0; f->n = 0; scan(v, &e.node, f->path, out, n, data); continue; }
        f->d = malloc(f->n + 1);
        { exfat_file h; exfat_fopen_node(v, &e.node, &h);
          if (exfat_fread(&h, f->d, f->n) != (int32_t)f->n) { if (was && was->unsure) f->n = 0; else DIE("%s: cannot be read", f->path); } }
    }
    if (r < 0) DIE("%s: listing it fails", path);
}
static int read_all(file *out, int data) {
    exfat_vol v; uint8_t a[SS], b[SS]; exfat_node root; int n = 0;
    uint32_t r = p_rd, w = p_wr; long l = g_left;
    p_rd = p_wr = 0; g_left = -1;
    if (exfat_mount(&v, st_read, 0, 0, a, b, SS)) DIE("no exFAT volume");
    memset(g_own, 0, (v.cluster_count + 2) * 2);
    exfat_root(&v, &root);
    scan(&v, &root, "", out, &n, data);
    p_rd = r; p_wr = w; g_left = l;
    return n;
}

/* ---- the player's side: a small FAT driver over the layer ---- */
static mnt M;
static uint32_t Sd, vspc, hint;
static const char *g_at = "";                    /* what the player is doing */
static int g_err;                               /* a write failed since this was cleared */

static int vr(uint32_t lba, uint32_t n, void *b) {      /* the player reads again when a read fails; 0 = got it */
    uint32_t r = p_rd, a = p_al;
    int i, k;
    for (i = 0; i < 40; i++) if (!x2w_read(M.w, lba, n, b)) return 0;
    p_rd = p_al = 0;                            /* the stick and the memory are well again: now it has to work */
    k = x2w_read(M.w, lba, n, b);
    p_rd = r; p_al = a;
    if (k && g_left) DIE("sector %u cannot be read, though nothing fails any more: %d", lba, k);
    return k;
}
static void vw(uint32_t lba, uint32_t n, const void *b) { if (!g_err && x2w_write(M.w, lba, n, b)) g_err = 1; }
static uint32_t lb(uint32_t c) { return Sd + (c - 2) * vspc; }
static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static void wr32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static uint32_t fat(uint32_t c) {               /* 0xFFFFFFFF: gone */
    uint8_t s[SS];
    if (vr(32 + (c >> 7), 1, s)) return 0xFFFFFFFFu;
    return rd32(s + 4 * (c & 127)) & 0x0FFFFFFF;
}
static void fat_set(const uint32_t *c, const uint32_t *v, int n) {      /* entries, sector by sector, in both FATs */
    uint32_t F = x2f_fat_sectors(M.x), at;
    uint8_t s[SS];
    int i, j;
    for (i = 0; i < n && !g_err; i = j) {
        at = c[i] >> 7;
        if (vr(32 + at, 1, s)) { g_err = 1; return; }
        for (j = i; j < n && c[j] >> 7 == at; j++) wr32(s + 4 * (c[j] & 127), v[j]);
        vw(32 + at, 1, s); vw(32 + F + at, 1, s);
    }
}
typedef struct { uint32_t dir, lba, slot, first, size; uint8_t attr; int lfn; char path[600]; } ent;
static ent g_e[MAXF];
static int g_en;

static int list(uint32_t c, const char *path) { /* every entry below, by the player's view; 0 = ok */
    uint8_t *b = malloc(vspc * SS);
    uint16_t nm[260];
    int have = 0, nl = 0, end = 0;
    uint32_t s, k, c0 = c;
    while (!end && c >= 2 && c < 0x0FFFFFF0) {
        if (vr(lb(c), vspc, b)) { free(b); return -1; }
        for (s = 0; s < vspc && !end; s++) for (k = 0; k < 16; k++) {
            const uint8_t *q = b + s * SS + 32 * k;
            ent *e;
            char name[800];
            if (!q[0]) { end = 1; break; }
            if (q[0] == 0xE5) { have = 0; continue; }
            if (q[11] == 0x0F) {
                static const uint8_t P[13] = { 1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30 };
                int o = (q[0] & 0x1F) - 1, i;
                if (q[0] & 0x40) { memset(nm, 0, sizeof nm); nl = o + 1; }
                for (i = 0; i < 13; i++) { uint16_t u = (uint16_t)(q[P[i]] | q[P[i] + 1] << 8); nm[13 * o + i] = u == 0xFFFF ? 0 : u; }
                have = 1; continue;
            }
            if (q[11] & 8 || q[0] == '.') { have = 0; continue; }
            if (g_en >= MAXF) DIE("too many entries");
            e = &g_e[g_en];
            if (have) { int l = 0; while (nm[l]) l++; exfat_utf16_to_utf8(nm, l, name, sizeof name); }
            else {
                int i, l = 0;
                for (i = 0; i < 8 && q[i] != ' '; i++) name[l++] = (char)((q[12] & 8) && q[i] >= 'A' && q[i] <= 'Z' ? q[i] + 32 : q[i]);
                if (q[8] != ' ') { name[l++] = '.'; for (i = 8; i < 11 && q[i] != ' '; i++) name[l++] = (char)((q[12] & 16) && q[i] >= 'A' && q[i] <= 'Z' ? q[i] + 32 : q[i]); }
                name[l] = 0;
            }
            snprintf(e->path, sizeof e->path, "%s/%s", path, name);
            e->dir = c0; e->lba = lb(c) + s; e->slot = k; e->attr = q[11]; e->lfn = have ? nl : 0; have = 0;
            e->first = (uint32_t)(q[20] | q[21] << 8) << 16 | (uint32_t)(q[26] | q[27] << 8); e->size = rd32(q + 28);
            g_en++;
        }
        if (!end) c = fat(c);
    }
    free(b);
    return c == 0xFFFFFFFFu ? -1 : 0;
}
static int list_all(void) {
    int i;
    g_en = 0;
    if (list(2, "")) return -1;
    for (i = 0; i < g_en; i++) if ((g_e[i].attr & 16) && list(g_e[i].first, g_e[i].path)) return -1;
    return 0;
}
static int same_as(const ent *e, const file *f) {       /* the file as the player reads it; 0 = the stick is gone */
    uint32_t c = e->first, at = 0, cs = vspc * SS;
    uint8_t *b = malloc(cs);
    if (e->size != f->n) DIE("%s: %u bytes, not %u", e->path, e->size, f->n);
    while (at < f->n) {
        uint32_t left = f->n - at < cs ? f->n - at : cs;
        if (c < 2 || c >= 0x0FFFFFF0) DIE("%s: the player's chain ends at %u", e->path, at);
        if (vr(lb(c), (left + SS - 1) / SS, b)) { free(b); return 0; }
        if (memcmp(b, f->d + at, left)) { uint32_t q = 0; while (b[q] == f->d[at + q]) q++; DIE("%s: other bytes at %u of %u: %02x, not %02x (cluster %u, %s, failures %u %u %u)", e->path, at + q, f->n, b[q], f->d[at + q], c, g_at, p_rd, p_wr, p_al); }
        at += left;
        if (at < f->n && (c = fat(c)) == 0xFFFFFFFFu) { free(b); return 0; }
    }
    free(b);
    return 1;
}
static uint32_t take(uint32_t from) {           /* a free cluster */
    uint32_t c;
    for (c = from; c < x2f_fend(M.x); c++) { uint32_t v = fat(c); if (!v) return c; if (v == 0xFFFFFFFFu) return 0; }
    return 0;
}
static void entry(const ent *e, uint32_t first, uint32_t size) {
    uint8_t s[SS], *q = s + 32 * e->slot;
    if (g_err || vr(e->lba, 1, s)) { g_err = 1; return; }
    q[20] = (uint8_t)(first >> 16); q[21] = (uint8_t)(first >> 24); q[26] = (uint8_t)first; q[27] = (uint8_t)(first >> 8);
    wr32(q + 28, size); q[24] = (uint8_t)(1 + rnd(28)); q[25] = 0x5C;
    vw(e->lba, 1, s);
}
/* bytes [from, to) of f, on the chain ch from cluster 0 of the file on */
static void data(const file *f, const uint32_t *ch, uint32_t from, uint32_t to) {
    uint32_t cs = vspc * SS, a = from / SS, z = (to + SS - 1) / SS;
    uint8_t *b = malloc(cs);
    while (a < z && !g_err) {
        uint32_t c = a / vspc, o = a % vspc, n = vspc - o < z - a ? vspc - o : z - a, i;
        if (rnd(2)) n = 1 + rnd(n);
        for (i = 0; i < n; i++) {
            uint32_t at = (a + i) * SS, k = f->n - at < SS ? f->n - at : SS;
            memset(b + i * SS, 0, SS); memcpy(b + i * SS, f->d + at, k);
        }
        vw(lb(ch[c]) + o, n, b);
        a += n;
    }
    free(b);
}
static uint32_t chain(uint32_t c, uint32_t *ch) {
    uint32_t n = 0;
    while (c >= 2 && c < 0x0FFFFFF0 && n < 60000) { ch[n++] = c; c = fat(c); }
    if (c == 0xFFFFFFFFu) g_err = 1;
    return n;
}
static uint32_t extend(uint32_t *ch, uint32_t n, uint32_t want) {
    while (n < want) { uint32_t c = take(hint); if (!c) { g_err = 1; return n; } hint = c + 1; ch[n++] = c; }
    return n;
}
static void link_up(const uint32_t *ch, uint32_t from, uint32_t n) {
    static uint32_t v[60000];
    uint32_t i;
    for (i = from; i < n; i++) v[i] = i + 1 < n ? ch[i + 1] : 0x0FFFFFFF;
    fat_set(ch + from, v + from, (int)(n - from));
}
static int g_talk;
static void op(void) {
    static uint32_t ch[60000], z[60000];
    uint32_t cs = vspc * SS, kind = rnd(10), n, m, i;
    ent *e = 0;
    file *f;
    int t;
    if (list_all()) return;
    for (t = 0; t < 50 && (!e || e->attr & 16); t++) e = &g_e[rnd((uint32_t)g_en)];
    if (e->attr & 16 || !(f = find(g_f, g_n, e->path)) || f->unsure) return;
    n_ops++;
    g_err = 0;
    if (g_talk) printf("kind %u %s size %u first %u (cluster %u sectors)\n", kind, e->path, f->n, e->first, vspc);
    if (kind < 3 && f->n) {                     /* write over a part of it */
        uint32_t a = rnd(f->n), k = 1 + rnd(f->n - a < 9000 ? f->n - a : 9000);
        for (i = 0; i < k; i++) f->d[a + i] = (uint8_t)rnd(256);
        chain(e->first, ch);
        data(f, ch, a, a + k);
        if (rnd(2)) entry(e, e->first, f->n);
    } else if (kind < 7) {                      /* longer, as a saved cue makes an analysis file */
        uint32_t old = f->n, k = 1 + rnd(rnd(3) ? 700 : 3 * cs), how = rnd(3);
        f->d = realloc(f->d, old + k + 1);
        for (i = 0; i < k; i++) f->d[old + i] = (uint8_t)rnd(256);
        f->n = old + k;
        n = old ? chain(e->first, ch) : 0;
        m = extend(ch, n, (f->n + cs - 1) / cs);
        if (g_err) { f->unsure = 1; n_bad++; return; }
        if (how == 0) data(f, ch, old, f->n);
        if (how == 2) entry(e, ch[0], f->n);
        if (m > n) link_up(ch, n ? n - 1 : 0, m);
        if (how == 1) data(f, ch, old, f->n);
        if (how != 2) entry(e, ch[0], f->n); else data(f, ch, old, f->n);
    } else if (kind < 8) {                      /* emptied, then written from the start */
        n = f->n ? chain(e->first, ch) : 0;
        memset(z, 0, n * 4);
        entry(e, 0, 0);
        if (n) fat_set(ch, z, (int)n);
        f->n = 1 + rnd(3 * cs); f->d = realloc(f->d, f->n + 1);
        for (i = 0; i < f->n; i++) f->d[i] = (uint8_t)rnd(256);
        m = g_err ? 0 : extend(ch, 0, (f->n + cs - 1) / cs);
        if (!g_err) { data(f, ch, 0, f->n); link_up(ch, 0, m); entry(e, ch[0], f->n); }
    } else if (kind < 9) {                      /* deleted, its long name too */
        uint8_t s[SS];
        int k = (int)e->slot;
        if (e->lfn > k) return;                 /* (its long name starts in another sector) */
        n = f->n ? chain(e->first, ch) : 0;
        memset(z, 0, n * 4);
        if (vr(e->lba, 1, s)) g_err = 1;
        for (i = 0; (int)i <= e->lfn; i++) s[32 * (k - (int)i)] = 0xE5;
        vw(e->lba, 1, s);
        if (n) fat_set(ch, z, (int)n);
        if (!g_err) { f->path[0] = 0; free(f->d); f->d = 0; return; }
    } else {                                    /* a new one next to it */
        uint8_t s[SS];
        static uint32_t num;
        char nm[16], *p;
        int k;
        ent ne = *e;
        if (g_n >= MAXF || vr(e->lba, 1, s)) return;
        for (k = 0; k < 16 && s[32 * k] && s[32 * k] != 0xE5; k++) {}
        if (k == 16) return;
        f = &g_f[g_n++];
        snprintf(nm, sizeof nm, "N%07u.DAT", num++ % 10000000);
        snprintf(f->path, sizeof f->path, "%s", e->path);
        p = strrchr(f->path, '/'); strcpy(p + 1, nm);
        f->dir = f->unsure = 0; f->n = 1 + rnd(2 * cs); f->d = malloc(f->n + 1);
        for (i = 0; i < f->n; i++) f->d[i] = (uint8_t)rnd(256);
        m = extend(ch, 0, (f->n + cs - 1) / cs);
        ne.slot = (uint32_t)k;
        if (!g_err) {
            if (rnd(2)) { data(f, ch, 0, f->n); link_up(ch, 0, m); } else { link_up(ch, 0, m); data(f, ch, 0, f->n); }
            memset(s + 32 * k, 0, 32); memcpy(s + 32 * k, nm, 8); memcpy(s + 32 * k + 8, "DAT", 3); s[32 * k + 11] = 0x20;
            if (vr(ne.lba, 1, s)) g_err = 1;
            memset(s + 32 * k, 0, 32); memcpy(s + 32 * k, nm, 8); memcpy(s + 32 * k + 8, "DAT", 3); s[32 * k + 11] = 0x20;
            s[32 * k + 20] = (uint8_t)(ch[0] >> 16); s[32 * k + 21] = (uint8_t)(ch[0] >> 24);
            s[32 * k + 26] = (uint8_t)ch[0]; s[32 * k + 27] = (uint8_t)(ch[0] >> 8); wr32(s + 32 * k + 28, f->n);
            vw(ne.lba, 1, s);
        }
    }
    if (g_err) { f->unsure = 1; n_bad++; }
    if (g_talk) printf("  -> %s, now %u; %u waiting, failures %u %u %u line %u\n", g_err ? "refused" : "saved", f->n, x2w_stats(M.w)->npd, p_rd, p_wr, p_al, x2w_stats(M.w)->fail_line);
}

static void round_(void) {
    static ent was[MAXF];
    int i, k, n, wn, tries;
    memcpy(g_cur, g_img, (size_t)g_secs * SS);
    p_rd = p_wr = p_al = 0; g_left = -1; g_cap = 1 << 30;
    g_n = read_all(g_f, 0);
    g_cap = 340 * 1024;
    switch (rnd(4)) {
    case 0: break;
    case 1: p_rd = 1u << rnd(9); break;
    case 2: p_rd = 1u << rnd(8); p_wr = 1u << rnd(14); break;
    case 3: p_al = 1u << rnd(12); break;
    }
    if (!rnd(3)) { g_left = 200 + rnd(60000); n_pull++; }
    for (tries = 0; (k = mount(&M)) != 0 && tries < 50; tries++) {
        if (g_mem || g_blocks) DIE("a failed mount keeps %ld bytes", g_mem);
        if (tries == 48) p_rd = p_al = 0;
    }
    if (k) { if (g_left) DIE("cannot be mounted"); goto check; }
    g_at = "before saving";
    Sd = x2f_data_start(M.x); vspc = 1u << x2f_vshift(M.x); hint = 2 + rnd(200);
    if (list_all()) goto close;
    for (i = 0; i < g_en; i++) {
        file *f = find(g_f, g_n, g_e[i].path);
        if (!f) DIE("%s: the player sees a file that is not there", g_e[i].path);
        if (!f->dir && !rnd(4) && !same_as(&g_e[i], f)) goto close;
    }
    if (g_en != g_n) DIE("the player sees %d files of %d", g_en, g_n);
    memcpy(was, g_e, sizeof(ent) * (size_t)g_en); wn = g_en;
    if (list_all()) goto close;                 /* the player keeps cluster numbers: they stay */
    for (i = 0; i < wn; i++) if (was[i].first != g_e[i].first) DIE("%s: moved from %u to %u", was[i].path, was[i].first, g_e[i].first);
    g_at = "after saving";
    if (x2w_writable(M.w)) for (i = 0, n = (int)rnd(40); i < n && g_left; i++) op();
    if (list_all()) goto close;                 /* and what was saved reads back */
    for (i = 0; i < g_en; i++) {
        file *f = find(g_f, g_n, g_e[i].path);
        if (f && !f->dir && !f->unsure && !same_as(&g_e[i], f)) break;
    }
close:
    unmount(&M);
    if (g_mem || g_blocks) DIE("%ld bytes in %ld pieces were not given back", g_mem, g_blocks);
check:
    p_al = 0; g_cap = 1 << 30;
    n = read_all(g_g, 1);
    for (i = 0; i < g_n; i++) {
        file *g;
        if (!g_f[i].path[0] || g_f[i].unsure) continue;
        if (!(g = find(g_g, n, g_f[i].path))) DIE("%s: lost", g_f[i].path);
        if (g->n != g_f[i].n) DIE("%s: %u bytes on the stick, not %u", g->path, g->n, g_f[i].n);
        if (g->n && memcmp(g->d, g_f[i].d, g->n)) {
            uint32_t a = 0, z = 0;
            while (g->d[a] == g_f[i].d[a]) a++;
            for (k = (int)a; k < (int)g->n && !g->d[k]; k++) z++;
            DIE("%s: other bytes on the stick at %u of %u%s", g->path, a, g->n, z > 64 ? ", zeros" : "");
        }
    }
    for (i = 0; i < n; i++) free(g_g[i].d);
    for (i = 0; i < g_n; i++) { free(g_f[i].d); g_f[i].d = 0; }
}

int main(int argc, char **argv) {
    FILE *f;
    long n;
    unsigned first, rounds;
    if (argc != 4 || !(f = fopen(argv[1], "rb"))) return 2;
    fseek(f, 0, SEEK_END); n = ftell(f); rewind(f);
    g_img = malloc((size_t)n); g_cur = malloc((size_t)n); g_secs = (uint32_t)(n / SS);
    if (fread(g_img, 1, (size_t)n, f) != (size_t)n) return 2;
    fclose(f);
    g_own = malloc((size_t)g_secs * 2 + 64);
    g_talk = getenv("TALK") != 0;
    first = (unsigned)atoi(argv[2]); rounds = (unsigned)atoi(argv[3]);
    for (g_round = 0; g_round < rounds; g_round++) { g_seed = first + g_round; rnd(0); round_(); }
    printf("%u rounds, %u saves (%u refused), failures: %u reads, %u writes, %u allocations, %u sticks pulled\n",
           rounds, n_ops, n_bad, n_rd, n_wr, n_al, n_pull);
    return 0;
}
