/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-03b: tries a wrapper around `mbind` on a real Linux kernel, against the model in
 * `verified_libs/rattlex_core/src/NumaModel.antt` (under ASM-003):
 *   1. Bad ranges and masks are refused before any system call.
 *   2. Anything else reaches the kernel as it should, with `flags` = 0, and the kernel's own answer to
 *      `get_mempolicy` then gives that policy for exactly those pages.
 *   3. A kernel that denies the call, or has none, is reported as such. Any other error means that the
 *      wrapper passed something wrong, and is a result of its own.
 *   4. No byte of the memory changes.
 *
 * Some containers deny `mbind`. Part 2 then checks only what the wrapper passes, and the test says so;
 * with RATTLEX_REQUIRE_KERNEL set, as in CI, it fails.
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

/* From linux/mempolicy.h */
#define MPOL_DEFAULT    0
#define MPOL_PREFERRED  1
#define MPOL_BIND       2
#define MPOL_INTERLEAVE 3
#define MPOL_F_ADDR     2

typedef enum {
    RX_NUMA_OK = 0,
    RX_NUMA_ERR_INVALID_RANGE = 1,
    RX_NUMA_ERR_INVALID_MASK = 2,
    RX_NUMA_ERR_PERMISSION_DENIED = 3,
    RX_NUMA_ERR_UNSUPPORTED = 4,
    RX_NUMA_ERR_FAILED = 5, /* The kernel refused the arguments. The model has no such result. */
} RxNumaResult;

/* As the system call: 0, or -1 and `errno` */
typedef long mbind_t(void *addr, unsigned long len, int mode, const unsigned long *mask,
                     unsigned long maxnode, unsigned long flags);

/* ---- The wrapper ---- */

/* `valid_range_bool` of NumaModel.antt, and a page size that has to be a power of two (KD-005). */
static int is_valid_range(uint64_t addr, uint64_t len, uint64_t page_size) {
    return page_size != 0 && (page_size & (page_size - 1)) == 0 && len != 0 && addr % page_size == 0 &&
           len % page_size == 0 && addr <= UINT64_MAX - len;
}

/* ASSUME_ID(ASM-003) */
static RxNumaResult apply_numa_hint(mbind_t *call_mbind, uint64_t addr, uint64_t len, int mode,
                                    uint64_t nodemask, uint64_t page_size) {
    if (!is_valid_range(addr, len, page_size)) {
        return RX_NUMA_ERR_INVALID_RANGE;
    }
    if (nodemask == 0 && mode != MPOL_DEFAULT) {
        return RX_NUMA_ERR_INVALID_MASK;
    }
    /* The kernel reads one bit fewer than `maxnode` says, so 64 would drop node 63 */
    const unsigned long mask = nodemask, *mask_ptr = mode == MPOL_DEFAULT ? NULL : &mask;
    unsigned long maxnode = mode == MPOL_DEFAULT ? 0 : 65;
    if (call_mbind((void *)(uintptr_t)addr, len, mode, mask_ptr, maxnode, 0) == 0) {
        return RX_NUMA_OK;
    }
    switch (errno) {
    case EPERM: case EACCES:
        return RX_NUMA_ERR_PERMISSION_DENIED;
    case ENOSYS:
        return RX_NUMA_ERR_UNSUPPORTED;
    default:
        return RX_NUMA_ERR_FAILED;
    }
}

/* ---- What it calls here ---- */

static struct {
    int count;
    void *addr;
    unsigned long len, mask, maxnode, flags;
    int mode, has_mask;
} calls;

static int denied_with; /* If not 0, no call reaches the kernel, and this is `errno` */

static long observed_mbind(void *addr, unsigned long len, int mode, const unsigned long *mask,
                           unsigned long maxnode, unsigned long flags) {
    calls.count++;
    calls.addr = addr;
    calls.len = len;
    calls.mode = mode;
    calls.has_mask = mask != NULL;
    calls.mask = mask != NULL ? *mask : 0;
    calls.maxnode = maxnode;
    calls.flags = flags;
    if (denied_with != 0) {
        errno = denied_with;
        return -1;
    }
    return syscall(SYS_mbind, addr, len, mode, mask, maxnode, flags);
}

/* ---- Checks ---- */

static void check(int holds, const char *what) {
    if (!holds) {
        fprintf(stderr, "[FAIL] %s\n", what);
        exit(1);
    }
}

static uint64_t splitmix64(uint64_t *state) {
    uint64_t z = (*state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

enum { PAGES = 8192 };

static uint64_t base, page_size;
static struct { int mode; unsigned long mask; } expected[PAGES]; /* Each page's policy */
static int kernel_has_mbind;
static int cases;

static void check_policy(size_t page) {
    int mode = -1;
    unsigned long mask[16] = {0}; /* Room for as many nodes as a kernel may have */
    long rc = syscall(SYS_get_mempolicy, &mode, mask, sizeof(mask) * 8, base + page * page_size, MPOL_F_ADDR);
    check(rc == 0, "get_mempolicy");
    check(mode == expected[page].mode, "the kernel has the page's mode");
    check(mask[0] == expected[page].mask, "the kernel has the page's nodes");
}

static void expect_refusal(RxNumaResult refusal, uint64_t addr, uint64_t len, int mode, uint64_t mask,
                           uint64_t with_page_size, const char *what) {
    calls.count = 0;
    check(apply_numa_hint(observed_mbind, addr, len, mode, mask, with_page_size) == refusal, what);
    check(calls.count == 0, "bad arguments never reach the kernel");
    cases++;
}

/* A call that has nothing wrong. */
static void expect_hint(size_t first, size_t count, int mode, uint64_t mask) {
    uint64_t addr = base + first * page_size, len = count * page_size;
    calls.count = 0;
    RxNumaResult result = apply_numa_hint(observed_mbind, addr, len, mode, mask, page_size);
    check(calls.count == 1, "a valid hint makes one system call");
    check(calls.addr == (void *)(uintptr_t)addr && calls.len == len, "the range as it was given");
    check(calls.mode == mode, "the mode as it was given");
    check(calls.flags == 0, "no flags: MPOL_MF_MOVE and MPOL_MF_MOVE_ALL would move pages");
    if (mode == MPOL_DEFAULT) {
        check(!calls.has_mask && calls.maxnode == 0, "no nodes for MPOL_DEFAULT");
    } else {
        check(calls.has_mask && calls.mask == mask && calls.maxnode == 65, "all 64 nodes as they were given");
    }
    cases++;
    if (!kernel_has_mbind) {
        return;
    }
    check(result == RX_NUMA_OK, "the kernel takes a valid hint");
    for (size_t page = first; page < first + count; page++) {
        expected[page].mode = mode;
        expected[page].mask = mode == MPOL_DEFAULT ? 0 : mask;
    }
    check_policy(first);
    check_policy(first + count - 1);
    if (first > 0) {
        check_policy(first - 1);
    }
    if (first + count < PAGES) {
        check_policy(first + count);
    }
}

static void expect_error(int error, RxNumaResult expected_result) {
    denied_with = error;
    calls.count = 0;
    RxNumaResult result = apply_numa_hint(observed_mbind, base, page_size, MPOL_BIND, 1, page_size);
    denied_with = 0;
    check(calls.count == 1 && result == expected_result, strerror(error));
    cases++;
}

int main(void) {
    page_size = (uint64_t)sysconf(_SC_PAGESIZE);
    size_t arena_len = PAGES * page_size;
    uint8_t *arena = mmap(NULL, arena_len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    uint8_t *before = malloc(arena_len);
    check(arena != MAP_FAILED && before != NULL, "memory for the test");
    uint64_t random = 0x20261221CAFEBABEULL;
    for (size_t i = 0; i < arena_len; i += 8) {
        uint64_t word = splitmix64(&random);
        memcpy(arena + i, &word, 8);
    }
    memcpy(before, arena, arena_len);
    base = (uint64_t)(uintptr_t)arena;

    /* A call that changes nothing shows whether this kernel lets us use both system calls */
    int mode;
    errno = 0;
    kernel_has_mbind = syscall(SYS_mbind, arena, page_size, MPOL_DEFAULT, NULL, 0, 0) == 0 &&
                       syscall(SYS_get_mempolicy, &mode, NULL, 0, arena, MPOL_F_ADDR) == 0;
    int probe_errno = errno;
    check(kernel_has_mbind || probe_errno == EPERM || probe_errno == EACCES || probe_errno == ENOSYS,
          "mbind is either usable, or denied");
    check(kernel_has_mbind || getenv("RATTLEX_REQUIRE_KERNEL") == NULL,
          "this kernel denies mbind or get_mempolicy, and RATTLEX_REQUIRE_KERNEL is set");

    /* 1. Bad ranges and masks */
    uint64_t p = page_size;
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, base + 1, p, MPOL_PREFERRED, 1, p, "an address between pages");
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, base, p + 1, MPOL_PREFERRED, 1, p, "a length between pages");
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, base, 0, MPOL_DEFAULT, 0, p, "a length of zero");
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, 0 - p, 2 * p, MPOL_BIND, 1, p, "a range past 2^64");
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, 0 - p, p, MPOL_BIND, 1, p, "a range up to 2^64");
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, base, p, MPOL_BIND, 1, 0, "a page size of zero");
    uint64_t odd = 3 * p;
    expect_refusal(RX_NUMA_ERR_INVALID_RANGE, (base + odd - 1) / odd * odd, odd, MPOL_BIND, 1, odd,
                   "a page size that is no power of two");
    expect_refusal(RX_NUMA_ERR_INVALID_MASK, base, 4 * p, MPOL_PREFERRED, 0, p, "MPOL_PREFERRED without nodes");
    expect_refusal(RX_NUMA_ERR_INVALID_MASK, base, 4 * p, MPOL_BIND, 0, p, "MPOL_BIND without nodes");
    expect_refusal(RX_NUMA_ERR_INVALID_MASK, base, 4 * p, MPOL_INTERLEAVE, 0, p, "MPOL_INTERLEAVE without nodes");

    /* 2. Hints. Node 0 is the only one that every machine has. */
    expect_hint(0, PAGES, MPOL_DEFAULT, 0);
    expect_hint(PAGES - 1, 1, MPOL_BIND, 1);
    int hints = 0;
    for (int i = 0; i < 256; i++) {
        uint64_t choice = splitmix64(&random);
        int hint_mode = (int)(choice % 4);
        size_t first = (size_t)(splitmix64(&random) % PAGES);
        size_t left = PAGES - first, count = 1 + (size_t)(splitmix64(&random) % (left > 64 ? 64 : left));
        uint64_t mask = (choice >> 8) % 4 != 0;
        if ((choice >> 4) % 5 == 0) {
            expect_refusal(RX_NUMA_ERR_INVALID_RANGE, base + first * p + 13, count * p, hint_mode, mask, p,
                           "a random address between pages");
        } else if (mask == 0 && hint_mode != MPOL_DEFAULT) {
            expect_refusal(RX_NUMA_ERR_INVALID_MASK, base + first * p, count * p, hint_mode, mask, p,
                           "a random hint without nodes");
        } else {
            expect_hint(first, count, hint_mode, mask);
            hints++;
        }
    }
    check(hints > 100, "enough of the random cases are hints");
    if (kernel_has_mbind) {
        for (size_t page = 0; page < PAGES; page++) {
            check_policy(page);
        }
    }

    /* 3. Errors, first as a kernel would give them, then from this one */
    denied_with = EPERM; /* Few machines have this node, so this one need not see the call */
    calls.count = 0;
    apply_numa_hint(observed_mbind, base, p, MPOL_BIND, 1ULL << 63, p);
    denied_with = 0;
    check(calls.count == 1 && calls.mask == 1ULL << 63 && calls.maxnode == 65, "node 63 is passed on");
    cases++;
    expect_error(EPERM, RX_NUMA_ERR_PERMISSION_DENIED);
    expect_error(EACCES, RX_NUMA_ERR_PERMISSION_DENIED);
    expect_error(ENOSYS, RX_NUMA_ERR_UNSUPPORTED);
    expect_error(EINVAL, RX_NUMA_ERR_FAILED);
    expect_error(EFAULT, RX_NUMA_ERR_FAILED);
    expect_error(ENOMEM, RX_NUMA_ERR_FAILED);
    expect_error(EIO, RX_NUMA_ERR_FAILED);
    if (kernel_has_mbind) {
        check(apply_numa_hint(observed_mbind, base, p, 99, 1, p) == RX_NUMA_ERR_FAILED && errno == EINVAL,
              "a mode that the kernel doesn't know");
        check(apply_numa_hint(observed_mbind, 0, p, MPOL_BIND, 1, p) == RX_NUMA_ERR_FAILED && errno == EFAULT,
              "memory that isn't mapped");
        cases += 2;
    }

    /* 4. ASM-003 */
    check(memcmp(arena, before, arena_len) == 0, "no byte of the memory changes");

    printf("[PASS] P1-03b mbind on this kernel, against NumaModel.antt\n");
    printf("  Cases                               : %d\n", cases);
    printf("  Policies read back from the kernel  : %s\n",
           kernel_has_mbind ? "after each hint, and for all 8192 pages" : "NONE, SINCE IT DENIES mbind HERE");
    printf("  Memory that no hint changed         : %zu MiB\n", arena_len >> 20);
    munmap(arena, arena_len);
    free(before);
    return 0;
}
