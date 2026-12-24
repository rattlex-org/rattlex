/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P2-01 + P2-03: loads `safetensors` files in place through a read-only `mmap` on a real Linux kernel,
 * and tries hostile headers on `runtime/safetensors/safetensors_header.h`.
 *
 * The file is sealed with F_SEAL_WRITE where the kernel can do that, which makes ASM-002 hold: nobody
 * can change its bytes while they are mapped. With RATTLEX_REQUIRE_KERNEL set, as in CI, a kernel that
 * can't fails this test. `test_safetensors_parser.py` tries many more headers.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include "../../runtime/safetensors/safetensors_header.h"

/* The checks below compare results with the header's own names, so those need fixed, distinct values */
_Static_assert(RX_ST_OK == 0 && RX_ST_ERR_TRUNCATED == 1 && RX_ST_ERR_HEADER_TOO_LARGE == 2 &&
                   RX_ST_ERR_HEADER_OOB == 3 && RX_ST_ERR_BAD_JSON == 4 && RX_ST_ERR_BAD_DTYPE == 5 &&
                   RX_ST_ERR_SHAPE_OVERFLOW == 6 && RX_ST_ERR_INVERTED_OFFSETS == 7 &&
                   RX_ST_ERR_TENSOR_OOB == 8 && RX_ST_ERR_LEN_MISMATCH == 9 && RX_ST_ERR_OVERLAP == 10 &&
                   RX_ST_ERR_HOLE == 11 && RX_ST_ERR_MISALIGNED == 12 && RX_ST_ERR_DUPLICATE_NAME == 13 &&
                   RX_ST_ERR_ESCAPED_NAME == 14 && RX_ST_ERR_TOO_MANY_TENSORS == 15,
               "error codes");
_Static_assert(RX_ST_MAX_HEADER_LEN == 100000000, "the format's cap");

#define CAPACITY 8

static void check(int holds, const char *what) {
    if (!holds) {
        fprintf(stderr, "[FAIL] %s\n", what);
        exit(1);
    }
}

typedef struct {
    const uint8_t *base;
    size_t size;
    rx_st_file_t file;
    rx_st_tensor_t tensors[CAPACITY];
} loaded_t;

/* Maps a file read-only and reads its header. ASSUME_ID(ASM-002) */
static rx_st_error_t load(int fd, loaded_t *out) {
    struct stat status;
    check(fstat(fd, &status) == 0 && status.st_size > 0, "fstat");
    out->size = (size_t)status.st_size;
    void *mapped = mmap(NULL, out->size, PROT_READ, MAP_PRIVATE, fd, 0);
    check(mapped != MAP_FAILED, "mmap");
    out->base = mapped;
    return rx_st_parse(out->base, out->size, out->tensors, CAPACITY, &out->file);
}

/* What the kernel says of the mapping at `address`, such as "r--p". */
static void permissions_of(const void *address, char permissions[5]) {
    FILE *maps = fopen("/proc/self/maps", "r");
    check(maps != NULL, "open /proc/self/maps");
    char line[4096];
    unsigned long start, end;
    int found = 0;
    while (!found && fgets(line, sizeof(line), maps) != NULL) {
        found = sscanf(line, "%lx-%lx %4s", &start, &end, permissions) == 3 &&
                start <= (unsigned long)address && (unsigned long)address < end;
    }
    fclose(maps);
    check(found, "find the mapping in /proc/self/maps");
}

/* A file in memory with a header, spaces after it up to `padded_to` bytes, and `data_len` bytes of data. */
static int make_file(uint64_t declared, const char *json, size_t padded_to, size_t data_len) {
    int fd = memfd_create("rattlex_st_test", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    check(fd >= 0, "memfd_create");
    size_t json_len = strlen(json), header_len = json_len < padded_to ? padded_to : json_len;
    size_t size = 8 + header_len + data_len;
    uint8_t *bytes = malloc(size);
    check(bytes != NULL, "malloc");
    memset(bytes, ' ', size);
    for (int i = 0; i < 8; i++) {
        bytes[i] = (uint8_t)(declared >> (8 * i));
    }
    memcpy(bytes + 8, json, json_len);
    for (size_t i = 0; i < data_len; i++) {
        bytes[8 + header_len + i] = (uint8_t)(0xA0 + i);
    }
    check(write(fd, bytes, size) == (ssize_t)size, "write the test file");
    free(bytes);
    return fd;
}

static void test_loading_in_place(int require_kernel) {
    /* Out of order, with all that a real file may have */
    const char *json =
        "{\"__metadata__\":{\"format\":\"pt\",\"note\":\"a \\\"quoted\\\" \\u00e9\"},"
        "\"w.fp8\":{\"dtype\":\"F8_E4M3\",\"shape\":[8],\"data_offsets\":[24,32]},"
        "\"empty\":{\"dtype\":\"I64\",\"shape\":[3,0],\"data_offsets\":[16,16]},"
        "\"w.f32\":{\"shape\":[2,2],\"data_offsets\":[0,16],\"dtype\":\"F32\"},"
        "\"w.bf16\": { \"dtype\" : \"BF16\" , \"shape\" : [ 4 , 1 ] , \"data_offsets\" : [ 16 , 24 ] } }";
    size_t header_len = (strlen(json) + 7) / 8 * 8;
    int fd = make_file(header_len, json, header_len, 32);
    int seals = F_SEAL_WRITE | F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL;
    int sealed = fcntl(fd, F_ADD_SEALS, seals) == 0;
    check(sealed || !require_kernel, "this kernel can't seal a file, and RATTLEX_REQUIRE_KERNEL is set");

    loaded_t st;
    check(load(fd, &st) == RX_ST_OK, "a valid file loads");
    check(st.file.header_len == header_len && st.file.data_base == 8 + header_len && st.file.data_size == 32,
          "where the data is");
    const struct { const char *name; uint64_t dtype_bytes, elem_count, start, end; } expected[] = {
        {"w.f32", 4, 4, 0, 16}, {"empty", 8, 0, 16, 16}, {"w.bf16", 2, 4, 16, 24}, {"w.fp8", 1, 8, 24, 32},
    };
    check(st.file.tensor_count == 4, "the number of tensors");
    for (size_t i = 0; i < 4; i++) {
        const rx_st_tensor_t *t = &st.tensors[i];
        check(t->name_len == strlen(expected[i].name) && memcmp(t->name, expected[i].name, t->name_len) == 0,
              "a tensor's name, in the order of their bytes");
        check(t->name > st.base && t->name < st.base + st.file.data_base, "a name lies in the header");
        check(t->dtype_bytes == expected[i].dtype_bytes && t->elem_count == expected[i].elem_count &&
                  t->rel_start == expected[i].start && t->rel_end == expected[i].end,
              "a tensor's fields");
        const uint8_t *data = st.base + st.file.data_base + t->rel_start;
        check((uintptr_t)data % t->dtype_bytes == 0 || t->elem_count == 0, "a tensor is aligned in memory");
        for (uint64_t k = 0; k < t->rel_end - t->rel_start; k++) {
            check(data[k] == (uint8_t)(0xA0 + t->rel_start + k), "a tensor's bytes, read in place");
        }
    }

    char permissions[5];
    permissions_of(st.base, permissions);
    check(strcmp(permissions, "r--p") == 0, "the mapping is private and read-only");
    if (sealed) {
        uint8_t zero = 0;
        errno = 0;
        check(pwrite(fd, &zero, 1, 0) == -1 && errno == EPERM, "a sealed file refuses a write");
        errno = 0;
        check(ftruncate(fd, 0) == -1 && errno == EPERM, "a sealed file refuses to shrink");
        check(mmap(NULL, st.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0) == MAP_FAILED && errno == EPERM,
              "a sealed file refuses a writable mapping");
    }
    munmap((void *)st.base, st.size);
    close(fd);
    printf("  The kernel seals the file against writes : %s\n", sealed ? "yes (EPERM)" : "UNAVAILABLE HERE");
}

#define TENSOR(name, dtype, shape, offsets) \
    "\"" name "\":{\"dtype\":\"" dtype "\",\"shape\":[" shape "],\"data_offsets\":[" offsets "]}"
#define ONE(dtype, shape, offsets) "{" TENSOR("t", dtype, shape, offsets) "}"
#define TWO(first, second) "{" first "," second "}"

typedef struct {
    rx_st_error_t expected;
    const char *json;
    size_t data_len;
} case_t;

/* Each has one thing wrong, or lies right beside something that is. Headers are padded to 8 bytes. */
static const case_t CASES[] = {
    {RX_ST_OK, "{}", 0},
    {RX_ST_OK, "{ } \t\r\n", 0},
    {RX_ST_OK, "{\"__metadata__\":{}}", 0},
    {RX_ST_OK, ONE("U8", "", "0,1"), 1}, /* No dimensions are one element */
    {RX_ST_OK, ONE("U8", "4,2,1", "0,8"), 8},
    {RX_ST_OK, ONE("F64", "1", "0,8"), 8},
    {RX_ST_OK, ONE("U8", "0,18446744073709551615,18446744073709551615", "0,0"), 0},
    /* The space for data */
    {RX_ST_ERR_TENSOR_OOB, ONE("U8", "9", "0,9"), 8},
    {RX_ST_ERR_HOLE, ONE("U8", "7", "0,7"), 8},
    {RX_ST_ERR_HOLE, ONE("U8", "7", "1,8"), 8},
    {RX_ST_ERR_HOLE, "{}", 1},
    {RX_ST_ERR_INVERTED_OFFSETS, ONE("U8", "4", "8,4"), 8},
    {RX_ST_ERR_LEN_MISMATCH, ONE("F32", "4", "0,8"), 8},
    {RX_ST_ERR_LEN_MISMATCH, ONE("U8", "7", "0,8"), 8},
    {RX_ST_ERR_LEN_MISMATCH, ONE("U8", "9", "0,8"), 8},
    /* Two tensors, also in the other order */
    {RX_ST_OK, TWO(TENSOR("a", "U8", "4", "0,4"), TENSOR("b", "U8", "4", "4,8")), 8},
    {RX_ST_OK, TWO(TENSOR("a", "U8", "4", "4,8"), TENSOR("b", "U8", "4", "0,4")), 8},
    {RX_ST_ERR_OVERLAP, TWO(TENSOR("a", "U8", "5", "0,5"), TENSOR("b", "U8", "4", "4,8")), 8},
    {RX_ST_ERR_OVERLAP, TWO(TENSOR("a", "U8", "4", "4,8"), TENSOR("b", "U8", "5", "0,5")), 8},
    {RX_ST_ERR_OVERLAP, TWO(TENSOR("a", "U8", "8", "0,8"), TENSOR("b", "U8", "8", "0,8")), 8},
    {RX_ST_ERR_HOLE, TWO(TENSOR("a", "U8", "3", "0,3"), TENSOR("b", "U8", "4", "4,8")), 8},
    {RX_ST_ERR_DUPLICATE_NAME, TWO(TENSOR("a", "U8", "4", "0,4"), TENSOR("a", "U8", "4", "4,8")), 8},
    {RX_ST_OK, TWO(TENSOR("a", "U8", "4", "0,4"), TENSOR("a.b", "U8", "4", "4,8")), 8},
    /* Alignment */
    {RX_ST_ERR_MISALIGNED, TWO(TENSOR("a", "U8", "1", "0,1"), TENSOR("b", "F16", "2", "1,5")), 5},
    {RX_ST_ERR_MISALIGNED, TWO(TENSOR("a", "U8", "4", "0,4"), TENSOR("b", "F64", "1", "4,12")), 12},
    {RX_ST_OK, TWO(TENSOR("a", "U8", "4", "0,4"), TENSOR("b", "F32", "1", "4,8")), 8},
    /* Numbers of 64 bits, where a wrong reader would wrap around to something that fits */
    {RX_ST_ERR_SHAPE_OVERFLOW, ONE("U8", "4294967296,4294967296", "0,0"), 0},
    {RX_ST_ERR_SHAPE_OVERFLOW, ONE("F32", "4611686018427387904", "0,0"), 0},
    {RX_ST_ERR_SHAPE_OVERFLOW, ONE("I64", "2305843009213693953", "0,8"), 8},
    {RX_ST_ERR_LEN_MISMATCH, ONE("I64", "2305843009213693951", "0,8"), 8}, /* 2^64 - 8 bytes */
    {RX_ST_ERR_BAD_JSON, ONE("U8", "18446744073709551616", "0,0"), 0},
    {RX_ST_ERR_BAD_JSON, ONE("U8", "8", "18446744073709551616,8"), 8},
    {RX_ST_ERR_TENSOR_OOB, ONE("U8", "18446744073709551615", "0,18446744073709551615"), 8},
    {RX_ST_ERR_BAD_JSON, ONE("U8", "08", "0,8"), 8},
    {RX_ST_ERR_BAD_JSON, ONE("U8", "-8", "0,8"), 8},
    {RX_ST_ERR_BAD_JSON, ONE("U8", "8.0", "0,8"), 8},
    /* Fields */
    {RX_ST_ERR_BAD_DTYPE, ONE("U9", "8", "0,8"), 8},
    {RX_ST_ERR_BAD_DTYPE, ONE("U", "8", "0,8"), 8},
    {RX_ST_ERR_BAD_DTYPE, ONE("U88", "8", "0,8"), 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"shape\":[8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"shape\":[8],\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"dtype\":\"U8\",\"shape\":[8],\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"shape\":[8],\"shape\":[8],\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"shape\":[8],\"data_offsets\":[0,8],\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"shape\":[8],\"data_offsets\":[0,8],\"more\":1}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"more\":,\"dtype\":\"U8\",\"shape\":[8],\"data_offsets\":[0,8]}}", 8},
    {RX_ST_ERR_BAD_JSON, "{\"t\":{\"dtype\":\"U8\",\"shape\":,\"data_offsets\":[0,1]}}", 1},
    {RX_ST_ERR_BAD_JSON, "{\"t\":}", 0},
    /* JSON */
    {RX_ST_ERR_BAD_JSON, " {}", 0},
    {RX_ST_ERR_BAD_JSON, "{", 0},
    {RX_ST_ERR_BAD_JSON, "{}}", 0},
    {RX_ST_ERR_BAD_JSON, "{},", 0},
    {RX_ST_ERR_BAD_JSON, "[]", 0},
    {RX_ST_ERR_BAD_JSON, "{" TENSOR("t", "U8", "8", "0,8") ",}", 8},
    {RX_ST_ERR_BAD_JSON, ONE("U8", "8,", "0,8"), 8},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":1}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":{\"b\":\"c\"}}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":}", 0},
    {RX_ST_OK, "{\"__metadata__\":{\"a\":\"\\b\\f\\n\\r\\t\\/\\\\\\\"\"}}", 0},
    {RX_ST_OK, "{\"__metadata__\":{\"a\":\"\\u0123\\u4567\\u89ab\\ucdef\\uABCD\\uEF00\"}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":\"\\x\"}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":\"\\u123g\"}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":\"\\u123\"}}", 0},
    {RX_ST_ERR_BAD_JSON, "{\"__metadata__\":{\"a\":\"\n\"}}", 0},
    {RX_ST_ERR_DUPLICATE_NAME, "{\"__metadata__\":{},\"__metadata__\":{}}", 0},
    {RX_ST_ERR_ESCAPED_NAME, "{" TENSOR("\\u0074", "U8", "8", "0,8") "}", 8},
};

static void test_headers(void) {
    char what[64];
    for (size_t i = 0; i < sizeof(CASES) / sizeof(CASES[0]); i++) {
        size_t padded = (strlen(CASES[i].json) + 7) / 8 * 8;
        int fd = make_file(padded, CASES[i].json, padded, CASES[i].data_len);
        loaded_t st;
        rx_st_error_t found = load(fd, &st);
        snprintf(what, sizeof(what), "case %zu gives %d, and not %d", i, (int)CASES[i].expected, (int)found);
        check(found == CASES[i].expected, what);
        munmap((void *)st.base, st.size);
        close(fd);
    }
    printf("  Headers at the edges of the rules         : %zu, each with the right answer\n",
           sizeof(CASES) / sizeof(CASES[0]));
}

static void test_the_length_field(void) {
    uint8_t *bytes = calloc(1, 8 + 100000001);
    check(bytes != NULL, "calloc");
    bytes[8] = '{';
    bytes[9] = '}';
    memset(bytes + 10, ' ', 100000001 - 2);
    rx_st_file_t file;
    for (size_t size = 0; size < 8; size++) {
        check(rx_st_parse(bytes, size, NULL, 0, &file) == RX_ST_ERR_TRUNCATED, "a file shorter than 8 bytes");
    }
    const struct { uint64_t declared, size; rx_st_error_t expected; } lengths[] = {
        {0, 8, RX_ST_ERR_BAD_JSON},
        {1, 8, RX_ST_ERR_HEADER_OOB},
        {1, 9, RX_ST_ERR_BAD_JSON},
        {2, 9, RX_ST_ERR_HEADER_OOB},
        {2, 10, RX_ST_OK},
        {100000000, 8 + 100000000 - 1, RX_ST_ERR_HEADER_OOB},
        {100000000, 8 + 100000000, RX_ST_OK},
        {100000001, 8 + 100000001, RX_ST_ERR_HEADER_TOO_LARGE},
        {UINT64_MAX, 10, RX_ST_ERR_HEADER_TOO_LARGE},
        {(uint64_t)2 << 56, 10, RX_ST_ERR_HEADER_TOO_LARGE},
    };
    for (size_t i = 0; i < sizeof(lengths) / sizeof(lengths[0]); i++) {
        for (int k = 0; k < 8; k++) {
            bytes[k] = (uint8_t)(lengths[i].declared >> (8 * k));
        }
        check(rx_st_parse(bytes, lengths[i].size, NULL, 0, &file) == lengths[i].expected, "a header's length");
    }
    free(bytes);
}

/* A hostile header with many tensors must not take time that grows with their square. */
static void test_many_tensors(void) {
    enum { COUNT = 200000, ENTRY = 80 };
    size_t header_len = 1 + (size_t)COUNT * ENTRY;
    uint8_t *bytes = malloc(8 + header_len + COUNT);
    rx_st_tensor_t *tensors = malloc(COUNT * sizeof(*tensors));
    check(bytes != NULL && tensors != NULL, "malloc");
    for (int i = 0; i < 8; i++) {
        bytes[i] = (uint8_t)(header_len >> (8 * i));
    }
    bytes[8] = '{';
    for (int i = 0; i < COUNT; i++) { /* Their bytes run backwards */
        char entry[ENTRY + 1];
        int start = COUNT - 1 - i;
        int length = snprintf(entry, sizeof(entry), "\"%06d\":{\"dtype\":\"U8\",\"shape\":[],\"data_offsets\":[%d,%d]}",
                              (int)(i * 7919LL % COUNT), start, start + 1);
        check(length < ENTRY, "an entry fits");
        memset(entry + length, ' ', (size_t)(ENTRY - length));
        entry[ENTRY - 1] = i == COUNT - 1 ? '}' : ',';
        memcpy(bytes + 9 + (size_t)i * ENTRY, entry, ENTRY);
    }
    rx_st_file_t file;
    check(rx_st_parse(bytes, 8 + header_len + COUNT, tensors, COUNT, &file) == RX_ST_OK, "many tensors load");
    check(file.tensor_count == COUNT, "none of many tensors is lost");
    for (uint64_t i = 0; i < COUNT; i++) {
        check(tensors[i].rel_start == i && tensors[i].rel_end == i + 1, "many tensors are in order");
    }
    check(rx_st_parse(bytes, 8 + header_len + COUNT, tensors, COUNT - 1, &file) == RX_ST_ERR_TOO_MANY_TENSORS,
          "one tensor too many for the caller");
    free(tensors);
    free(bytes);
    printf("  Tensors in one header, in the worst order : %d\n", COUNT);
}

int main(void) {
    printf("P2-01 + P2-03 safetensors files, loaded in place:\n");
    test_loading_in_place(getenv("RATTLEX_REQUIRE_KERNEL") != NULL);
    test_headers();
    test_the_length_field();
    test_many_tensors();
    printf("[PASS] P2-01 + P2-03 safetensors suite\n");
    return 0;
}
