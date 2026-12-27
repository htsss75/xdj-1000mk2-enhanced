/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * QEMU plugin: how many instructions the player's processor executes, and where.
 * Emulated time says nothing about the real player; this count does.
 *
 *   -plugin insncount.so,out=FILE[,lo=ADDR,hi=ADDR]
 *
 * Twice a second FILE is replaced by: u32 n, then n x {u32 address of the block,
 * u32 instructions in it, u64 instructions executed, u64 memory accesses that
 * bypass the cache} -- the last one only for blocks in [lo, hi). */
#include <glib.h>
#include <glib/gstdio.h>
#include <stdio.h>
#include <stdlib.h>
#include <qemu-plugin.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;

#define BLOCKS_MAX 131072
static struct { uint32_t at, len; } block[BLOCKS_MAX];
static uint64_t bypass[BLOCKS_MAX];
static uint32_t blocks;
static struct qemu_plugin_scoreboard *score;
static GHashTable *index_of;
static GMutex lock;
static char *out;
static uint64_t lo, hi;

static void access_cb(unsigned int cpu, qemu_plugin_meminfo_t info, uint64_t at, void *i)
{
    (void)cpu; (void)info;
    if ((uint32_t)at >> 29 == 5) bypass[GPOINTER_TO_UINT(i)]++;         /* 0xA0000000..0xBFFFFFFF */
}

static void translated(struct qemu_plugin_tb *tb, void *unused)
{
    uint32_t at = (uint32_t)qemu_plugin_tb_vaddr(tb), n = (uint32_t)qemu_plugin_tb_n_insns(tb), i;
    uint64_t key = (uint64_t)at << 32 | n;
    (void)unused;
    g_mutex_lock(&lock);
    gpointer v = g_hash_table_lookup(index_of, &key);
    if (v) i = GPOINTER_TO_UINT(v) - 1;
    else if (blocks < BLOCKS_MAX) {
        i = blocks;
        block[i].at = at; block[i].len = n;
        g_hash_table_insert(index_of, g_memdup2(&key, 8), GUINT_TO_POINTER(i + 1));
        blocks++;
    } else { g_mutex_unlock(&lock); return; }
    g_mutex_unlock(&lock);
    qemu_plugin_u64 c = { score, i * sizeof(uint64_t) };
    qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb, QEMU_PLUGIN_INLINE_ADD_U64, c, n);
    if (at < lo || at >= hi) return;
    for (uint32_t k = 0; k < n; k++)
        qemu_plugin_register_vcpu_mem_cb(qemu_plugin_tb_get_insn(tb, k), access_cb, QEMU_PLUGIN_CB_NO_REGS,
                                         QEMU_PLUGIN_MEM_RW, GUINT_TO_POINTER(i));
}

static gpointer writer(gpointer unused)
{
    char *tmp = g_strconcat(out, ".new", NULL);
    (void)unused;
    for (;;) {
        g_usleep(500000);
        FILE *f = fopen(tmp, "wb");
        if (!f) continue;
        uint32_t n = blocks;
        fwrite(&n, 4, 1, f);
        for (uint32_t i = 0; i < n; i++) {
            qemu_plugin_u64 c = { score, i * sizeof(uint64_t) };
            uint64_t v[2] = { qemu_plugin_u64_sum(c), bypass[i] };
            fwrite(&block[i], 8, 1, f);
            fwrite(v, 16, 1, f);
        }
        fclose(f);
        g_rename(tmp, out);
    }
    return NULL;
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv)
{
    (void)info;
    for (int i = 0; i < argc; i++) {
        if (g_str_has_prefix(argv[i], "out=")) out = g_strdup(argv[i] + 4);
        else if (g_str_has_prefix(argv[i], "lo=")) lo = strtoull(argv[i] + 3, NULL, 0);
        else if (g_str_has_prefix(argv[i], "hi=")) hi = strtoull(argv[i] + 3, NULL, 0);
        else return -1;
    }
    if (!out) return -1;
    index_of = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    score = qemu_plugin_scoreboard_new(BLOCKS_MAX * sizeof(uint64_t));
    qemu_plugin_register_vcpu_tb_trans_cb(id, translated, NULL);
    g_thread_new("insncount", writer, NULL);
    return 0;
}
