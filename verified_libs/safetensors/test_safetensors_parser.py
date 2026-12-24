# Copyright 2026 The RattleX Contributors
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""
P2-01 + P2-03: compares `runtime/safetensors/safetensors_header.h` with a second reader of the same
format, on many random files and on files that have been damaged.

The second reader is `read_plainly`. It leaves JSON to Python, whose numbers have no limit, so it is
unlikely to share a mistake with the C one. That runs with gcc's address and undefined behavior
sanitizers, and with no byte to spare around its file, so that it can't read past an end unnoticed.
"""

from __future__ import annotations

import itertools
import json
import math
import random
import re
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
FILES = 60000
CAPACITY = 32

# Reads files, each after its size, and prints what the parser makes of them.
DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include "runtime/safetensors/safetensors_header.h"

static void put(uint64_t value) {
    if (fwrite(&value, 8, 1, stdout) != 1) exit(3);
}

int main(void) {
    uint64_t size;
    while (fread(&size, 8, 1, stdin) == 1) {
        uint8_t *bytes = malloc(size);
        rx_st_tensor_t *tensors = malloc(CAPACITY * sizeof(*tensors));
        if ((bytes == NULL && size != 0) || tensors == NULL || fread(bytes, 1, size, stdin) != size) return 3;
        rx_st_file_t file;
        rx_st_error_t error = rx_st_parse(bytes, size, tensors, CAPACITY, &file);
        put(error);
        put(error == RX_ST_OK ? file.tensor_count : 0);
        put(file.data_base);
        for (uint64_t i = 0; error == RX_ST_OK && i < file.tensor_count; i++) {
            put((uint64_t)(tensors[i].name - bytes));
            put(tensors[i].name_len);
            put(tensors[i].dtype_bytes);
            put(tensors[i].elem_count);
            put(tensors[i].rel_start);
            put(tensors[i].rel_end);
        }
        free(tensors);
        free(bytes);
    }
    return 0;
}
"""

DTYPE_BYTES = {
    "F64": 8, "I64": 8, "U64": 8, "F32": 4, "I32": 4, "U32": 4, "F16": 2, "BF16": 2, "I16": 2, "U16": 2,
    "F8_E4M3": 1, "F8_E5M2": 1, "I8": 1, "U8": 1, "BOOL": 1,
}  # fmt: skip

# What `safetensors` 0.8.0 for Python wrote, with a header of 0x130 bytes
OFFICIAL = (
    rb"0" + b"\x01" + bytes(6) +
    rb'{"__metadata__":{"quote":"a \"b\" \\ ' + "é".encode() + rb'\n","format":"np"},'
    rb'"step":{"dtype":"I64","shape":[],"data_offsets":[0,8]},'
    rb'"empty":{"dtype":"F32","shape":[0,4],"data_offsets":[8,8]},'
    rb'"layer.weight":{"dtype":"F32","shape":[2,3],"data_offsets":[8,32]},'
    rb'"layer.bias":{"dtype":"I16","shape":[2],"data_offsets":[32,36]}} '
    + struct.pack("<q6f2h", 7, 0, 1, 2, 3, 4, 5, 1, -1)
)  # fmt: skip

# A header whose tensors are empty, so that a mistake in it is the only thing that can be wrong
NO_DATA = (
    rb'{"__metadata__":{"a":"\u00e9\\"},"b":{"dtype":"F32","shape":[10,0],"data_offsets":[0,0]},'
    rb'"c":{"data_offsets":[0,0],"dtype":"BF16","shape":[0]}}'
)


class Tensor(NamedTuple):
    name: bytes
    dtype_bytes: int
    elem_count: int
    start: int
    end: int


class Unfit(Exception):
    pass


def need(holds: bool) -> None:
    if not holds:
        raise Unfit


def whole_number(digits: str) -> int:
    need(not digits.startswith("-") and int(digits) < 2**64)
    return int(digits)


def not_a_number(_text: str) -> None:
    raise Unfit


def read_plainly(data: bytes) -> Optional[List[Tensor]]:
    """The tensors of a file in the order of their bytes, or None if the file breaks a rule."""
    try:
        need(len(data) >= 8)
        header_len = int.from_bytes(data[:8], "little")
        need(header_len <= 100_000_000 and 8 + header_len <= len(data))
        data_base, data_size = 8 + header_len, len(data) - 8 - header_len
        # One character for each byte, and one that no byte gives for each escape
        text = data[8:data_base].decode("latin-1")
        need(text.startswith("{"))
        text = re.sub(r'\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4})', "\ue000", text)
        entries = json.loads(
            text,
            object_pairs_hook=tuple,
            parse_int=whole_number,
            parse_float=not_a_number,
            parse_constant=not_a_number,
        )
        tensors: Dict[str, Tensor] = {}
        metadata = [value for name, value in entries if name == "__metadata__"]
        need(len(metadata) <= 1)
        for value in metadata:
            need(isinstance(value, tuple) and all(isinstance(note, str) for _, note in value))
        for name, value in entries:
            if name == "__metadata__":
                continue
            need("\ue000" not in name and name not in tensors and isinstance(value, tuple))
            fields = dict(value)
            need(len(value) == 3 and fields.keys() == {"dtype", "shape", "data_offsets"})
            dtype, shape, offsets = fields["dtype"], fields["shape"], fields["data_offsets"]
            need(isinstance(dtype, str) and dtype in DTYPE_BYTES)
            need(isinstance(shape, list) and all(type(size) is int for size in shape))
            need(isinstance(offsets, list) and [type(offset) for offset in offsets] == [int, int])
            elem_count, (start, end) = 1, offsets
            for size in shape:
                elem_count *= size
                need(elem_count < 2**64)
            need(start <= end <= data_size and end - start == elem_count * DTYPE_BYTES[dtype])
            need(elem_count == 0 or (data_base + start) % DTYPE_BYTES[dtype] == 0)
            tensors[name] = Tensor(name.encode("latin-1"), DTYPE_BYTES[dtype], elem_count, start, end)
        ordered = sorted(tensors.values(), key=lambda tensor: (tensor.start, tensor.end, tensor.name))
        need([0] + [tensor.end for tensor in ordered] == [tensor.start for tensor in ordered] + [data_size])
        return ordered
    except (Unfit, ValueError, RecursionError):
        return None


HEX = "0123456789abcdefABCDEF"


def random_text(rng: random.Random, escapes: bool) -> str:
    pieces = ["a", "b", "w.", "0", "_", "/", "é", "权", "{", "}", ",", ":", "]", " "]
    if escapes:
        pieces += [r"\"", r"\\", r"\n", r"\/", *("\\u" + "".join(rng.choices(HEX, k=4)) for _ in range(5))]
    return "".join(rng.choice(pieces) for _ in range(rng.randrange(6)))


def json_list(numbers: List[int]) -> List[str]:
    pieces = [piece for number in numbers for piece in (",", str(number))]
    return ["[", *pieces[1:], "]"]


def random_file(rng: random.Random) -> Tuple[List[str], int]:
    """The pieces of a header that is almost always valid, and how many bytes of data belong to it."""
    space = (lambda: "") if rng.random() < 0.5 else lambda: rng.choice(["", "", " ", "\n", "\t ", "\r"])
    names = list(dict.fromkeys(random_text(rng, escapes=False) for _ in range(rng.randrange(8))))
    # The widest types first, which keeps all of them aligned
    dtypes = sorted(rng.choices(list(DTYPE_BYTES), k=len(names)), key=lambda dtype: -DTYPE_BYTES[dtype])
    entries, end = [], 0
    for name, dtype in zip(names, dtypes):
        shape = [rng.choice([0, 1, 1, 2, 3, 5]) for _ in range(rng.randrange(4))]
        start = max(0, end - 8) if rng.random() < 0.01 else end  # Now and then, two tensors overlap
        end = start + math.prod(shape) * DTYPE_BYTES[dtype]
        fields = [
            ["dtype", '"', dtype, '"'],
            ["shape", *json_list(shape)],
            ["data_offsets", *json_list([start, end])],
        ]
        rng.shuffle(fields)
        entry = ['"', name, '"', ":", "{"]
        for i, (field, *value) in enumerate(fields):
            entry += [","] * (i > 0) + ['"', field, '"', ":", space(), *value, space()]
        entries.append(entry + ["}"])
    if rng.random() < 0.3:
        entry = ['"', "__metadata__", '"', ":", "{"]
        for i in range(rng.randrange(3)):
            key, value = random_text(rng, escapes=True), random_text(rng, escapes=True)
            entry += [","] * (i > 0) + ['"', key, '"', space(), ":", '"', value, '"']
        entries.append(entry + ["}"])
    rng.shuffle(entries)
    pieces = ["{"]
    for i, entry in enumerate(entries):
        pieces += [space()] + [","] * (i > 0) + [space()] + entry
    return pieces + [space(), "}"], end


NUMBERS = [0, 1, 2, 3, 4, 7, 8, 9, 16, 2**32, 2**61, 2**62, 2**63, 2**64 - 1, 2**64, 2**64 + 8, 2**65]
SPARE = ['"', "{", "}", "[", "]", ",", ":", "\\", "0", "-", ".", "e", "true", "null", "x", "\x00", "\x1f",
         '"__metadata__":{},', '"dtype":"U8",', '"shape":[],', '"data_offsets":[0,0],', '"other":0,',
         "__metadata__", "dtype", "U8", "F64", r"\u0", r"\x", r"\n"]  # fmt: skip


def damage(rng: random.Random, pieces: List[str]) -> List[str]:
    """Change one piece, or a number, or the order, or leave out a part."""
    pieces = [*pieces, ""]
    i, j = rng.randrange(len(pieces)), rng.randrange(len(pieces))
    numbers = [k for k, piece in enumerate(pieces) if piece.isdigit()]
    kind = rng.randrange(6)
    if kind == 0:
        del pieces[i]
    elif kind == 1:
        pieces.insert(i, rng.choice(SPARE))
    elif kind == 2:
        pieces[i] = rng.choice(SPARE)
    elif kind == 3:
        pieces[i], pieces[j] = pieces[j], pieces[i]
    elif kind == 4 and rng.random() < 0.5:
        del pieces[i : i + rng.randrange(2, 8)]
    elif numbers:
        k = rng.choice(numbers)
        old = int(pieces[k])
        new = rng.choice([old + 1, old - 1, 2 * old, *NUMBERS, *(int(pieces[n]) for n in numbers)])
        pieces[k] = rng.choice(["", "", "", "0"]) + str(new)
    return pieces


def make_file(rng: random.Random) -> bytes:
    pieces, data_size = random_file(rng)
    for _ in range(rng.choice([0, 0, 0, 1, 1, 1, 1, 2, 5])):
        pieces = damage(rng, pieces)
    header = "".join(pieces).encode()
    if rng.random() < 0.9:  # Or most files would be misaligned
        header += b" " * (-len(header) % 8)
    header_len = len(header)
    if rng.random() < 0.1:
        header_len = max(0, header_len + rng.choice([-9, -8, -1, 1, 8, 2**56, 100_000_000]))
    if rng.random() < 0.05:
        data_size += rng.choice([-1, 1, 8])
    file = header_len.to_bytes(8, "little") + header + rng.randbytes(max(0, data_size))
    return file[: rng.randrange(len(file) + 1)] if rng.random() < 0.02 else file


class TestSafetensorsParser(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        source, cls.program = Path(directory.name) / "driver.c", Path(directory.name) / "driver"
        source.write_text(DRIVER, encoding="utf-8")
        flags = ["-O1", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined"]
        flags += ["-fno-sanitize-recover=all", f"-DCAPACITY={CAPACITY}", f"-I{ROOT}"]
        subprocess.run(["gcc", *flags, str(source), "-o", str(cls.program)], check=True)

    def read_with_c(self, files: List[bytes]) -> List[Tuple[int, List[Tensor]]]:
        given = b"".join(len(file).to_bytes(8, "little") + file for file in files)
        done = subprocess.run([str(self.program)], input=given, capture_output=True, check=False)
        self.assertEqual((done.returncode, done.stderr.decode()[:3000]), (0, ""))
        numbers = iter(struct.unpack(f"<{len(done.stdout) // 8}Q", done.stdout))
        results = []
        for file in files:
            error, count, data_base = next(numbers), next(numbers), next(numbers)
            tensors = []
            for _ in range(count):
                name_at, name_len, dtype_bytes, elem_count, start, end = (next(numbers) for _ in range(6))
                self.assertLess(name_at + name_len, data_base)
                tensors.append(Tensor(file[name_at : name_at + name_len], dtype_bytes, elem_count, start, end))
            results.append((error, tensors))
        self.assertIsNone(next(numbers, None))
        return results

    def test_reads_what_the_official_library_writes(self) -> None:
        [(error, tensors)] = self.read_with_c([OFFICIAL])
        self.assertEqual(error, 0)
        expected = [
            Tensor(b"step", 8, 1, 0, 8),
            Tensor(b"empty", 4, 0, 8, 8),
            Tensor(b"layer.weight", 4, 6, 8, 32),
            Tensor(b"layer.bias", 2, 2, 32, 36),
        ]
        self.assertEqual(tensors, expected)
        self.assertEqual(read_plainly(OFFICIAL), expected)

    def test_agrees_with_a_second_reader(self) -> None:
        rng = random.Random(0x5AFE7E4504)
        files = [make_file(rng) for _ in range(FILES)]
        accepted, errors = 0, set()
        for file, (error, tensors) in zip(files, self.read_with_c(files)):
            expected = read_plainly(file)
            if expected is None:
                self.assertNotEqual(error, 0, f"accepted {file!r}")
            else:
                self.assertEqual((error, tensors), (0, expected), f"for {file!r}")
                accepted += 1
            errors.add(error)
        self.assertGreater(accepted, FILES // 5)
        self.assertGreater(FILES - accepted, FILES // 5)
        # Every error but the one for more tensors than there is room for
        self.assertEqual(errors, set(range(15)))
        print(f"{FILES} files, of which {accepted} are valid: both readers agree")

    def test_a_header_that_stops_short(self) -> None:
        files = [size.to_bytes(8, "little") + NO_DATA[:size] for size in range(len(NO_DATA) + 1)]
        errors = [error for error, _ in self.read_with_c(files)]
        self.assertEqual(errors, [4] * len(NO_DATA) + [0])

    def test_alignment_counts_from_the_start_of_the_file(self) -> None:
        files, aligned = [], []
        for padding, bytes_before in itertools.product(range(8), range(9)):
            for dtype, size in DTYPE_BYTES.items():
                header = (
                    f'{{"a":{{"dtype":"U8","shape":[{bytes_before}],"data_offsets":[0,{bytes_before}]}},'
                    f'"b":{{"dtype":"{dtype}","shape":[1],"data_offsets":[{bytes_before},{bytes_before + size}]}}}}'
                )
                header += " " * (padding - len(header) % 8 + 8)
                files.append(len(header).to_bytes(8, "little") + header.encode() + bytes(bytes_before + size))
                aligned.append((padding + bytes_before) % size == 0)
        errors = [error for error, _ in self.read_with_c(files)]
        self.assertEqual(errors, [0 if fits else 12 for fits in aligned])

    def test_agrees_wherever_a_file_ends_or_changes(self) -> None:
        files = [OFFICIAL[:size] for size in range(len(OFFICIAL))]
        no_data = len(NO_DATA).to_bytes(8, "little") + NO_DATA
        for start, data in ((OFFICIAL[:0x138], OFFICIAL[0x138:]), (no_data, b"")):
            files += [start[:i] + bytes([b]) + start[i + 1 :] + data for i in range(len(start)) for b in range(256)]
        for file, (error, tensors) in zip(files, self.read_with_c(files)):
            expected = read_plainly(file)
            self.assertEqual((error == 0, tensors), (expected is not None, expected or []), f"for {file!r}")


if __name__ == "__main__":
    unittest.main()
