/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P2-01 + P2-03: Zero-Copy Read-Only mmap `safetensors` Loader & Adversarial Security Suite.
 * Directly validates the formal invariants proven in
 * `verified_libs/rattlex_core/src/SafeTensors.antt` against real Linux read-only `mmap`
 * (`PROT_READ | MAP_PRIVATE`), optionally hardened with `memfd_create` + `F_SEAL_WRITE`
 * (enforcing ASM-002 at the Linux kernel level).
 */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#define RX_ST_MAX_HEADER_LEN 100000000ULL /* 100 MB cap matching SafeTensors.antt */
#define RX_ST_MAX_TENSORS    64

typedef enum {
    RX_ST_OK = 0,
    RX_ST_ERR_TRUNCATED = 1,
    RX_ST_ERR_HEADER_TOO_LARGE = 2,
    RX_ST_ERR_HEADER_OOB = 3,
    RX_ST_ERR_BAD_JSON = 4,
    RX_ST_ERR_BAD_DTYPE = 5,
    RX_ST_ERR_SHAPE_OVERFLOW = 6,
    RX_ST_ERR_INVERTED_OFFSETS = 7,
    RX_ST_ERR_TENSOR_OOB = 8,
    RX_ST_ERR_LEN_MISMATCH = 9,
    RX_ST_ERR_OVERLAP = 10,
    RX_ST_ERR_IO = 11,
} RxStError;

typedef struct {
    char name[64];
    uint64_t dtype_bytes;
    uint64_t elem_count;
    uint64_t rel_start;
    uint64_t rel_end;
    const uint8_t *data_ptr; /* zero-copy pointer directly into read-only mmap */
} RxTensorView;

typedef struct {
    const uint8_t *map_base;
    uint64_t file_size;
    uint64_t header_len;
    uint64_t data_base;
    uint64_t data_size;
    size_t tensor_count;
    RxTensorView tensors[RX_ST_MAX_TENSORS];
} RxSafeTensors;

static uint64_t read_le_u64(const uint8_t *p) {
    return ((uint64_t)p[0])
         | ((uint64_t)p[1] << 8)
         | ((uint64_t)p[2] << 16)
         | ((uint64_t)p[3] << 24)
         | ((uint64_t)p[4] << 32)
         | ((uint64_t)p[5] << 40)
         | ((uint64_t)p[6] << 48)
         | ((uint64_t)p[7] << 56);
}

static void write_le_u64(uint8_t *p, uint64_t v) {
    for (int i = 0; i < 8; i++) p[i] = (uint8_t)((v >> (i * 8)) & 0xFFU);
}

static uint64_t dtype_size_bytes(const char *dt) {
    if (strcmp(dt, "F64") == 0 || strcmp(dt, "I64") == 0 || strcmp(dt, "U64") == 0) return 8;
    if (strcmp(dt, "F32") == 0 || strcmp(dt, "I32") == 0 || strcmp(dt, "U32") == 0) return 4;
    if (strcmp(dt, "F16") == 0 || strcmp(dt, "BF16") == 0 || strcmp(dt, "I16") == 0 || strcmp(dt, "U16") == 0) return 2;
    if (strcmp(dt, "F8_E4M3") == 0 || strcmp(dt, "F8_E5M2") == 0 || strcmp(dt, "I8") == 0 || strcmp(dt, "U8") == 0 || strcmp(dt, "BOOL") == 0) return 1;
    return 0;
}

static void skip_ws(const char **p, const char *end) {
    while (*p < end && (**p == ' ' || **p == '\t' || **p == '\r' || **p == '\n')) (*p)++;
}

static int parse_json_string(const char **p, const char *end, char *out, size_t cap) {
    skip_ws(p, end);
    if (*p >= end || **p != '"') return 0;
    (*p)++;
    size_t n = 0;
    while (*p < end && **p != '"') {
        if (**p == '\\' || (unsigned char)**p < 0x20) return 0;
        if (n + 1 >= cap) return 0;
        out[n++] = *(*p)++;
    }
    if (*p >= end || **p != '"') return 0;
    (*p)++;
    out[n] = '\0';
    return 1;
}

static int parse_json_u64(const char **p, const char *end, uint64_t *out) {
    skip_ws(p, end);
    if (*p >= end || **p < '0' || **p > '9') return 0;
    uint64_t v = 0;
    while (*p < end && **p >= '0' && **p <= '9') {
        uint64_t d = (uint64_t)(**p - '0');
        if (v > (UINT64_MAX - d) / 10ULL) return 0;
        v = v * 10ULL + d;
        (*p)++;
    }
    *out = v;
    return 1;
}

static int expect_char(const char **p, const char *end, char ch) {
    skip_ws(p, end);
    if (*p >= end || **p != ch) return 0;
    (*p)++;
    return 1;
}

static int cmp_tensor_start(const void *a, const void *b) {
    const RxTensorView *ta = (const RxTensorView *)a;
    const RxTensorView *tb = (const RxTensorView *)b;
    if (ta->rel_start < tb->rel_start) return -1;
    if (ta->rel_start > tb->rel_start) return 1;
    if (ta->rel_end < tb->rel_end) return -1;
    if (ta->rel_end > tb->rel_end) return 1;
    return 0;
}

static void rx_safetensors_close(RxSafeTensors *st) {
    if (st->map_base != NULL && st->file_size > 0) {
        munmap((void *)st->map_base, (size_t)st->file_size);
    }
    memset(st, 0, sizeof(*st));
}

/*
 * Zero-copy read-only mmap loader matching `SafeTensors.antt` invariants.
 * ASSUME_ID(ASM-002)
 */
static RxStError rx_safetensors_open_fd(int fd, RxSafeTensors *out) {
    memset(out, 0, sizeof(*out));
    struct stat sb;
    if (fstat(fd, &sb) != 0 || sb.st_size < 0) return RX_ST_ERR_IO;
    uint64_t file_size = (uint64_t)sb.st_size;
    if (file_size < 8ULL) return RX_ST_ERR_TRUNCATED;

    void *mapped = mmap(NULL, (size_t)file_size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (mapped == MAP_FAILED) return RX_ST_ERR_IO;

    out->map_base = (const uint8_t *)mapped;
    out->file_size = file_size;

    uint64_t header_len = read_le_u64(out->map_base);
    if (header_len > RX_ST_MAX_HEADER_LEN) {
        rx_safetensors_close(out);
        return RX_ST_ERR_HEADER_TOO_LARGE;
    }
    if (header_len > file_size - 8ULL) {
        rx_safetensors_close(out);
        return RX_ST_ERR_HEADER_OOB;
    }

    out->header_len = header_len;
    out->data_base = 8ULL + header_len;
    out->data_size = file_size - out->data_base;

    const char *p = (const char *)(out->map_base + 8ULL);
    const char *end = p + header_len;

    if (!expect_char(&p, end, '{')) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
    skip_ws(&p, end);
    if (p < end && *p == '}') {
        p++;
        skip_ws(&p, end);
        if (p != end) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
        return RX_ST_OK;
    }

    while (1) {
        if (out->tensor_count >= RX_ST_MAX_TENSORS) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
        RxTensorView *tv = &out->tensors[out->tensor_count];
        memset(tv, 0, sizeof(*tv));

        if (!parse_json_string(&p, end, tv->name, sizeof(tv->name)) || !expect_char(&p, end, ':')) {
            rx_safetensors_close(out);
            return RX_ST_ERR_BAD_JSON;
        }
        if (!expect_char(&p, end, '{')) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }

        int has_dtype = 0, has_shape = 0, has_offsets = 0;
        while (1) {
            char key[32];
            if (!parse_json_string(&p, end, key, sizeof(key)) || !expect_char(&p, end, ':')) {
                rx_safetensors_close(out);
                return RX_ST_ERR_BAD_JSON;
            }
            if (strcmp(key, "dtype") == 0) {
                char dt[32];
                if (!parse_json_string(&p, end, dt, sizeof(dt))) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
                tv->dtype_bytes = dtype_size_bytes(dt);
                if (tv->dtype_bytes == 0) { rx_safetensors_close(out); return RX_ST_ERR_BAD_DTYPE; }
                has_dtype = 1;
            } else if (strcmp(key, "shape") == 0) {
                if (!expect_char(&p, end, '[')) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
                uint64_t elems = 1;
                skip_ws(&p, end);
                if (p < end && *p == ']') {
                    p++;
                } else {
                    while (1) {
                        uint64_t dim = 0;
                        if (!parse_json_u64(&p, end, &dim)) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }
                        if (dim != 0 && elems > UINT64_MAX / dim) {
                            rx_safetensors_close(out);
                            return RX_ST_ERR_SHAPE_OVERFLOW;
                        }
                        elems *= dim;
                        skip_ws(&p, end);
                        if (p < end && *p == ',') { p++; continue; }
                        if (p < end && *p == ']') { p++; break; }
                        rx_safetensors_close(out);
                        return RX_ST_ERR_BAD_JSON;
                    }
                }
                tv->elem_count = elems;
                has_shape = 1;
            } else if (strcmp(key, "data_offsets") == 0) {
                if (!expect_char(&p, end, '[')
                    || !parse_json_u64(&p, end, &tv->rel_start)
                    || !expect_char(&p, end, ',')
                    || !parse_json_u64(&p, end, &tv->rel_end)
                    || !expect_char(&p, end, ']')) {
                    rx_safetensors_close(out);
                    return RX_ST_ERR_BAD_JSON;
                }
                has_offsets = 1;
            } else {
                rx_safetensors_close(out);
                return RX_ST_ERR_BAD_JSON;
            }
            skip_ws(&p, end);
            if (p < end && *p == ',') { p++; continue; }
            if (p < end && *p == '}') { p++; break; }
            rx_safetensors_close(out);
            return RX_ST_ERR_BAD_JSON;
        }

        if (!has_dtype || !has_shape || !has_offsets) {
            rx_safetensors_close(out);
            return RX_ST_ERR_BAD_JSON;
        }
        if (tv->rel_start > tv->rel_end) {
            rx_safetensors_close(out);
            return RX_ST_ERR_INVERTED_OFFSETS;
        }
        if (tv->rel_end > out->data_size) {
            rx_safetensors_close(out);
            return RX_ST_ERR_TENSOR_OOB;
        }
        if (tv->elem_count > UINT64_MAX / tv->dtype_bytes) {
            rx_safetensors_close(out);
            return RX_ST_ERR_SHAPE_OVERFLOW;
        }
        uint64_t expected_bytes = tv->elem_count * tv->dtype_bytes;
        if (tv->rel_end - tv->rel_start != expected_bytes) {
            rx_safetensors_close(out);
            return RX_ST_ERR_LEN_MISMATCH;
        }

        tv->data_ptr = out->map_base + out->data_base + tv->rel_start;
        out->tensor_count++;

        skip_ws(&p, end);
        if (p < end && *p == ',') { p++; continue; }
        if (p < end && *p == '}') { p++; break; }
        rx_safetensors_close(out);
        return RX_ST_ERR_BAD_JSON;
    }

    skip_ws(&p, end);
    if (p != end) { rx_safetensors_close(out); return RX_ST_ERR_BAD_JSON; }

    /* Verify strict pairwise non-overlapping offsets across all tensors (O(N log N)) */
    if (out->tensor_count > 1) {
        RxTensorView sorted[RX_ST_MAX_TENSORS];
        memcpy(sorted, out->tensors, out->tensor_count * sizeof(RxTensorView));
        qsort(sorted, out->tensor_count, sizeof(RxTensorView), cmp_tensor_start);
        for (size_t i = 1; i < out->tensor_count; i++) {
            if (sorted[i - 1].rel_end > sorted[i].rel_start) {
                rx_safetensors_close(out);
                return RX_ST_ERR_OVERLAP;
            }
        }
    }

    return RX_ST_OK;
}

static void assert_or_die(int cond, const char *msg) {
    if (!cond) {
        fprintf(stderr, "[FAIL] %s\n", msg);
        exit(1);
    }
}

/* Create a sealed in-memory Linux file (enforcing ASM-002 immutability via F_SEAL_WRITE!) */
static int make_sealed_memfd(const uint8_t *bytes, size_t len, int *sealed_ok) {
    *sealed_ok = 0;
#ifdef MFD_ALLOW_SEALING
    int fd = memfd_create("rattlex_st_test", MFD_CLOEXEC | MFD_ALLOW_SEALING);
#else
    int fd = -1;
#endif
    if (fd < 0) {
        char tmpl[] = "/tmp/rattlex_st.XXXXXX";
        fd = mkstemp(tmpl);
        assert_or_die(fd >= 0, "mkstemp fallback");
        unlink(tmpl);
    }
    size_t off = 0;
    while (off < len) {
        ssize_t w = write(fd, bytes + off, len - off);
        assert_or_die(w > 0, "write test safetensors payload");
        off += (size_t)w;
    }
#ifdef F_SEAL_WRITE
    if (fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL) == 0) {
        *sealed_ok = 1;
    }
#endif
    return fd;
}

static RxStError test_raw_image(const uint8_t *bytes, size_t len) {
    int sealed = 0;
    int fd = make_sealed_memfd(bytes, len, &sealed);
    RxSafeTensors st;
    RxStError err = rx_safetensors_open_fd(fd, &st);
    if (err == RX_ST_OK) rx_safetensors_close(&st);
    close(fd);
    return err;
}

static uint8_t *build_st_image(uint64_t declared_header_len, const char *json, const uint8_t *data, size_t data_len, size_t *out_len) {
    size_t jlen = strlen(json);
    *out_len = 8 + jlen + data_len;
    uint8_t *buf = calloc(1, *out_len);
    assert_or_die(buf != NULL, "calloc image");
    write_le_u64(buf, declared_header_len);
    memcpy(buf + 8, json, jlen);
    if (data && data_len > 0) memcpy(buf + 8 + jlen, data, data_len);
    return buf;
}

int main(void) {
    /* 1. Valid multi-dtype zero-copy read-only mmap test (F32 + BF16 + F8_E4M3) */
    const char *valid_json =
        "{\"w_f32\":{\"dtype\":\"F32\",\"shape\":[2,2],\"data_offsets\":[0,16]},"
        "\"w_bf16\":{\"dtype\":\"BF16\",\"shape\":[4],\"data_offsets\":[16,24]},"
        "\"w_fp8\":{\"dtype\":\"F8_E4M3\",\"shape\":[8],\"data_offsets\":[24,32]}}";
    uint8_t payload[32];
    for (int i = 0; i < 32; i++) payload[i] = (uint8_t)(0xA0 + i);

    size_t valid_len = 0;
    uint8_t *valid_img = build_st_image(strlen(valid_json), valid_json, payload, sizeof(payload), &valid_len);
    int sealed_ok = 0;
    int fd = make_sealed_memfd(valid_img, valid_len, &sealed_ok);

    RxSafeTensors st;
    assert_or_die(rx_safetensors_open_fd(fd, &st) == RX_ST_OK, "valid multi-dtype safetensors must open");
    assert_or_die(st.tensor_count == 3, "must parse 3 tensors");
    assert_or_die(memcmp(st.tensors[0].data_ptr, payload, 16) == 0, "w_f32 zero-copy bytes match");
    assert_or_die(memcmp(st.tensors[1].data_ptr, payload + 16, 8) == 0, "w_bf16 zero-copy bytes match");
    assert_or_die(memcmp(st.tensors[2].data_ptr, payload + 24, 8) == 0, "w_fp8 zero-copy bytes match");

    /* Verify F_SEAL_WRITE actually blocks mutation on the fd (kernel-enforced ASM-002!) */
    if (sealed_ok) {
        uint8_t z = 0;
        ssize_t w = pwrite(fd, &z, 1, 0);
        assert_or_die(w == -1 && errno == EPERM, "sealed memfd must reject writes with EPERM");
    }
    rx_safetensors_close(&st);
    close(fd);
    free(valid_img);

    /* 2. Adversarial Security Attack Matrix (8 attack vectors -> 0 crashes, exact error codes) */
    {
        /* Attack 1: Truncated file (< 8 bytes) */
        uint8_t tiny[4] = {1, 2, 3, 4};
        assert_or_die(test_raw_image(tiny, sizeof(tiny)) == RX_ST_ERR_TRUNCATED, "Attack 1: truncated rejected");
    }
    {
        /* Attack 2: Header DoS (header_len = UINT64_MAX > 100 MB cap) */
        size_t len = 0;
        uint8_t *img = build_st_image(UINT64_MAX, "{}", NULL, 0, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_HEADER_TOO_LARGE, "Attack 2: header DoS rejected");
        free(img);
    }
    {
        /* Attack 3: Header OOB (header_len = 500 > file_size - 8) */
        size_t len = 0;
        uint8_t *img = build_st_image(500, "{}", NULL, 0, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_HEADER_OOB, "Attack 3: header OOB rejected");
        free(img);
    }
    {
        /* Attack 4: Inverted tensor offsets (rel_start > rel_end) */
        const char *j = "{\"t\":{\"dtype\":\"U8\",\"shape\":[4],\"data_offsets\":[8,4]}}";
        size_t len = 0;
        uint8_t *img = build_st_image(strlen(j), j, payload, 16, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_INVERTED_OFFSETS, "Attack 4: inverted offsets rejected");
        free(img);
    }
    {
        /* Attack 5: Tensor OOB (rel_end > data_size) */
        const char *j = "{\"t\":{\"dtype\":\"U8\",\"shape\":[64],\"data_offsets\":[0,64]}}";
        size_t len = 0;
        uint8_t *img = build_st_image(strlen(j), j, payload, 16, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_TENSOR_OOB, "Attack 5: tensor OOB rejected");
        free(img);
    }
    {
        /* Attack 6: Overlapping tensor payloads ([0, 16) overlaps [8, 24)) */
        const char *j =
            "{\"a\":{\"dtype\":\"U8\",\"shape\":[16],\"data_offsets\":[0,16]},"
            "\"b\":{\"dtype\":\"U8\",\"shape\":[16],\"data_offsets\":[8,24]}}";
        size_t len = 0;
        uint8_t *img = build_st_image(strlen(j), j, payload, 32, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_OVERLAP, "Attack 6: overlapping tensors rejected");
        free(img);
    }
    {
        /* Attack 7: Shape * dtype length mismatch */
        const char *j = "{\"t\":{\"dtype\":\"F32\",\"shape\":[4],\"data_offsets\":[0,8]}}";
        size_t len = 0;
        uint8_t *img = build_st_image(strlen(j), j, payload, 32, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_LEN_MISMATCH, "Attack 7: length mismatch rejected");
        free(img);
    }
    {
        /* Attack 8: Shape product u64 overflow */
        const char *j = "{\"t\":{\"dtype\":\"F32\",\"shape\":[1000000000,1000000000,1000],\"data_offsets\":[0,4]}}";
        size_t len = 0;
        uint8_t *img = build_st_image(strlen(j), j, payload, 16, &len);
        assert_or_die(test_raw_image(img, len) == RX_ST_ERR_SHAPE_OVERFLOW, "Attack 8: shape u64 overflow rejected");
        free(img);
    }

    printf("[PASS] P2-01 + P2-03 Zero-Copy Read-Only mmap `safetensors` Suite\n");
    printf("  Valid multi-dtype load   : F32 + BF16 + F8_E4M3 zero-copy exact match\n");
    printf("  Kernel F_SEAL_WRITE lock : %s (enforces ASM-002 immutability)\n",
           sealed_ok ? "ENFORCED (write rejected with EPERM)" : "unavailable in env");
    printf("  Adversarial attacks      : 8/8 rejected cleanly (0 crashes, 0 UB)\n");
    return 0;
}
