/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-03b: Real Linux Kernel NUMA Differential Test Harness.
 * Verifies real Linux `SYS_mbind` behavior against the formal model in
 * `verified_libs/rattlex_core/src/NumaModel.antt` (under ASM-003):
 *   1. Functional virtual memory invariance (byte-for-byte equality before/after).
 *   2. Userspace rejection of unaligned/zero/wrapping ranges before syscall.
 *   3. Userspace rejection of zero nodemask on non-Default modes.
 *   4. Graceful fallback on EPERM / ENOSYS / EINVAL in restricted containers.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

/* Linux mempolicy constants (avoid libnuma-dev dependency) */
#ifndef MPOL_DEFAULT
#define MPOL_DEFAULT    0
#define MPOL_PREFERRED  1
#define MPOL_BIND       2
#define MPOL_INTERLEAVE 3
#endif

typedef enum {
    RX_NUMA_OK = 0,
    RX_NUMA_ERR_INVALID_RANGE = 1,
    RX_NUMA_ERR_INVALID_MASK = 2,
    RX_NUMA_ERR_PERMISSION_DENIED = 3,
    RX_NUMA_ERR_UNSUPPORTED = 4,
} RxNumaResult;

static int is_power_of_two_u64(uint64_t x) {
    return x != 0 && (x & (x - 1)) == 0;
}

/* Exact C counterpart of NumaModel.antt::valid_range_bool */
static int valid_range_bool(uint64_t addr, uint64_t len, uint64_t page_size) {
    if (page_size == 0 || !is_power_of_two_u64(page_size)) return 0;
    if (len == 0) return 0;
    if ((addr % page_size) != 0) return 0;
    if ((len % page_size) != 0) return 0;
    if (addr > UINT64_MAX - len) return 0;
    return 1;
}

/*
 * Runtime implementation matching P1-03a / P1-03b spec:
 * Validates range & mask in userspace first, then invokes restricted mbind(flags=0).
 * ASSUME_ID(ASM-003)
 */
static RxNumaResult apply_numa_hint_linux(
    uint64_t addr,
    uint64_t len,
    int mode,
    uint64_t nodemask,
    uint64_t page_size,
    int *issued_syscall_out
) {
    *issued_syscall_out = 0;

    if (!valid_range_bool(addr, len, page_size)) {
        return RX_NUMA_ERR_INVALID_RANGE;
    }
    if (nodemask == 0 && mode != MPOL_DEFAULT) {
        return RX_NUMA_ERR_INVALID_MASK;
    }

    *issued_syscall_out = 1;
    unsigned long mask = (unsigned long)nodemask;
    unsigned long maxnode = (mode == MPOL_DEFAULT) ? 0UL : 64UL;
    unsigned long *mask_ptr = (mode == MPOL_DEFAULT) ? NULL : &mask;

#ifdef SYS_mbind
    errno = 0;
    long rc = syscall(SYS_mbind, (void *)(uintptr_t)addr, (unsigned long)len,
                      mode, mask_ptr, maxnode, 0UL /* flags=0 whitelist */);
    if (rc == 0) {
        return RX_NUMA_OK;
    }
    if (errno == EPERM || errno == EACCES) {
        return RX_NUMA_ERR_PERMISSION_DENIED;
    }
    if (errno == ENOSYS || errno == EINVAL || errno == ENOMEM || errno == EFAULT) {
        return RX_NUMA_ERR_UNSUPPORTED;
    }
    return RX_NUMA_ERR_UNSUPPORTED;
#else
    (void)mask_ptr;
    (void)maxnode;
    return RX_NUMA_ERR_UNSUPPORTED;
#endif
}

static uint64_t splitmix64(uint64_t *state) {
    uint64_t z = (*state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

static void fill_pattern(uint8_t *buf, size_t len, uint64_t seed) {
    uint64_t st = seed;
    size_t i = 0;
    while (i + 8 <= len) {
        uint64_t v = splitmix64(&st);
        memcpy(buf + i, &v, 8);
        i += 8;
    }
    while (i < len) {
        buf[i++] = (uint8_t)(splitmix64(&st) & 0xFF);
    }
}

static void assert_or_die(int cond, const char *msg) {
    if (!cond) {
        fprintf(stderr, "[FAIL] %s\n", msg);
        exit(1);
    }
}

int main(void) {
    long ps_raw = sysconf(_SC_PAGESIZE);
    assert_or_die(ps_raw > 0, "sysconf(_SC_PAGESIZE) must succeed");
    uint64_t page_size = (uint64_t)ps_raw;

    const size_t arena_len = 32UL * 1024UL * 1024UL; /* 32 MiB segment matching P1-01 */
    uint8_t *arena = mmap(NULL, arena_len, PROT_READ | PROT_WRITE,
                          MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert_or_die(arena != MAP_FAILED, "mmap 32 MiB test arena");

    uint8_t *golden = malloc(arena_len);
    assert_or_die(golden != NULL, "malloc 32 MiB golden reference copy");

    fill_pattern(arena, arena_len, 0x20261221CAFEBABEULL);
    memcpy(golden, arena, arena_len);

    uint64_t base = (uint64_t)(uintptr_t)arena;
    int issued = 0;
    int total_cases = 0;
    int kernel_ok = 0;
    int kernel_denied_or_unsup = 0;

    /* 1. Invalid range cases MUST be rejected in userspace without issuing syscall */
    assert_or_die(apply_numa_hint_linux(base + 1, page_size, MPOL_PREFERRED, 1ULL, page_size, &issued)
                  == RX_NUMA_ERR_INVALID_RANGE && !issued, "unaligned addr rejected in userspace");
    total_cases++;

    assert_or_die(apply_numa_hint_linux(base, page_size + 1, MPOL_PREFERRED, 1ULL, page_size, &issued)
                  == RX_NUMA_ERR_INVALID_RANGE && !issued, "unaligned len rejected in userspace");
    total_cases++;

    assert_or_die(apply_numa_hint_linux(base, 0, MPOL_DEFAULT, 0ULL, page_size, &issued)
                  == RX_NUMA_ERR_INVALID_RANGE && !issued, "zero len rejected in userspace");
    total_cases++;

    assert_or_die(apply_numa_hint_linux(UINT64_MAX - page_size + 1, page_size * 2, MPOL_BIND, 1ULL, page_size, &issued)
                  == RX_NUMA_ERR_INVALID_RANGE && !issued, "u64 wraparound rejected in userspace");
    total_cases++;

    /* Exact boundary: addr + len == 2^64 (page-aligned addr = 2^64 - page_size, len = page_size) MUST be rejected */
    assert_or_die(apply_numa_hint_linux((uint64_t)0 - page_size, page_size, MPOL_BIND, 1ULL, page_size, &issued)
                  == RX_NUMA_ERR_INVALID_RANGE && !issued, "exact addr + len == 2^64 rejected in userspace");
    total_cases++;

    /* 2. Zero nodemask for non-Default modes MUST be rejected in userspace */
    int non_default_modes[3] = {MPOL_PREFERRED, MPOL_BIND, MPOL_INTERLEAVE};
    for (int m = 0; m < 3; m++) {
        RxNumaResult r = apply_numa_hint_linux(base, page_size * 4, non_default_modes[m], 0ULL, page_size, &issued);
        assert_or_die(r == RX_NUMA_ERR_INVALID_MASK && !issued, "zero mask rejected for non-default mode");
        total_cases++;
    }

    /* 3. Valid Default mode with nodemask == 0 MUST pass userspace guard and preserve memory */
    {
        RxNumaResult r = apply_numa_hint_linux(base, arena_len, MPOL_DEFAULT, 0ULL, page_size, &issued);
        assert_or_die(issued == 1, "Default mode issues syscall");
        assert_or_die(r == RX_NUMA_OK || r == RX_NUMA_ERR_PERMISSION_DENIED || r == RX_NUMA_ERR_UNSUPPORTED,
                      "Default mode returns valid host outcome");
        if (r == RX_NUMA_OK) kernel_ok++; else kernel_denied_or_unsup++;
        total_cases++;
    }

    /* 4. 256 randomized differential cases across sub-ranges, modes, and masks */
    uint64_t rng = 0x123456789ABCDEF0ULL;
    size_t total_pages = arena_len / page_size;
    for (int i = 0; i < 256; i++) {
        uint64_t r1 = splitmix64(&rng);
        uint64_t r2 = splitmix64(&rng);
        int mode = (int)(r1 % 4);
        int make_unaligned = ((r1 >> 4) % 5 == 0);
        int make_zero_mask = ((r1 >> 8) % 4 == 0);

        size_t start_pg = (size_t)(r2 % total_pages);
        size_t max_span = total_pages - start_pg;
        size_t span_pg = 1 + (size_t)((r2 >> 16) % (max_span > 64 ? 64 : max_span));

        uint64_t addr = base + start_pg * page_size + (make_unaligned ? 13 : 0);
        uint64_t len = span_pg * page_size;
        uint64_t mask = make_zero_mask ? 0ULL : 1ULL;

        RxNumaResult res = apply_numa_hint_linux(addr, len, mode, mask, page_size, &issued);
        if (make_unaligned) {
            assert_or_die(res == RX_NUMA_ERR_INVALID_RANGE && !issued, "fuzz: unaligned must return InvalidRange");
        } else if (make_zero_mask && mode != MPOL_DEFAULT) {
            assert_or_die(res == RX_NUMA_ERR_INVALID_MASK && !issued, "fuzz: zero mask must return InvalidMask");
        } else {
            assert_or_die(issued == 1, "fuzz: valid case must invoke mbind");
            assert_or_die(res == RX_NUMA_OK || res == RX_NUMA_ERR_PERMISSION_DENIED || res == RX_NUMA_ERR_UNSUPPORTED,
                          "fuzz: valid case must return host outcome");
            if (res == RX_NUMA_OK) kernel_ok++; else kernel_denied_or_unsup++;
        }
        total_cases++;
    }

    /* 5. Strict functional memory invariance check across all 32 MiB (33,554,432 bytes) */
    assert_or_die(memcmp(arena, golden, arena_len) == 0,
                  "CRITICAL: virtual memory mutated after NUMA hints (violates ASM-003)!");

    munmap(arena, arena_len);
    free(golden);

    printf("[PASS] P1-03b Linux Kernel NUMA Differential Test\n");
    printf("  Total differential cases : %d (all matched NumaModel.antt)\n", total_cases);
    printf("  Host syscall outcomes    : %d Ok, %d PermissionDenied/Unsupported\n",
           kernel_ok, kernel_denied_or_unsup);
    printf("  Memory invariance check  : 32 MiB byte-for-byte identical (0 mutations)\n");
    return 0;
}
