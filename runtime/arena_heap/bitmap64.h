/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-01a: 64-Slot Slab Bitmap Allocator Core.
 * Matches frozen contract `tasks/P1-01-arena-heap/P1-01a-bitmap-core/SPEC.spec`
 * and dual-kernel formal theorems in `verified_libs/rattlex_core/src/Bitmap64.antt`.
 */

#ifndef RATTLEX_ARENA_HEAP_BITMAP64_H
#define RATTLEX_ARENA_HEAP_BITMAP64_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint64_t bits;
} RxSlabBitmap64;

typedef enum {
    RX_FREE_OK = 0,
    RX_FREE_ERR_OUT_OF_RANGE = 1,
    RX_FREE_ERR_DOUBLE_FREE = 2,
} RxFreeResult;

static inline RxSlabBitmap64 rx_bitmap64_empty(void) {
    RxSlabBitmap64 bm;
    bm.bits = 0ULL;
    return bm;
}

static inline bool rx_bitmap64_is_allocated(RxSlabBitmap64 bm, uint8_t idx) {
    if (idx >= 64U) return false;
    return ((bm.bits >> idx) & 1ULL) != 0ULL;
}

static inline uint8_t rx_bitmap64_live_count(RxSlabBitmap64 bm) {
    return (uint8_t)__builtin_popcountll(bm.bits);
}

/*
 * Allocate lowest free slot index (0..63).
 * Returns true and writes *out_idx on success; returns false iff all 64 slots are live.
 * Guards against UB: never invokes __builtin_ctzll(0).
 */
static inline bool rx_bitmap64_alloc_slot(RxSlabBitmap64 *bm, uint8_t *out_idx) {
    uint64_t free_mask = ~bm->bits;
    if (free_mask == 0ULL) {
        return false;
    }
    uint8_t idx = (uint8_t)__builtin_ctzll(free_mask);
    bm->bits |= (1ULL << idx);
    *out_idx = idx;
    return true;
}

/*
 * Free slot idx (0..63).
 * Rejects out-of-range (>= 64) and double-free (already free) without mutating bm->bits.
 */
static inline RxFreeResult rx_bitmap64_free_slot(RxSlabBitmap64 *bm, uint8_t idx) {
    if (idx >= 64U) {
        return RX_FREE_ERR_OUT_OF_RANGE;
    }
    uint64_t bit = 1ULL << idx;
    if ((bm->bits & bit) == 0ULL) {
        return RX_FREE_ERR_DOUBLE_FREE;
    }
    bm->bits &= ~bit;
    return RX_FREE_OK;
}

#endif /* RATTLEX_ARENA_HEAP_BITMAP64_H */
