/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P1-02b/P1-02c Unverified Reference C Prototype (Guarded Shared Library `.so`):
 * Demonstrates the #[export_guarded_c] ABI boundary wrapping pure inner C kernels
 * with `rx_validate_slice` and `rx_validate_disjoint_pair` before dereferencing
 * any external pointer.
 *
 * IMPORTANT: This is an unverified C RLE ("RXZ1") + CRC-32 prototype for testing
 * the FFI guard and Python zero-copy buffer protocol—NOT formally verified `zlib`.
 * The `rattle` compiler is now bootstrapped (`bootstrap-af61b0992`); real `.rt`
 * `rattle/examples/zlib` guarded bindings are scheduled for `v0.3` or later (`P1-02b`/`P1-02c`).
 *
 * Frame format for lossless RLE/literal stream (magic "RXZ1"):
 *   [0..4)  : "RXZ1"
 *   [4..12) : original byte length (little-endian u64)
 *   [12..16): CRC-32 (IEEE 802.3) of original payload (little-endian u32)
 *   [16..)  : packet stream:
 *               tag < 128 : literal run of (tag + 1) bytes follows
 *               tag >= 128: repeat run of (tag - 128 + 3) copies of next byte
 */

#include <stdint.h>
#include <stddef.h>
#include <string.h>

#include "slice_guard.h"

#define RX_ERR_OUTPUT_TOO_SMALL ((int32_t)-7)
#define RX_ERR_CORRUPT_STREAM   ((int32_t)-8)

#define RX_FRAME_HEADER_LEN 16u

static uint32_t crc32_ieee(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint32_t)data[i];
        for (int b = 0; b < 8; ++b) {
            uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

static void put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
    p[2] = (uint8_t)((v >> 16) & 0xFFu);
    p[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static void put_u64_le(uint8_t *p, uint64_t v) {
    for (size_t i = 0; i < 8; ++i) {
        p[i] = (uint8_t)((v >> (i * 8u)) & 0xFFu);
    }
}

static uint32_t get_u32_le(const uint8_t *p) {
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

static uint64_t get_u64_le(const uint8_t *p) {
    uint64_t v = 0;
    for (size_t i = 0; i < 8; ++i) {
        v |= ((uint64_t)p[i]) << (i * 8u);
    }
    return v;
}

/* Validate out_len pointer as an aligned 8-byte u64 slot disjoint from src and dst. */
static int32_t validate_out_u64(
    uint64_t out_len_ptr,
    rx_verified_slice_t vs,
    rx_verified_slice_t vd,
    rx_verified_slice_t *vout
) {
    rx_raw_tainted_slice_t raw_out = {out_len_ptr, 1u, sizeof(uint64_t), _Alignof(uint64_t)};
    int32_t rc = rx_validate_slice(raw_out, vout);
    if (rc != RX_OK) {
        return rc;
    }
    if (!rx_slices_disjoint(*vout, vs) || !rx_slices_disjoint(*vout, vd)) {
        return RX_ERR_OVERLAP;
    }
    return RX_OK;
}

/* Guarded worst-case compressed size upper bound. */
uint64_t rx_guarded_compress_bound(uint64_t src_len) {
    /* Header (16) + 1 control byte per <=128 literal bytes + src_len */
    uint64_t chunks = (src_len / 128u) + ((src_len % 128u) != 0u ? 1u : 0u);
    if (src_len > UINT64_MAX - RX_FRAME_HEADER_LEN - chunks) {
        return UINT64_MAX;
    }
    return RX_FRAME_HEADER_LEN + src_len + chunks;
}

/*
 * #[export_guarded_c] lossless framed compression entrypoint.
 * All raw integer/pointer arguments are validated by P1-02a before memory access.
 */
int32_t rx_guarded_compress(
    uint64_t src_ptr,
    uint64_t src_len,
    uint64_t dst_ptr,
    uint64_t dst_cap,
    uint64_t out_len_ptr
) {
    rx_raw_tainted_slice_t raw_src = {src_ptr, src_len, 1u, 1u};
    rx_raw_tainted_slice_t raw_dst = {dst_ptr, dst_cap, 1u, 1u};
    rx_verified_slice_t vs, vd, vout;

    int32_t rc = rx_validate_disjoint_pair(raw_src, raw_dst, &vs, &vd);
    if (rc != RX_OK) {
        return rc;
    }
    rc = validate_out_u64(out_len_ptr, vs, vd, &vout);
    if (rc != RX_OK) {
        return rc;
    }

    if (vd.byte_len < RX_FRAME_HEADER_LEN) {
        return RX_ERR_OUTPUT_TOO_SMALL;
    }

    const uint8_t *src = (const uint8_t *)(uintptr_t)vs.ptr;
    uint8_t *dst = (uint8_t *)(uintptr_t)vd.ptr;
    uint64_t *out_len = (uint64_t *)(uintptr_t)vout.ptr;
    size_t n = (size_t)vs.byte_len;
    size_t cap = (size_t)vd.byte_len;

    dst[0] = 'R';
    dst[1] = 'X';
    dst[2] = 'Z';
    dst[3] = '1';
    put_u64_le(dst + 4, (uint64_t)n);
    put_u32_le(dst + 12, crc32_ieee(src, n));

    size_t pos = 0;
    size_t out = RX_FRAME_HEADER_LEN;
    while (pos < n) {
        /* Detect run of >= 3 identical bytes (max run = 130) */
        size_t run = 1;
        while (pos + run < n && run < 130u && src[pos + run] == src[pos]) {
            ++run;
        }
        if (run >= 3u) {
            if (out + 2u > cap) {
                return RX_ERR_OUTPUT_TOO_SMALL;
            }
            dst[out++] = (uint8_t)(128u + (run - 3u));
            dst[out++] = src[pos];
            pos += run;
        } else {
            size_t lit_start = pos;
            size_t lit_len = 0;
            while (pos < n && lit_len < 128u) {
                size_t ahead = 1;
                while (pos + ahead < n && ahead < 3u && src[pos + ahead] == src[pos]) {
                    ++ahead;
                }
                if (ahead >= 3u) {
                    break;
                }
                ++pos;
                ++lit_len;
            }
            if (out + 1u + lit_len > cap) {
                return RX_ERR_OUTPUT_TOO_SMALL;
            }
            dst[out++] = (uint8_t)(lit_len - 1u);
            memcpy(dst + out, src + lit_start, lit_len);
            out += lit_len;
        }
    }

    *out_len = (uint64_t)out;
    return RX_OK;
}

/*
 * #[export_guarded_c] lossless framed decompression entrypoint.
 * Validates all bounds, header length, packet lengths, and CRC-32.
 */
int32_t rx_guarded_decompress(
    uint64_t src_ptr,
    uint64_t src_len,
    uint64_t dst_ptr,
    uint64_t dst_cap,
    uint64_t out_len_ptr
) {
    rx_raw_tainted_slice_t raw_src = {src_ptr, src_len, 1u, 1u};
    rx_raw_tainted_slice_t raw_dst = {dst_ptr, dst_cap, 1u, 1u};
    rx_verified_slice_t vs, vd, vout;

    int32_t rc = rx_validate_disjoint_pair(raw_src, raw_dst, &vs, &vd);
    if (rc != RX_OK) {
        return rc;
    }
    rc = validate_out_u64(out_len_ptr, vs, vd, &vout);
    if (rc != RX_OK) {
        return rc;
    }

    if (vs.byte_len < RX_FRAME_HEADER_LEN) {
        return RX_ERR_CORRUPT_STREAM;
    }

    const uint8_t *src = (const uint8_t *)(uintptr_t)vs.ptr;
    uint8_t *dst = (uint8_t *)(uintptr_t)vd.ptr;
    uint64_t *out_len = (uint64_t *)(uintptr_t)vout.ptr;
    size_t n = (size_t)vs.byte_len;
    size_t cap = (size_t)vd.byte_len;

    if (src[0] != 'R' || src[1] != 'X' || src[2] != 'Z' || src[3] != '1') {
        return RX_ERR_CORRUPT_STREAM;
    }

    uint64_t expected_len = get_u64_le(src + 4);
    uint32_t expected_crc = get_u32_le(src + 12);
    if (expected_len > (uint64_t)cap) {
        return RX_ERR_OUTPUT_TOO_SMALL;
    }

    size_t pos = RX_FRAME_HEADER_LEN;
    size_t out = 0;
    while (pos < n) {
        uint8_t tag = src[pos++];
        if (tag < 128u) {
            size_t lit_len = (size_t)tag + 1u;
            if (pos + lit_len > n || out + lit_len > (size_t)expected_len) {
                return RX_ERR_CORRUPT_STREAM;
            }
            memcpy(dst + out, src + pos, lit_len);
            pos += lit_len;
            out += lit_len;
        } else {
            size_t run_len = (size_t)(tag - 128u) + 3u;
            if (pos >= n || out + run_len > (size_t)expected_len) {
                return RX_ERR_CORRUPT_STREAM;
            }
            uint8_t val = src[pos++];
            memset(dst + out, val, run_len);
            out += run_len;
        }
    }

    if ((uint64_t)out != expected_len) {
        return RX_ERR_CORRUPT_STREAM;
    }
    if (crc32_ieee(dst, out) != expected_crc) {
        return RX_ERR_CORRUPT_STREAM;
    }

    *out_len = (uint64_t)out;
    return RX_OK;
}

/*
 * #[export_guarded_c] 8-byte aligned typed u64 slice kernel:
 * Exercises align > 1 (8-byte alignment), elem_size > 1 overflow, wraparound,
 * and pairwise disjointness across Python ctypes / memoryview calls.
 */
int32_t rx_guarded_u64_xor_copy(
    uint64_t src_ptr,
    uint64_t elem_count,
    uint64_t dst_ptr,
    uint64_t dst_count,
    uint64_t xor_mask
) {
    rx_raw_tainted_slice_t raw_src = {src_ptr, elem_count, sizeof(uint64_t), _Alignof(uint64_t)};
    rx_raw_tainted_slice_t raw_dst = {dst_ptr, dst_count, sizeof(uint64_t), _Alignof(uint64_t)};
    rx_verified_slice_t vs, vd;

    int32_t rc = rx_validate_disjoint_pair(raw_src, raw_dst, &vs, &vd);
    if (rc != RX_OK) {
        return rc;
    }
    if (vd.elem_count < vs.elem_count) {
        return RX_ERR_OUTPUT_TOO_SMALL;
    }

    const uint64_t *src = (const uint64_t *)(uintptr_t)vs.ptr;
    uint64_t *dst = (uint64_t *)(uintptr_t)vd.ptr;
    for (uint64_t i = 0; i < vs.elem_count; ++i) {
        dst[i] = src[i] ^ xor_mask;
    }
    return RX_OK;
}
