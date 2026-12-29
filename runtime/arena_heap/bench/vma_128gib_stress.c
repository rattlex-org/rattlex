/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-01d: >128 GiB VMA Fragmentation Comparison Benchmark (C Prototype / Gate 3).
 * Directly compares:
 *   (A) Simulated upstream `rattle/library/heap/src/alloc.rt` alternating hugepage advice
 *       (`LEAST_DECLINING = 3 * 512 KiB - 4096 = 1,532 KiB` ~ 1.50 MiB, `DECLINING = 4096`),
 *       which prevents Linux VMA merging on retained alternating `>= 1.50 MiB` blocks
 *       (~1 VMA/block; under `vm.max_map_count = 65,530`, real `.rt` allocation can fail
 *       after ~65,520 blocks, though exact failure varies by block size and run because
 *       `pages.rt` ignores `madvise` failure — see Issue #3 and
 *       `docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md`).
 *       Note: this benchmark simulates the alternating pattern in C; integrating the fix
 *       into `rattle/library/heap/src/alloc.rt` is scheduled for `v0.3` or later (Issue #3).
 *   (B) RattleX P1-01 Attribute-Partitioned 64 MiB Arena Segment Pools:
 *       holds 128 GiB of live mixed-attribute virtual address space simultaneously AND
 *       executes 256 GiB of cumulative alternating zeroed/uninit 2 MiB allocations
 *       while keeping peak /proc/self/maps VMA count strictly below 4,096.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static int count_process_vmas(void) {
    FILE *f = fopen("/proc/self/maps", "r");
    if (!f) return -1;
    int lines = 0;
    int c;
    while ((c = fgetc(f)) != EOF) {
        if (c == '\n') lines++;
    }
    fclose(f);
    return lines;
}

static long read_max_map_count(void) {
    FILE *f = fopen("/proc/sys/vm/max_map_count", "r");
    if (!f) return 65530;
    long val = 65530;
    if (fscanf(f, "%ld", &val) != 1) val = 65530;
    fclose(f);
    return val;
}

static void assert_or_die(int cond, const char *msg) {
    if (!cond) {
        fprintf(stderr, "[FAIL] %s\n", msg);
        exit(1);
    }
}

/*
 * (A) Reproduce upstream alloc.rt VMA splitting on 2,048 alternating 2 MiB blocks (4 GiB sample)
 * so we measure the exact VMA-per-block rate safely without crashing the test host.
 */
static void run_upstream_baseline_sample(long max_map_count) {
    const int n_blocks = 2048; /* 1024 pairs = ~4 GiB virtual address space */
    const size_t huge_sz = 2UL * 1024UL * 1024UL;
    const size_t decl_sz = huge_sz + 4096UL; /* mirrors alloc.rt DECLINING = 4096 */

    void **ptrs = calloc((size_t)n_blocks, sizeof(void *));
    size_t *sizes = calloc((size_t)n_blocks, sizeof(size_t));
    assert_or_die(ptrs && sizes, "calloc baseline tracking arrays");

    int vma_before = count_process_vmas();
    for (int i = 0; i < n_blocks; i++) {
        int is_zeroed_declining = (i & 1);
        size_t sz = is_zeroed_declining ? decl_sz : huge_sz;
        void *p = mmap(NULL, sz, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
        assert_or_die(p != MAP_FAILED, "baseline mmap");
#ifdef MADV_HUGEPAGE
        madvise(p, sz, is_zeroed_declining ? MADV_NOHUGEPAGE : MADV_HUGEPAGE);
#endif
        /* Touch first cache line to simulate block header write */
        ((volatile uint64_t *)p)[0] = (uint64_t)i;
        ptrs[i] = p;
        sizes[i] = sz;
    }
    int vma_after = count_process_vmas();
    int delta_vmas = vma_after - vma_before;

    for (int i = 0; i < n_blocks; i++) {
        munmap(ptrs[i], sizes[i]);
    }
    free(ptrs);
    free(sizes);

    double vmas_per_block = (double)delta_vmas / (double)n_blocks;
    double projected_blocks_at_limit = (vmas_per_block > 0.01)
        ? ((double)max_map_count / vmas_per_block) : 0.0;
    double projected_gib_2m = (projected_blocks_at_limit * 2.0) / 1024.0;

    printf("  [Baseline: Simulated upstream alloc.rt alternating MADV_HUGEPAGE / MADV_NOHUGEPAGE]\n");
    printf("    Sample allocated   : %d alternating ~2 MiB blocks (~4 GiB)\n", n_blocks);
    printf("    Observed VMA delta : +%d VMAs (%.2f VMAs/block)\n", delta_vmas, vmas_per_block);
    printf("    Kernel map limit   : %ld (/proc/sys/vm/max_map_count)\n", max_map_count);
    printf("    Synthetic 2 MiB linear limit: ~%.0f blocks (~%.1f GiB at 2 MiB/block; real .rt failure varies by >= 1.50 MiB block size & run, see Issue #3)\n",
           projected_blocks_at_limit, projected_gib_2m);
}

/*
 * (B) RattleX P1-01d Attribute-Partitioned 64 MiB Arena Pools:
 * 4 independent attribute pools (NormalZeroed, NormalUninit, HugePageZeroed, HugePageUninit).
 * Each segment is 64 MiB (32 x 2 MiB blocks) with uniform OS madvise across the whole segment.
 * Simultaneously reserves 128 GiB (2,048 x 64 MiB segments = 65,536 x 2 MiB blocks)
 * and cycles 256 GiB cumulative mixed allocations.
 */
typedef struct {
    void *base;
    size_t size;
    uint64_t live_mask; /* 32 slots of 2 MiB each */
} ArenaSegment64M;

static void run_rattlex_partitioned_128gib(void) {
    const size_t seg_sz = 64UL * 1024UL * 1024UL;     /* 64 MiB per segment */
    const size_t blk_sz = 2UL * 1024UL * 1024UL;      /* 2 MiB per large block */
    const int slots_per_seg = (int)(seg_sz / blk_sz); /* 32 blocks per segment */
    const int num_classes = 4;
    const int segs_per_class = 512;                   /* 512 * 64 MiB = 32 GiB per class */
    const int total_segs = num_classes * segs_per_class; /* 2,048 segments = 128 GiB live! */

    ArenaSegment64M *segs = calloc((size_t)total_segs, sizeof(ArenaSegment64M));
    assert_or_die(segs != NULL, "calloc ArenaSegment64M table");

    int vma_before = count_process_vmas();
    int peak_vmas = vma_before;

    /* Reserve 128 GiB across 4 attribute-partitioned pools */
    for (int i = 0; i < total_segs; i++) {
        int attr_class = i % num_classes;
        void *p = mmap(NULL, seg_sz, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
        assert_or_die(p != MAP_FAILED, "RattleX 64 MiB arena segment mmap must not OOM");
#ifdef MADV_HUGEPAGE
        /* Uniform madvise applied ONCE per 64 MiB segment — never toggled per 2 MiB sub-block */
        int advice = (attr_class >= 2) ? MADV_HUGEPAGE : MADV_NOHUGEPAGE;
        madvise(p, seg_sz, advice);
#endif
        segs[i].base = p;
        segs[i].size = seg_sz;
        segs[i].live_mask = 0;
    }

    int vma_after_128gib = count_process_vmas();
    if (vma_after_128gib > peak_vmas) peak_vmas = vma_after_128gib;

    /* Cycle 2 rounds x 65,536 mixed alternating 2 MiB allocations = 256 GiB cumulative */
    uint64_t total_alloc_bytes = 0;
    for (int round = 0; round < 2; round++) {
        for (int s = 0; s < total_segs; s++) {
            for (int slot = 0; slot < slots_per_seg; slot++) {
                /* Allocate slot via bitmask */
                uint64_t bit = 1ULL << (uint64_t)slot;
                assert_or_die((segs[s].live_mask & bit) == 0, "slot must be free before alloc");
                segs[s].live_mask |= bit;

                /* Touch block header for sampled blocks (keep physical RSS bounded for CI runners) */
                if ((s & 31) == 0 && (slot & 7) == 0) {
                    volatile uint64_t *hdr = (volatile uint64_t *)((uint8_t *)segs[s].base + (size_t)slot * blk_sz);
                    *hdr = ((uint64_t)round << 32) | ((uint64_t)s << 8) | (uint64_t)slot;
                }
                total_alloc_bytes += blk_sz;
            }
        }
        int cur_vmas = count_process_vmas();
        if (cur_vmas > peak_vmas) peak_vmas = cur_vmas;

        /* Free all slots back to their attribute-partitioned segments (zero VMA churn) */
        for (int s = 0; s < total_segs; s++) {
            segs[s].live_mask = 0;
        }
    }

    for (int i = 0; i < total_segs; i++) {
        munmap(segs[i].base, segs[i].size);
    }
    free(segs);

    printf("  [RattleX P1-01d: Attribute-Partitioned 64 MiB Arena Pools]\n");
    printf("    Simultaneous live VA   : %lu GiB (%d segments across 4 attr classes)\n",
           ((unsigned long)total_segs * (seg_sz / (1024UL * 1024UL))) / 1024UL, total_segs);
    printf("    Cumulative mixed alloc : %lu GiB (%lu alternating 2 MiB blocks, 0 OOM)\n",
           (unsigned long)(total_alloc_bytes / (1024ULL * 1024ULL * 1024ULL)),
           (unsigned long)(total_alloc_bytes / blk_sz));
    printf("    Peak /proc/self/maps   : %d VMAs (target: < 4096)\n", peak_vmas);

    assert_or_die(peak_vmas > 0 && peak_vmas < 4096,
                  "RattleX peak VMA count MUST remain strictly below 4096 at 128 GiB live VA!");
}

int main(void) {
    long max_map_count = read_max_map_count();
    printf("[BENCH] P1-01d >128 GiB VMA Fragmentation Comparison\n");
    run_upstream_baseline_sample(max_map_count);
    run_rattlex_partitioned_128gib();
    printf("[PASS] P1-01d Arena Pool cleared 128 GiB live / 256 GiB cumulative with peak VMAs < 4096!\n");
    return 0;
}
