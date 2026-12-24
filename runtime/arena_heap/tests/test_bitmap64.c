/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * Exhaustive boundary + 10,000-step randomized differential unit tests for P1-01a
 * (`runtime/arena_heap/bitmap64.h`), checking all 5 requirements in P1-01a/CONTEXT.md.
 */

#include "../bitmap64.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The checks below compare results with the header's own names, so those need fixed, distinct values */
_Static_assert(RX_FREE_OK == 0 && RX_FREE_ERR_OUT_OF_RANGE == 1 && RX_FREE_ERR_DOUBLE_FREE == 2,
               "result codes");

static void assert_or_die(int cond, const char *msg) {
    if (!cond) {
        fprintf(stderr, "[FAIL] %s\n", msg);
        exit(1);
    }
}

static uint64_t splitmix64(uint64_t *state) {
    uint64_t z = (*state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

int main(void) {
    /* 1. Empty bitmap -> 64 sequential allocations cover 0..63 uniquely */
    RxSlabBitmap64 bm = rx_bitmap64_empty();
    assert_or_die(bm.bits == 0ULL && rx_bitmap64_live_count(bm) == 0U, "empty bitmap invariant");

    for (uint8_t expected = 0; expected < 64U; expected++) {
        uint8_t idx = 255U;
        assert_or_die(rx_bitmap64_alloc_slot(&bm, &idx), "sequential alloc must succeed");
        assert_or_die(idx == expected, "lowest free bit must be allocated in order 0..63");
        assert_or_die(rx_bitmap64_is_allocated(bm, idx), "allocated slot must read live");
        assert_or_die(rx_bitmap64_live_count(bm) == (uint8_t)(expected + 1U), "live_count increments");
    }

    /* 2. Full bitmap -> 65th allocation returns false and preserves u64::MAX */
    uint8_t dummy = 99U;
    assert_or_die(!rx_bitmap64_alloc_slot(&bm, &dummy), "full bitmap must reject 65th alloc");
    assert_or_die(bm.bits == 0xFFFFFFFFFFFFFFFFULL && dummy == 99U, "full bitmap and output unchanged");

    for (unsigned idx = 0; idx < 256U; idx++) {
        assert_or_die(rx_bitmap64_is_allocated(bm, (uint8_t)idx) == (idx < 64U), "only slots 0..63 can be live");
    }

    /* 3. Free edges (0, 31, 63) and re-allocate without disturbing other 61 slots */
    const uint8_t edges[3] = {0U, 31U, 63U};
    for (int i = 0; i < 3; i++) {
        assert_or_die(rx_bitmap64_free_slot(&bm, edges[i]) == RX_FREE_OK, "free edge slot");
        assert_or_die(!rx_bitmap64_is_allocated(bm, edges[i]), "freed edge slot reads free");
    }
    assert_or_die(rx_bitmap64_live_count(bm) == 61U, "live_count == 61 after 3 frees");

    /* 4. Double-free and out-of-range rejection without mutating bits */
    uint64_t snapshot = bm.bits;
    assert_or_die(rx_bitmap64_free_slot(&bm, 31U) == RX_FREE_ERR_DOUBLE_FREE, "double-free rejected");
    assert_or_die(rx_bitmap64_free_slot(&bm, 64U) == RX_FREE_ERR_OUT_OF_RANGE, "idx=64 rejected");
    assert_or_die(rx_bitmap64_free_slot(&bm, 255U) == RX_FREE_ERR_OUT_OF_RANGE, "idx=255 rejected");
    assert_or_die(bm.bits == snapshot, "rejected frees must not mutate bitmap");

    /* Re-allocating reuses 0, 31, 63 in ascending order */
    for (int i = 0; i < 3; i++) {
        uint8_t idx = 255U;
        assert_or_die(rx_bitmap64_alloc_slot(&bm, &idx) && idx == edges[i], "re-alloc exact edge slot");
    }
    assert_or_die(rx_bitmap64_live_count(bm) == 64U, "back to 64 live slots");

    /* 5. 10,000-step randomized differential check against a reference bool[64] model */
    bm = rx_bitmap64_empty();
    bool ref[64];
    memset(ref, 0, sizeof(ref));
    uint8_t ref_live = 0U;
    uint64_t rng = 0x20261221B174064ULL;

    for (int step = 0; step < 10000; step++) {
        uint64_t r = splitmix64(&rng);
        if ((r & 1ULL) == 0ULL) {
            uint8_t idx = 255U;
            bool ok = rx_bitmap64_alloc_slot(&bm, &idx);
            int ref_idx = -1;
            for (int j = 0; j < 64; j++) {
                if (!ref[j]) { ref_idx = j; break; }
            }
            if (ref_idx < 0) {
                assert_or_die(!ok, "ref full => alloc returns false");
            } else {
                assert_or_die(ok && idx == (uint8_t)ref_idx, "alloc matches lowest free ref index");
                ref[ref_idx] = true;
                ref_live++;
            }
        } else {
            uint8_t target = (uint8_t)((r >> 8) % 70ULL); /* includes 64..69 out-of-range */
            RxFreeResult res = rx_bitmap64_free_slot(&bm, target);
            if (target >= 64U) {
                assert_or_die(res == RX_FREE_ERR_OUT_OF_RANGE, "ref out-of-range matches");
            } else if (!ref[target]) {
                assert_or_die(res == RX_FREE_ERR_DOUBLE_FREE, "ref double-free matches");
            } else {
                assert_or_die(res == RX_FREE_OK, "ref free ok matches");
                ref[target] = false;
                ref_live--;
            }
        }
        assert_or_die(rx_bitmap64_live_count(bm) == ref_live, "live_count matches ref");
        for (uint8_t j = 0; j < 64U; j++) {
            assert_or_die(rx_bitmap64_is_allocated(bm, j) == ref[j], "every bit matches ref");
        }
    }

    printf("[PASS] P1-01a SlabBitmap64 core: 5 boundary suites + 10,000-step model diff passed.\n");
    return 0;
}
