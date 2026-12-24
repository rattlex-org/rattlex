/*
 * Copyright 2026 The RattleX Contributors
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 *
 * P2-01 + P2-03: reads the header of a `safetensors` file, for loading its tensors in place.
 *
 * It follows the format's own rules, which https://github.com/huggingface/safetensors lists: no name
 * twice, only strings in `__metadata__`, and no bytes that belong to no tensor or to two. It is
 * stricter in four ways, so it refuses some files that other readers take:
 *   - each tensor has to be aligned for its type, so that its elements can be read in place, once
 *     the file is mapped at a multiple of 8;
 *   - it knows only the types in `rx_st_dtype_bytes`;
 *   - a tensor has exactly the fields `dtype`, `shape` and `data_offsets`;
 *   - a tensor's name can't contain a `\`, so that two spellings of one name can't pass for two names.
 * It is laxer with text, which it only skips or hands on: it doesn't check that strings are UTF-8, or
 * that `__metadata__` has no key twice and no half of a surrogate pair, such as `\ud800` alone.
 *
 * It has no proof. An accepted file meets the conditions of `SafeTensorsFile` and `TensorEntry` in
 * `verified_libs/rattlex_core/src/SafeTensors.antt`, but only tests show that.
 */

#ifndef RATTLEX_SAFETENSORS_HEADER_H
#define RATTLEX_SAFETENSORS_HEADER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* The format's own cap, and MAX_HEADER_LEN in SafeTensors.antt */
#define RX_ST_MAX_HEADER_LEN ((uint64_t)100000000)

typedef enum {
    RX_ST_OK = 0,
    RX_ST_ERR_TRUNCATED = 1,         /* The file is shorter than its first 8 bytes should be */
    RX_ST_ERR_HEADER_TOO_LARGE = 2,
    RX_ST_ERR_HEADER_OOB = 3,        /* The header would end after the file does */
    RX_ST_ERR_BAD_JSON = 4,          /* Not JSON, or not the fields and types that belong there */
    RX_ST_ERR_BAD_DTYPE = 5,
    RX_ST_ERR_SHAPE_OVERFLOW = 6,    /* A tensor of 2^64 elements or bytes, or more */
    RX_ST_ERR_INVERTED_OFFSETS = 7,
    RX_ST_ERR_TENSOR_OOB = 8,
    RX_ST_ERR_LEN_MISMATCH = 9,      /* The offsets don't fit the shape and the type */
    RX_ST_ERR_OVERLAP = 10,
    RX_ST_ERR_HOLE = 11,             /* Bytes that belong to no tensor */
    RX_ST_ERR_MISALIGNED = 12,
    RX_ST_ERR_DUPLICATE_NAME = 13,
    RX_ST_ERR_ESCAPED_NAME = 14,
    RX_ST_ERR_TOO_MANY_TENSORS = 15, /* More than the caller has room for */
} rx_st_error_t;

typedef struct {
    const uint8_t *name; /* In the header itself, with no zero after it */
    uint64_t name_len;
    uint64_t dtype_bytes;
    uint64_t elem_count;
    uint64_t rel_start; /* From `data_base` on */
    uint64_t rel_end;
} rx_st_tensor_t;

typedef struct {
    uint64_t header_len;
    uint64_t data_base; /* Where the tensors' bytes start in the file */
    uint64_t data_size;
    uint64_t tensor_count;
} rx_st_file_t;

/* ---- JSON ---- */

typedef struct {
    const uint8_t *bytes;
    uint64_t at;
    uint64_t end;
} rx_st_reader_t;

typedef struct {
    const uint8_t *start;
    uint64_t len;
    bool has_escape;
} rx_st_string_t;

static inline void rx_st_skip_space(rx_st_reader_t *r) {
    while (r->at < r->end) {
        uint8_t c = r->bytes[r->at];
        if (c != ' ' && c != '\t' && c != '\r' && c != '\n') {
            return;
        }
        r->at++;
    }
}

/* Takes `c`, and any space before it, if that is what comes next. */
static inline bool rx_st_take(rx_st_reader_t *r, uint8_t c) {
    rx_st_skip_space(r);
    if (r->at == r->end || r->bytes[r->at] != c) {
        return false;
    }
    r->at++;
    return true;
}

static inline bool rx_st_is_hex(uint8_t c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}

/* Takes what follows a `\`. */
static inline bool rx_st_take_escape(rx_st_reader_t *r) {
    if (r->at == r->end) {
        return false;
    }
    switch (r->bytes[r->at++]) {
    case '"': case '\\': case '/': case 'b': case 'f': case 'n': case 'r': case 't':
        return true;
    case 'u':
        for (int i = 0; i < 4; i++) {
            if (r->at == r->end || !rx_st_is_hex(r->bytes[r->at])) {
                return false;
            }
            r->at++;
        }
        return true;
    default:
        return false;
    }
}

/* A string as it is written, with its escapes. */
static inline bool rx_st_take_string(rx_st_reader_t *r, rx_st_string_t *out) {
    if (!rx_st_take(r, '"')) {
        return false;
    }
    uint64_t start = r->at;
    out->start = r->bytes + start;
    out->has_escape = false;
    while (r->at < r->end) {
        uint8_t c = r->bytes[r->at++];
        if (c == '"') {
            out->len = r->at - 1u - start;
            return true;
        }
        if (c < 0x20u) {
            return false;
        }
        if (c == '\\') {
            out->has_escape = true;
            if (!rx_st_take_escape(r)) {
                return false;
            }
        }
    }
    return false;
}

/* A whole number below 2^64, with no sign and no zeros in front, as in JSON. */
static inline bool rx_st_take_number(rx_st_reader_t *r, uint64_t *out) {
    rx_st_skip_space(r);
    uint64_t start = r->at;
    uint64_t value = 0;
    while (r->at < r->end && r->bytes[r->at] >= '0' && r->bytes[r->at] <= '9') {
        uint64_t digit = (uint64_t)(r->bytes[r->at] - '0');
        if (value > (UINT64_MAX - digit) / 10u) {
            return false;
        }
        value = value * 10u + digit;
        r->at++;
    }
    uint64_t digits = r->at - start;
    *out = value;
    return digits == 1u || (digits > 1u && r->bytes[start] != '0');
}

static inline bool rx_st_is(rx_st_string_t string, const char *word) {
    uint64_t i = 0;
    while (i < string.len && word[i] != '\0' && string.start[i] == (uint8_t)word[i]) {
        i++;
    }
    return i == string.len && word[i] == '\0';
}

/* ---- One tensor ---- */

/* An element's size, which is also its alignment, or 0 for a type that isn't known. */
static inline uint64_t rx_st_dtype_bytes(rx_st_string_t dtype) {
    if (rx_st_is(dtype, "F64") || rx_st_is(dtype, "I64") || rx_st_is(dtype, "U64")) {
        return 8;
    }
    if (rx_st_is(dtype, "F32") || rx_st_is(dtype, "I32") || rx_st_is(dtype, "U32")) {
        return 4;
    }
    if (rx_st_is(dtype, "F16") || rx_st_is(dtype, "BF16") || rx_st_is(dtype, "I16") || rx_st_is(dtype, "U16")) {
        return 2;
    }
    if (rx_st_is(dtype, "F8_E4M3") || rx_st_is(dtype, "F8_E5M2") || rx_st_is(dtype, "I8") ||
        rx_st_is(dtype, "U8") || rx_st_is(dtype, "BOOL")) {
        return 1;
    }
    return 0;
}

/* Takes a shape, and multiplies it out. */
static inline rx_st_error_t rx_st_take_shape(rx_st_reader_t *r, uint64_t *elem_count) {
    *elem_count = 1;
    if (!rx_st_take(r, '[')) {
        return RX_ST_ERR_BAD_JSON;
    }
    if (rx_st_take(r, ']')) {
        return RX_ST_OK;
    }
    do {
        uint64_t size;
        if (!rx_st_take_number(r, &size)) {
            return RX_ST_ERR_BAD_JSON;
        }
        if (size != 0u && *elem_count > UINT64_MAX / size) {
            return RX_ST_ERR_SHAPE_OVERFLOW;
        }
        *elem_count *= size;
    } while (rx_st_take(r, ','));
    return rx_st_take(r, ']') ? RX_ST_OK : RX_ST_ERR_BAD_JSON;
}

/* Takes a tensor's fields, in any order. */
static inline rx_st_error_t rx_st_take_fields(rx_st_reader_t *r, rx_st_tensor_t *tensor) {
    bool has_dtype = false, has_shape = false, has_offsets = false;
    if (!rx_st_take(r, '{')) {
        return RX_ST_ERR_BAD_JSON;
    }
    do {
        rx_st_string_t field, dtype;
        if (!rx_st_take_string(r, &field) || !rx_st_take(r, ':')) {
            return RX_ST_ERR_BAD_JSON;
        }
        if (rx_st_is(field, "dtype") && !has_dtype) {
            has_dtype = true;
            if (!rx_st_take_string(r, &dtype)) {
                return RX_ST_ERR_BAD_JSON;
            }
            tensor->dtype_bytes = rx_st_dtype_bytes(dtype);
            if (tensor->dtype_bytes == 0u) {
                return RX_ST_ERR_BAD_DTYPE;
            }
        } else if (rx_st_is(field, "shape") && !has_shape) {
            has_shape = true;
            rx_st_error_t error = rx_st_take_shape(r, &tensor->elem_count);
            if (error != RX_ST_OK) {
                return error;
            }
        } else if (rx_st_is(field, "data_offsets") && !has_offsets) {
            has_offsets = true;
            if (!rx_st_take(r, '[') || !rx_st_take_number(r, &tensor->rel_start) || !rx_st_take(r, ',') ||
                !rx_st_take_number(r, &tensor->rel_end) || !rx_st_take(r, ']')) {
                return RX_ST_ERR_BAD_JSON;
            }
        } else {
            return RX_ST_ERR_BAD_JSON;
        }
    } while (rx_st_take(r, ','));
    return rx_st_take(r, '}') && has_dtype && has_shape && has_offsets ? RX_ST_OK : RX_ST_ERR_BAD_JSON;
}

static inline rx_st_error_t rx_st_check_tensor(const rx_st_tensor_t *tensor, const rx_st_file_t *file) {
    if (tensor->rel_start > tensor->rel_end) {
        return RX_ST_ERR_INVERTED_OFFSETS;
    }
    if (tensor->rel_end > file->data_size) {
        return RX_ST_ERR_TENSOR_OOB;
    }
    if (tensor->elem_count > UINT64_MAX / tensor->dtype_bytes) {
        return RX_ST_ERR_SHAPE_OVERFLOW;
    }
    if (tensor->rel_end - tensor->rel_start != tensor->elem_count * tensor->dtype_bytes) {
        return RX_ST_ERR_LEN_MISMATCH;
    }
    /* An empty tensor has no elements to read, so it may lie anywhere */
    if (tensor->elem_count != 0u && (file->data_base + tensor->rel_start) % tensor->dtype_bytes != 0u) {
        return RX_ST_ERR_MISALIGNED;
    }
    return RX_ST_OK;
}

/* Takes a map from strings to strings. */
static inline bool rx_st_take_metadata(rx_st_reader_t *r) {
    rx_st_string_t key, value;
    if (!rx_st_take(r, '{')) {
        return false;
    }
    if (rx_st_take(r, '}')) {
        return true;
    }
    do {
        if (!rx_st_take_string(r, &key) || !rx_st_take(r, ':') || !rx_st_take_string(r, &value)) {
            return false;
        }
    } while (rx_st_take(r, ','));
    return rx_st_take(r, '}');
}

/* ---- All tensors ---- */

static inline int rx_st_compare_names(const rx_st_tensor_t *a, const rx_st_tensor_t *b) {
    for (uint64_t i = 0; i < a->name_len && i < b->name_len; i++) {
        if (a->name[i] != b->name[i]) {
            return a->name[i] < b->name[i] ? -1 : 1;
        }
    }
    return a->name_len == b->name_len ? 0 : a->name_len < b->name_len ? -1 : 1;
}

static inline bool rx_st_is_before(const rx_st_tensor_t *a, const rx_st_tensor_t *b, bool by_name) {
    if (!by_name && a->rel_start != b->rel_start) {
        return a->rel_start < b->rel_start;
    }
    if (!by_name && a->rel_end != b->rel_end) {
        return a->rel_end < b->rel_end;
    }
    return rx_st_compare_names(a, b) < 0;
}

/* Heapsort, since a hostile header can have a million tensors in the worst order. */
static inline void rx_st_sort(rx_st_tensor_t *tensors, uint64_t count, bool by_name) {
    uint64_t left = count / 2u, last = count;
    while (last > 1u) {
        rx_st_tensor_t moving;
        if (left > 0u) {
            moving = tensors[--left];
        } else {
            moving = tensors[--last];
            tensors[last] = tensors[0];
        }
        uint64_t hole = left;
        while (hole < last / 2u) {
            uint64_t child = 2u * hole + 1u;
            if (child + 1u < last && rx_st_is_before(&tensors[child], &tensors[child + 1u], by_name)) {
                child++;
            }
            if (!rx_st_is_before(&moving, &tensors[child], by_name)) {
                break;
            }
            tensors[hole] = tensors[child];
            hole = child;
        }
        tensors[hole] = moving;
    }
}

/* Leaves the tensors in the order of their bytes. */
static inline rx_st_error_t rx_st_check_all(rx_st_tensor_t *tensors, const rx_st_file_t *file) {
    rx_st_sort(tensors, file->tensor_count, true);
    for (uint64_t i = 1; i < file->tensor_count; i++) {
        if (rx_st_compare_names(&tensors[i - 1u], &tensors[i]) == 0) {
            return RX_ST_ERR_DUPLICATE_NAME;
        }
    }
    rx_st_sort(tensors, file->tensor_count, false);
    uint64_t covered = 0;
    for (uint64_t i = 0; i < file->tensor_count; i++) {
        if (tensors[i].rel_start != covered) {
            return tensors[i].rel_start < covered ? RX_ST_ERR_OVERLAP : RX_ST_ERR_HOLE;
        }
        covered = tensors[i].rel_end;
    }
    return covered == file->data_size ? RX_ST_OK : RX_ST_ERR_HOLE;
}

/*
 * Reads the header of a file of `size` bytes. `tensors` has room for `capacity` of them.
 *
 * With RX_ST_OK, the first `file->tensor_count` of `tensors` are the file's, in the order of their
 * bytes, and by name where several empty ones lie in one place. With anything else, both outputs may
 * hold parts of what was read, and mean nothing.
 */
static inline rx_st_error_t rx_st_parse(
    const uint8_t *bytes, uint64_t size, rx_st_tensor_t *tensors, uint64_t capacity, rx_st_file_t *file
) {
    *file = (rx_st_file_t){0, 0, 0, 0};
    if (size < 8u) {
        return RX_ST_ERR_TRUNCATED;
    }
    for (int i = 7; i >= 0; i--) {
        file->header_len = file->header_len << 8 | bytes[i];
    }
    if (file->header_len > RX_ST_MAX_HEADER_LEN) {
        return RX_ST_ERR_HEADER_TOO_LARGE;
    }
    if (file->header_len > size - 8u) {
        return RX_ST_ERR_HEADER_OOB;
    }
    file->data_base = 8u + file->header_len;
    file->data_size = size - file->data_base;

    rx_st_reader_t r = {bytes, 8, file->data_base};
    if (file->header_len == 0u || bytes[8] != '{') { /* No space may come first */
        return RX_ST_ERR_BAD_JSON;
    }
    r.at++;
    bool has_metadata = false;
    if (!rx_st_take(&r, '}')) {
        do {
            rx_st_string_t name;
            if (!rx_st_take_string(&r, &name) || !rx_st_take(&r, ':')) {
                return RX_ST_ERR_BAD_JSON;
            }
            if (name.has_escape) {
                return RX_ST_ERR_ESCAPED_NAME;
            }
            if (rx_st_is(name, "__metadata__")) {
                if (has_metadata) {
                    return RX_ST_ERR_DUPLICATE_NAME;
                }
                has_metadata = true;
                if (!rx_st_take_metadata(&r)) {
                    return RX_ST_ERR_BAD_JSON;
                }
                continue;
            }
            if (file->tensor_count == capacity) {
                return RX_ST_ERR_TOO_MANY_TENSORS;
            }
            rx_st_tensor_t *tensor = &tensors[file->tensor_count++];
            *tensor = (rx_st_tensor_t){name.start, name.len, 0, 0, 0, 0};
            rx_st_error_t error = rx_st_take_fields(&r, tensor);
            if (error == RX_ST_OK) {
                error = rx_st_check_tensor(tensor, file);
            }
            if (error != RX_ST_OK) {
                return error;
            }
        } while (rx_st_take(&r, ','));
        if (!rx_st_take(&r, '}')) {
            return RX_ST_ERR_BAD_JSON;
        }
    }
    rx_st_skip_space(&r);
    return r.at == r.end ? rx_st_check_all(tensors, file) : RX_ST_ERR_BAD_JSON;
}

#endif /* RATTLEX_SAFETENSORS_HEADER_H */
