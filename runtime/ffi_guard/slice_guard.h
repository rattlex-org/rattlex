/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-02a: Pure Tainted-Slice Guard & Disjointness Validator.
 * Matches frozen contracts:
 *   - tasks/P1-02-ffi-guard/P1-02a-tainted-slice-guard/SPEC.spec
 *   - tasks/P1-02-ffi-guard/P1-02b-abi-wrapper-codegen/SPEC.spec
 *   - verified_libs/rattlex_core/src/SliceGuard.antt (dual-kernel proved)
 */

#ifndef RATTLEX_FFI_GUARD_SLICE_GUARD_H
#define RATTLEX_FFI_GUARD_SLICE_GUARD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Standard C ABI status codes matching P1-02b SPEC.spec */
#define RX_OK                ((int32_t)0)
#define RX_ERR_NULL_PTR      ((int32_t)-1)
#define RX_ERR_MISALIGNED    ((int32_t)-2)
#define RX_ERR_LEN_OVERFLOW  ((int32_t)-3)
#define RX_ERR_ADDR_WRAP     ((int32_t)-4)
#define RX_ERR_OVERLAP       ((int32_t)-5)
#define RX_ERR_INVALID_META  ((int32_t)-6)

typedef struct {
    uint64_t ptr;
    uint64_t elem_count;
    uint64_t elem_size;
    uint64_t align;
} rx_raw_tainted_slice_t;

typedef struct {
    uint64_t ptr;
    uint64_t elem_count;
    uint64_t byte_len;
} rx_verified_slice_t;

static inline bool rx_is_power_of_two(uint64_t x) {
    return x != 0u && (x & (x - 1u)) == 0u;
}

/*
 * Pure validator corresponding to `validate_slice` in P1-02a SPEC.spec.
 * Never dereferences `r.ptr`; establishes all preconditions of `VerifiedSlice`
 * in `verified_libs/rattlex_core/src/SliceGuard.antt`. On an error, `*out` stays as it was.
 */
static inline int32_t rx_validate_slice(
    rx_raw_tainted_slice_t r,
    rx_verified_slice_t *out
) {
    if (out == NULL || r.elem_size == 0u || !rx_is_power_of_two(r.align)) {
        return RX_ERR_INVALID_META;
    }

    if (r.elem_count == 0u) {
        out->ptr = r.ptr;
        out->elem_count = 0u;
        out->byte_len = 0u;
        return RX_OK;
    }

    if (r.ptr == 0u) {
        return RX_ERR_NULL_PTR;
    }

    if ((r.ptr & (r.align - 1u)) != 0u) {
        return RX_ERR_MISALIGNED;
    }

    if (r.elem_count > UINT64_MAX / r.elem_size) {
        return RX_ERR_LEN_OVERFLOW;
    }

    uint64_t byte_len = r.elem_count * r.elem_size;
    if (r.ptr > UINT64_MAX - byte_len) {
        return RX_ERR_ADDR_WRAP;
    }

    out->ptr = r.ptr;
    out->elem_count = r.elem_count;
    out->byte_len = byte_len;
    return RX_OK;
}

/*
 * Check pairwise byte-interval disjointness of two already-verified slices.
 * Matches `DisjointSlices` in SliceGuard.antt; symmetric and overflow-free.
 */
static inline bool rx_slices_disjoint(rx_verified_slice_t a, rx_verified_slice_t b) {
    if (a.byte_len == 0u || b.byte_len == 0u) {
        return true;
    }
    /* Both a and b satisfy ptr <= UINT64_MAX - byte_len, so end cannot wrap. */
    return (a.ptr + a.byte_len <= b.ptr) || (b.ptr + b.byte_len <= a.ptr);
}

/*
 * Validate an input/output pair and guarantee non-overlapping byte intervals.
 * Corresponds to `validate_disjoint_pair` in P1-02a SPEC.spec. On an error, both outputs stay as they were.
 */
static inline int32_t rx_validate_disjoint_pair(
    rx_raw_tainted_slice_t src,
    rx_raw_tainted_slice_t dst,
    rx_verified_slice_t *out_src,
    rx_verified_slice_t *out_dst
) {
    if (out_src == NULL || out_dst == NULL) {
        return RX_ERR_INVALID_META;
    }

    rx_verified_slice_t vs = {0, 0, 0};
    rx_verified_slice_t vd = {0, 0, 0};

    int32_t rc = rx_validate_slice(src, &vs);
    if (rc != RX_OK) {
        return rc;
    }

    rc = rx_validate_slice(dst, &vd);
    if (rc != RX_OK) {
        return rc;
    }

    if (!rx_slices_disjoint(vs, vd)) {
        return RX_ERR_OVERLAP;
    }

    *out_src = vs;
    *out_dst = vd;
    return RX_OK;
}

#ifdef __cplusplus
}
#endif

#endif /* RATTLEX_FFI_GUARD_SLICE_GUARD_H */
