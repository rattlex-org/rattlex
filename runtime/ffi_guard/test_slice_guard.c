/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-02a: Exhaustive boundary & 10,000-trial symmetry test suite for slice_guard.h.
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

int main(void) {
    test_empty_slices();
    test_error_boundaries();
    test_disjoint_and_overlap_cases();
    test_randomized_symmetry();
    return 0;
}
