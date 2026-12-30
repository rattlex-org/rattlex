#!/usr/bin/env python3
"""
Runs the proved `safetensors_check`. Gate 4 starts it:

  python3 -I verified_libs/safetensors_check/test_program.py EXECUTABLE

The proof covers every file, so this only shows that the executable starts, and that its statuses and its idea of a
good file mean what people think. The examples are those of RFC-0007. The random files, most of them damaged, go to
the grammar of `tasks/P2-03-safetensors/P2-03a-header-check/SPEC.spec` too, which stands here rule by rule as
regular expressions, and both have to say the same.
"""

from __future__ import annotations

import os
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import List, Tuple

CASES = 6000
FEWEST_OF_EACH = 1000  # Cases with each of the statuses 0 and 1
LIMIT = 1 << 64
BUFFER = 65536  # How much the program asks for at once

# ---- The specification, in Python ----

BITS = {
    **dict.fromkeys("BOOL U8 I8 F8_E5M2 F8_E4M3 F8_E5M2FNUZ F8_E4M3FNUZ".split(), 8),
    "F4": 4, "F6_E2M3": 6, "F6_E3M2": 6,
    **dict.fromkeys("I16 U16 F16 BF16".split(), 16),
    **dict.fromkeys("I32 U32 F32".split(), 32),
    **dict.fromkeys("C64 F64 I64 U64".split(), 64),
}  # fmt: skip

WS = rb"[ \t\n\r]*"
COMMA, COLON = WS + b"," + WS, WS + b":" + WS
CHAR = (
    rb"(?:[\x20\x21\x23-\x5b\x5d-\x7f]|[\xc2-\xdf][\x80-\xbf]|\xe0[\xa0-\xbf][\x80-\xbf]|[\xe1-\xec\xee\xef][\x80-\xbf]{2}"
    rb"|\xed[\x80-\x9f][\x80-\xbf]|\xf0[\x90-\xbf][\x80-\xbf]{2}|[\xf1-\xf3][\x80-\xbf]{3}|\xf4[\x80-\x8f][\x80-\xbf]{2})"
)
HEX = rb"[0-9a-fA-F]"
PLAIN = rb"(?:[0-9a-cA-CefEF]" + HEX + rb"{3}|[dD][0-7]" + HEX + rb"{2})"
PAIR_OF_HALVES = rb"[dD][89abAB]" + HEX + rb"{2}\\u[dD][c-fC-F]" + HEX + rb"{2}"
STRING = rb'"(?:' + CHAR + rb'|\\["\\/bfnrt]|\\u(?:' + PLAIN + b"|" + PAIR_OF_HALVES + rb'))*"'
NUMBER = rb"(?:0|[1-9][0-9]*)"
DTYPE = b"(?:" + b"|".join(name.encode() for name in BITS) + b")"


def listed(rule: bytes) -> bytes:
    return b"(?:" + rule + b"(?:" + COMMA + rule + b")*" + WS + b")?"


TENSOR = re.compile(
    b'"(?P<name>' + CHAR + b'*)"' + COLON + rb"\{" + WS
    + b'"dtype"' + COLON + b'"(?P<dtype>' + DTYPE + b')"' + COMMA
    + b'"shape"' + COLON + rb"\[" + WS + b"(?P<shape>" + listed(NUMBER) + rb")\]" + COMMA
    + b'"data_offsets"' + COLON + rb"\[" + WS + b"(?P<begin>" + NUMBER + b")" + COMMA + b"(?P<end>" + NUMBER + b")" + WS + rb"\]"
    + WS + rb"\}"
)  # fmt: skip
METADATA = re.compile(b'"__metadata__"' + COLON + rb"\{" + WS + listed(STRING + COLON + STRING) + rb"\}")
OPEN, NEXT, CLOSE = re.compile(rb"\{" + WS), re.compile(COMMA), re.compile(WS + rb"\} *")


def tensors_of(header: bytes) -> List[re.Match[bytes]] | None:
    """The tensors that a header lists, or None if the grammar doesn't allow it."""
    tensors, metadata = [], 0
    at = OPEN.match(header)
    if at is None:
        return None
    if header[at.end() : at.end() + 1] == b"}":
        return [] if CLOSE.fullmatch(header, at.end()) else None
    while at is not None:
        entry = METADATA.match(header, at.end())
        if entry is not None:
            metadata += 1
        else:
            entry = TENSOR.match(header, at.end())
            if entry is None or entry["name"] == b"__metadata__":
                return None
            tensors.append(entry)
        if CLOSE.fullmatch(header, entry.end()):
            return tensors if metadata <= 1 else None
        at = NEXT.match(header, entry.end())
    return None


def accepted(file: bytes) -> bool:
    length = int.from_bytes(file[:8], "little")
    if len(file) < 8 or not 1 <= length <= 100_000_000 or 8 + length > len(file):
        return False
    tensors = tensors_of(file[8 : 8 + length])
    if tensors is None or len({it["name"] for it in tensors}) != len(tensors):
        return False
    after = 0
    for it in sorted(tensors, key=lambda it: (int(it["begin"]), int(it["end"]))):
        begin, end, bits = int(it["begin"]), int(it["end"]), BITS[it["dtype"].decode()]
        shape = [int(count) for count in re.findall(rb"[0-9]+", it["shape"])]
        if max(begin, end, *shape) >= LIMIT:
            return False
        for count in shape:
            bits *= count
            if bits >= LIMIT:
                return False
        if begin != after or begin > end or bits != 8 * (end - begin):
            return False
        after = end
    return after == len(file) - 8 - length


# ---- Examples ----


def file(header: str | bytes, data: bytes = b"", length: int | None = None) -> bytes:
    raw = header if isinstance(header, bytes) else header.encode()
    return (len(raw) if length is None else length).to_bytes(8, "little") + raw + data


def tensor(name: str = "a", dtype: str = "U8", shape: str = "[1]", at: str = "[0,1]") -> str:
    return f'"{name}":{{"dtype":"{dtype}","shape":{shape},"data_offsets":{at}}}'


def spread(text: str, white: str) -> str:
    """The same tokens, with white space around each."""
    return re.sub(r'("[^"]*"|[0-9]+|[{}:,\[\]])', white + r"\1" + white, text)


A, META = tensor(), '"__metadata__":'
B = tensor("b", at="[1,2]")

# RFC-0007, section 5: the status, what it is, and the file
EXAMPLES: List[Tuple[int, str, bytes]] = [
    (0, "no tensors", file("{}")),
    (0, "spaces after the table", file("{}   ")),
    (0, "one tensor", file(f"{{{A}}}", b"x")),
    (0, "tensors in another order than their data", file(f"{{{B},{A}}}", b"xy")),
    (0, "metadata at the end", file(f'{{{A},{META}{{"format":"pt"}}}}', b"x")),
    (0, "metadata with escapes and a repeated key", file(f'{{{META}{{"k":"\\n\\u00e9\\ud83d\\ude00","k":""}}}}')),
    (0, "a scalar", file(f'{{{tensor(dtype="F32", shape="[]", at="[0,4]")}}}', b"four")),
    (0, "an empty tensor between two others", file(f'{{{A},{tensor("e", shape="[0,7]", at="[1,1]")},{B}}}', b"xy")),
    (0, "two elements of four bits", file(f'{{{tensor(dtype="F4", shape="[2]")}}}', b"x")),
    (0, "a dimension of 0 before a large one", file(f'{{{tensor(shape="[0,9223372036854775808,2]", at="[0,0]")}}}')),
    (0, "an empty name, and one that isn't ASCII", file(f'{{{tensor("")},{tensor("名", at="[1,2]")}}}', b"xy")),
    (0, "characters of four bytes", file(f'{{{META}{{"k":"\U00040000\U0010ffff"}},{tensor("😀")}}}', b"x")),
    (0, "each short escape", file(f'{{{META}{{"k":"\\"\\\\\\/\\b\\f\\n\\r\\t"}}}}')),
    (0, "escapes right after the surrogates", file(f'{{{META}{{"k":"\\ue000\\uffff"}}}}')),
    (0, "a space after each colon and comma", file(f"{{{A},{B}}}".replace(":", ": ").replace(",", ", "), b"xy")),
    (0, "white space wherever it may stand", file("{" + spread(f'{A},{META}{{"k":"v"}}', " \t\n\r") + "}", b"x")),
    (0, "white space in an empty table, shape and metadata",
     file(f'{{{tensor(shape="[ ]")},{META}{{\n}}\t}}', b"x")),
    (0, "a header that takes several reads", file(f'{{{META}{{"k":"{"é" * 3 * BUFFER}"}},{A}}}', b"x")),
    (1, "nothing", b""),
    (1, "seven bytes", b"\2\0\0\0\0\0\0"),
    (1, "a header of no bytes", file("")),
    (1, "a header that is longer than the file", file("{}", length=3)),
    (1, "a header of 100,000,001 bytes", file("{}", length=100_000_001)),
    (1, "a length of 2^32 + 2", file("{}", length=(1 << 32) + 2)),
    (1, "a byte too many at the end", file(f"{{{A}}}", b"xy")),
    (1, "a byte too few", file(f'{{{tensor(shape="[2]", at="[0,2]")}}}', b"x")),
    (1, "a gap", file(f'{{{A},{tensor("b", at="[2,3]")}}}', b"xyz")),
    (1, "an overlap",
     file(f'{{{tensor(shape="[2]", at="[0,2]")},{tensor("b", shape="[2]", at="[1,3]")}}}', b"xyz")),
    (1, "an empty tensor inside another",
     file(f'{{{tensor(shape="[2]", at="[0,2]")},{tensor("e", shape="[0]", at="[1,1]")}}}', b"xy")),
    (1, "a size that the shape doesn't give", file(f'{{{tensor(shape="[2]")}}}', b"x")),
    (1, "one element of four bits", file(f'{{{tensor(dtype="F4")}}}', b"x")),
    (1, "a large dimension before a 0", file(f'{{{tensor(shape="[1152921504606846976,2,0]", at="[0,0]")}}}')),
    (1, "a number with a leading zero", file(f'{{{tensor(shape="[01]")}}}', b"x")),
    (1, "a tensor whose end is missing", file(f'{{{tensor(at="[0,]")}}}', b"x")),
    (1, "2^64", file(f'{{{tensor(shape="[0,18446744073709551616]", at="[0,0]")}}}')),
    (1, "a type that isn't in the table", file(f'{{{tensor(dtype="U4", shape="[2]")}}}', b"x")),
    (1, "a type in small letters", file(f'{{{tensor(dtype="u8")}}}', b"x")),
    (1, "a comma at the end", file(f"{{{A},}}", b"x")),
    (1, "a name that isn't UTF-8", file(f"{{{A}}}".encode().replace(b'"a"', b'"\xff"'), b"x")),
    (1, "a surrogate in UTF-8", file(f"{{{A}}}".encode().replace(b'"a"', b'"\xed\xa0\x80"'), b"x")),
    (1, "half of a surrogate pair in metadata", file(f'{{{META}{{"k":"\\ud83d"}}}}')),
    (1, "half of a surrogate pair, and then another character", file(f'{{{META}{{"k":"\\ud83d\\ue000"}}}}')),
    (1, "a space inside a surrogate pair", file(f'{{{META}{{"k":"\\ud83d\\ ude00"}}}}')),
    (1, "metadata twice", file(f"{{{META}{{}},{META}{{}}}}")),
    (1, "metadata that isn't a string", file(f'{{{META}{{"k":1}}}}')),
    (1, "metadata that is null", file(f"{{{META}null}}")),
    (1, "a name twice, one after the other", file(f'{{{A},{tensor(at="[1,2]")}}}', b"xy")),
    (1, "a name twice, for the same bytes",
     file(f'{{{tensor(shape="[2]", at="[0,2]")},{tensor(dtype="U16", at="[0,2]")}}}', b"xy")),
    (1, "an escape in a name", file(f'{{{tensor(chr(92) + "u0061")}}}', b"x")),
    (1, "a space before the table", file(f" {{{A}}}", b"x")),
    (1, "a space inside a number", file(f'{{{tensor(shape="[1 0]", at="[0,10]")}}}', b"0123456789")),
    (1, "a space inside a type", file(f'{{{tensor(dtype="U8 ")}}}', b"x")),
    (1, "a space inside a field's name", file(f"{{{A}}}".replace("dtype", "dtype "), b"x")),
    (1, "a form feed between two tokens", file(f"{{\f{A}}}", b"x")),
    (1, "a line break after the table", file(f"{{{A}}}\n", b"x")),
    (1, "`shape` before `dtype`", file('{"a":{"shape":[1],"dtype":"U8","data_offsets":[0,1]}}', b"x")),
    (1, "a field more", file('{"a":{"dtype":"U8","shape":[1],"data_offsets":[0,1],"x":1}}', b"x")),
]  # fmt: skip

# ---- Random files ----

TOKEN = re.compile(rb'"(?:[^"\\]|\\.)*"|[0-9]+|[{}:,\[\]]', re.DOTALL)
WHITE = [b" ", b"\t", b"\n", b"\r", b"  ", b"\r\n\t"]
PIECES = [
    *b'"\\,:{}[] \t\n\r\x0b\x0c\x00\x1f\x7f0159aAdDeEfF_', b"\\u0061", b"\\ud800", b"\\udc00", b"\\ud83d\\ude00", b"\xff",
    b"\xc3\xa9", b"\xc1\x81", b"\xe0\x80\x80", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xc2\xa0", b"\xef\xbb\xbf", b"00",
    b"99999999999999999999", b"18446744073709551615", b'"__metadata__":{},', b"F6_E2M3", b"BF16", b"C64",
]  # fmt: skip


def random_file(rng: random.Random) -> bytes:
    """A good file, or one with a mistake or two."""
    end, entries = 0, []
    for number in range(rng.randint(0, 5)):
        dtype, bits = rng.choice(list(BITS.items()))
        shape = [rng.randint(0, 4) for _ in range(rng.randint(0, 3))]
        for count in shape:
            bits *= count
        if bits % 8:
            shape.append(8)
            bits *= 8
        name = rng.choice(["a", "b c", "", "名", " x ", "__metadata", "__metadata___", f"t{number}", f"t{number}"])
        size = bits // 8 + rng.choice([0] * 40 + [1, -1])
        begin = max(end + rng.choice([0] * 40 + [1, -1]), 0)
        entries.append(tensor(name, dtype, str(shape).replace(" ", ""), f"[{begin},{max(begin + size, 0)}]").encode())
        end = max(begin + size, end)
    if rng.random() < 0.5:
        entries.append(META.encode() + rng.choice([b"{}", b'{" k ":" \\n\\ud83d\\ude00 ","":""}', b'{"k":"\\\\\\"\\/"}']))
    rng.shuffle(entries)
    tokens, share = TOKEN.findall(b"{" + b",".join(entries) + b"}"), rng.choice([0, 0.1, 0.5, 1])
    header = bytearray(b"".join(it + (rng.choice(WHITE) if rng.random() < share else b"") for it in tokens[:-1]))
    header += tokens[-1] + b" " * rng.choice([0, 0, 3])
    for _ in range(rng.choice([0, 0, 1, 1, 2])):
        at, piece = rng.randrange(len(header) + 1), rng.choice(PIECES)
        header[at : at + rng.randint(0, 2)] = bytes([piece]) if isinstance(piece, int) else piece
    return file(bytes(header), bytes(end + rng.choice([0] * 30 + [1])), len(header) + rng.choice([0] * 60 + [1, -1]))


def main(executable: Path) -> int:
    def status_of(content: bytes, start: int = 0) -> int:
        with tempfile.TemporaryFile() as handle:
            handle.write(content)
            handle.seek(start)
            return subprocess.run([str(executable)], stdin=handle, timeout=30).returncode

    good = file(f"{{{A}}}", b"x")
    folder = os.open("/", os.O_RDONLY)
    others = [
        (0, "a file that was read halfway before", status_of(good, 9)),
        (2, "a pipe", subprocess.run([str(executable)], input=good, timeout=30).returncode),
        (2, "a folder", subprocess.run([str(executable)], stdin=folder, timeout=30).returncode),
    ]
    os.close(folder)
    for expected, what, found in [*((status, what, status_of(it)) for status, what, it in EXAMPLES), *others]:
        if found != expected:
            print(f"[FAIL] {what} gives {found}, and should give {expected}", file=sys.stderr)
            return 1
    for status, what, content in EXAMPLES:
        if accepted(content) != (status == 0):
            print(f"[FAIL] the grammar in this test is wrong: {what}", file=sys.stderr)
            return 1

    rng, seen = random.Random(20261230), Counter()
    for _ in range(CASES):
        content = random_file(rng)
        found, expected = status_of(content), 0 if accepted(content) else 1
        if found != expected:
            print(f"[FAIL] {content!r} gives {found}, and the specification says {expected}", file=sys.stderr)
            return 1
        seen[found] += 1
    if min(seen[0], seen[1]) < FEWEST_OF_EACH:
        print(f"[FAIL] the files are no longer varied enough: {sorted(seen.items())}", file=sys.stderr)
        return 1
    print(f"[PASS] {len(EXAMPLES) + len(others)} examples, and the specification agrees on {CASES} files: {sorted(seen.items())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]).resolve()))
