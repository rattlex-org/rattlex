/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-02a: tests slice_guard.h at its boundaries, for symmetry, and against the plain definitions of
 * the same checks in 128-bit arithmetic, where nothing wraps around.
 */

#include <assert.h>
#include <stdint.h>
#include <stdio.h>

#include "slice_guard.h"

/* The checks below compare results with the header's own names, so those need fixed, distinct values */
_Static_assert(RX_OK == 0 && RX_ERR_NULL_PTR == -1 && RX_ERR_MISALIGNED == -2 &&
                   RX_ERR_LEN_OVERFLOW == -3 && RX_ERR_ADDR_WRAP == -4 && RX_ERR_OVERLAP == -5 &&
                   RX_ERR_INVALID_META == -6,
               "status codes");

static uint64_t xorshift64(uint64_t *state) {
    uint64_t x = *state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    *state = x;
    return x;
}

static void test_empty_slices(void) {
    rx_verified_slice_t out = {123, 456, 789};

    /* Empty slice with NULL pointer is valid per SPEC.spec line 35 */
    rx_raw_tainted_slice_t r_null = {0u, 0u, 8u, 8u};
    assert(rx_validate_slice(r_null, &out) == RX_OK);
    assert(out.ptr == 0u && out.elem_count == 0u && out.byte_len == 0u);

    /* Empty slice with unaligned pointer is also valid */
    rx_raw_tainted_slice_t r_unaligned = {0x1003u, 0u, 8u, 8u};
    assert(rx_validate_slice(r_unaligned, &out) == RX_OK);
    assert(out.elem_count == 0u && out.byte_len == 0u);

    /* Empty slice is disjoint with any valid non-empty slice */
    rx_verified_slice_t vs = {0, 0, 0}, vd = {0, 0, 0};
    rx_raw_tainted_slice_t live = {0x4000u, 16u, 8u, 8u};
    assert(rx_validate_disjoint_pair(r_null, live, &vs, &vd) == RX_OK);
    assert(rx_validate_disjoint_pair(live, r_null, &vs, &vd) == RX_OK);
}

static void test_error_boundaries(void) {
    rx_verified_slice_t out = {0, 0, 0};

    /* Invalid metadata */
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, 1u, 0u, 1u}, &out) == RX_ERR_INVALID_META);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, 1u, 4u, 0u}, &out) == RX_ERR_INVALID_META);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, 1u, 4u, 3u}, &out) == RX_ERR_INVALID_META);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, 1u, 4u, 4u}, NULL) == RX_ERR_INVALID_META);

    /* NULL pointer with non-zero length */
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0u, 1u, 1u, 1u}, &out) == RX_ERR_NULL_PTR);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0u, 100u, 8u, 8u}, &out) == RX_ERR_NULL_PTR);

    /* Misaligned pointers across power-of-two alignments */
    uint64_t aligns[] = {2u, 4u, 8u, 16u, 64u};
    for (size_t i = 0; i < sizeof(aligns) / sizeof(aligns[0]); ++i) {
        uint64_t a = aligns[i];
        assert(rx_validate_slice((rx_raw_tainted_slice_t){0x10000u + 1u, 1u, a, a}, &out) == RX_ERR_MISALIGNED);
        assert(rx_validate_slice((rx_raw_tainted_slice_t){0x10000u + (a - 1u), 1u, a, a}, &out) == RX_ERR_MISALIGNED);
        assert(rx_validate_slice((rx_raw_tainted_slice_t){0x10000u, 4u, a, a}, &out) == RX_OK);
        assert(out.byte_len == 4u * a);
    }

    /* Byte-length multiplication overflow */
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, UINT64_MAX, 2u, 2u}, &out) == RX_ERR_LEN_OVERFLOW);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){0x1000u, (UINT64_MAX / 8u) + 1u, 8u, 8u}, &out) == RX_ERR_LEN_OVERFLOW);

    /* Address wraparound (SPEC.spec: ptr <= UINT64_MAX - byte_len) */
    assert(rx_validate_slice((rx_raw_tainted_slice_t){UINT64_MAX, 1u, 1u, 1u}, &out) == RX_ERR_ADDR_WRAP);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){UINT64_MAX - 16u, 16u, 1u, 1u}, &out) == RX_OK);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){UINT64_MAX - 15u, 16u, 1u, 1u}, &out) == RX_ERR_ADDR_WRAP);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){UINT64_MAX - 15u, 1u, 8u, 8u}, &out) == RX_OK);
    assert(rx_validate_slice((rx_raw_tainted_slice_t){UINT64_MAX - 15u, 2u, 8u, 8u}, &out) == RX_ERR_ADDR_WRAP);
}

static void test_disjoint_and_overlap_cases(void) {
    rx_verified_slice_t vs = {0, 0, 0}, vd = {0, 0, 0};

    /* Exact adjacent non-overlapping intervals [0x2000, 0x2040) and [0x2040, 0x2080) */
    rx_raw_tainted_slice_t a = {0x2000u, 64u, 1u, 1u};
    rx_raw_tainted_slice_t b = {0x2040u, 64u, 1u, 1u};
    assert(rx_validate_disjoint_pair(a, b, &vs, &vd) == RX_OK);
    assert(rx_validate_disjoint_pair(b, a, &vs, &vd) == RX_OK);

    /* Identical overlap */
    assert(rx_validate_disjoint_pair(a, a, &vs, &vd) == RX_ERR_OVERLAP);

    /* 1-byte boundary overlap [0x2000, 0x2040) and [0x203f, 0x207f) */
    rx_raw_tainted_slice_t c = {0x203fu, 64u, 1u, 1u};
    assert(rx_validate_disjoint_pair(a, c, &vs, &vd) == RX_ERR_OVERLAP);
    assert(rx_validate_disjoint_pair(c, a, &vs, &vd) == RX_ERR_OVERLAP);

    /* Nested overlap [0x2010, 0x2020) inside [0x2000, 0x2040) */
    rx_raw_tainted_slice_t inner = {0x2010u, 16u, 1u, 1u};
    assert(rx_validate_disjoint_pair(a, inner, &vs, &vd) == RX_ERR_OVERLAP);
    assert(rx_validate_disjoint_pair(inner, a, &vs, &vd) == RX_ERR_OVERLAP);
}

static void test_randomized_symmetry(void) {
    uint64_t seed = 0x524154544C455832ULL;
    size_t disjoint_count = 0;
    size_t overlap_count = 0;

    for (size_t i = 0; i < 10000; ++i) {
        uint64_t base_a = 0x10000u + (xorshift64(&seed) % 4096u);
        uint64_t len_a = xorshift64(&seed) % 512u;
        uint64_t base_b = 0x10000u + (xorshift64(&seed) % 4096u);
        uint64_t len_b = xorshift64(&seed) % 512u;

        rx_raw_tainted_slice_t sa = {base_a, len_a, 1u, 1u};
        rx_raw_tainted_slice_t sb = {base_b, len_b, 1u, 1u};

        rx_verified_slice_t va1, vb1, vb2, va2;
        int32_t rc1 = rx_validate_disjoint_pair(sa, sb, &va1, &vb1);
        int32_t rc2 = rx_validate_disjoint_pair(sb, sa, &vb2, &va2);
        assert(rc1 == rc2);
        assert(rc1 == RX_OK || rc1 == RX_ERR_OVERLAP);

        if (rc1 == RX_OK) {
            ++disjoint_count;
            assert(len_a == 0u || len_b == 0u || base_a + len_a <= base_b || base_b + len_b <= base_a);
        } else {
            ++overlap_count;
            assert(len_a > 0u && len_b > 0u && base_a < base_b + len_b && base_b < base_a + len_a);
        }
    }

    assert(disjoint_count > 1000 && overlap_count > 500);
    printf("[PASS] P1-02a slice_guard: boundaries + 10,000 randomized symmetry trials "
           "(disjoint=%zu, overlap=%zu)\n",
           disjoint_count, overlap_count);
}

/* The checks as SPEC.spec writes them, in the order in which the header makes them */
static int32_t expected_status(rx_raw_tainted_slice_t r) {
    unsigned __int128 bytes = (unsigned __int128)r.elem_count * r.elem_size;
    int bits_in_align = 0;
    for (int i = 0; i < 64; ++i) {
        bits_in_align += (int)(r.align >> i & 1u);
    }
    return r.elem_size == 0u || bits_in_align != 1 ? RX_ERR_INVALID_META
           : r.elem_count == 0u                    ? RX_OK
           : r.ptr == 0u                           ? RX_ERR_NULL_PTR
           : r.ptr % r.align != 0u                 ? RX_ERR_MISALIGNED
           : bytes > UINT64_MAX                    ? RX_ERR_LEN_OVERFLOW
           : r.ptr + bytes > UINT64_MAX            ? RX_ERR_ADDR_WRAP
                                                   : RX_OK;
}

static int is_slice(rx_verified_slice_t v, uint64_t ptr, uint64_t elem_count, uint64_t byte_len) {
    return v.ptr == ptr && v.elem_count == elem_count && v.byte_len == byte_len;
}

static int is_checked(rx_verified_slice_t v, rx_raw_tainted_slice_t r) {
    return is_slice(v, r.ptr, r.elem_count, r.elem_count * r.elem_size);
}

/* Where 64-bit arithmetic goes wrong, if anywhere */
static const uint64_t EDGES[] = {
    0u, 1u, 2u, 3u, 4u, 5u, 7u, 8u, 9u, 16u, 24u, 64u, 4096u,
    (1ULL << 32) - 1u, 1ULL << 32, (1ULL << 32) + 1u,
    (1ULL << 61) - 1u, 1ULL << 61, (1ULL << 61) + 1u,
    (1ULL << 62) - 1u, 1ULL << 62, (1ULL << 63) - 1u, 1ULL << 63, (1ULL << 63) + 1u,
    UINT64_MAX / 3u, UINT64_MAX / 5u,
    UINT64_MAX - 16u, UINT64_MAX - 15u, UINT64_MAX - 8u, UINT64_MAX - 7u, UINT64_MAX - 1u, UINT64_MAX,
};
enum { EDGE_COUNT = sizeof(EDGES) / sizeof(EDGES[0]) };

static void test_all_edges(void) {
    size_t by_status[7] = {0};
    for (size_t i = 0; i < (size_t)EDGE_COUNT * EDGE_COUNT * EDGE_COUNT * EDGE_COUNT; ++i) {
        rx_raw_tainted_slice_t r = {EDGES[i % EDGE_COUNT], EDGES[i / EDGE_COUNT % EDGE_COUNT],
                                    EDGES[i / EDGE_COUNT / EDGE_COUNT % EDGE_COUNT],
                                    EDGES[i / EDGE_COUNT / EDGE_COUNT / EDGE_COUNT]};
        rx_verified_slice_t out = {11, 22, 33};
        int32_t status = rx_validate_slice(r, &out);
        assert(status == expected_status(r));
        assert(status == RX_OK ? is_checked(out, r) : is_slice(out, 11, 22, 33));
        ++by_status[-status];
    }
    for (int i = 0; i < 7; ++i) {
        assert(i == -RX_ERR_OVERLAP ? by_status[i] == 0u : by_status[i] > 100u);
    }
    printf("  Slices at the edges of 64-bit arithmetic : %zu\n",
           (size_t)EDGE_COUNT * EDGE_COUNT * EDGE_COUNT * EDGE_COUNT);
}

/* A slice of random numbers that is near another one, or near either end of the address space */
static rx_raw_tainted_slice_t random_slice(uint64_t *seed) {
    static const uint64_t BASES[] = {0x10000u, 0x10000u, 0x10000u, 0u, UINT64_MAX - 63u};
    uint64_t size = 1u + xorshift64(seed) % 8u;
    rx_raw_tainted_slice_t r = {BASES[xorshift64(seed) % 5u] + xorshift64(seed) % 64u, xorshift64(seed) % 8u,
                                size, 1ULL << xorshift64(seed) % 3u};
    if (xorshift64(seed) % 8u == 0u) { /* One field with nothing to do with the others */
        uint64_t *fields[] = {&r.ptr, &r.elem_count, &r.elem_size, &r.align};
        *fields[xorshift64(seed) % 4u] = EDGES[xorshift64(seed) % EDGE_COUNT];
    }
    return r;
}

static void test_random_pairs(void) {
    enum { TRIALS = 1000000 };
    uint64_t seed = 0x2026122347415445ULL;
    size_t by_status[7] = {0};
    for (size_t i = 0; i < TRIALS; ++i) {
        rx_raw_tainted_slice_t src = random_slice(&seed), dst = random_slice(&seed);
        int32_t expected = expected_status(src) != RX_OK ? expected_status(src) : expected_status(dst);
        if (expected == RX_OK && src.elem_count != 0u && dst.elem_count != 0u) {
            unsigned __int128 src_end = src.ptr + (unsigned __int128)src.elem_count * src.elem_size;
            unsigned __int128 dst_end = dst.ptr + (unsigned __int128)dst.elem_count * dst.elem_size;
            expected = src.ptr < dst_end && dst.ptr < src_end ? RX_ERR_OVERLAP : RX_OK;
        }
        rx_verified_slice_t vs = {11, 22, 33}, vd = {44, 55, 66};
        int32_t status = rx_validate_disjoint_pair(src, dst, &vs, &vd);
        assert(status == expected);
        if (status == RX_OK) {
            assert(is_checked(vs, src) && is_checked(vd, dst));
        } else {
            assert(is_slice(vs, 11, 22, 33) && is_slice(vd, 44, 55, 66));
        }
        ++by_status[-status];
    }
    for (int i = 0; i < 7; ++i) {
        assert(by_status[i] > 100u);
    }

    /* Nowhere to put one of the results */
    rx_raw_tainted_slice_t a = {0x2000u, 64u, 1u, 1u}, b = {0x2040u, 64u, 1u, 1u};
    rx_verified_slice_t out = {11, 22, 33};
    assert(rx_validate_disjoint_pair(a, b, NULL, &out) == RX_ERR_INVALID_META);
    assert(rx_validate_disjoint_pair(a, b, &out, NULL) == RX_ERR_INVALID_META);
    assert(rx_validate_disjoint_pair(a, b, NULL, NULL) == RX_ERR_INVALID_META);
    assert(is_slice(out, 11, 22, 33));
    printf("  Random pairs of slices                   : %d\n", TRIALS);
}

int main(void) {
    test_empty_slices();
    test_error_boundaries();
    test_disjoint_and_overlap_cases();
    test_all_edges();
    test_random_pairs();
    test_randomized_symmetry();
    return 0;
}
