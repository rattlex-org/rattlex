#!/usr/bin/env python3
"""
Runs the C suites of Gate 3 (all of them, or those named):

  python3 -I scripts/run_c_suites.py bitmap64 slice_guard

SPEC_LOCK.sha256 locks each test program, but not the header that some of them test: anyone may
improve that. A header is part of the program that includes it, so it could make the program exit
with 0 before it tests anything, or switch its checks off. So, for such a header, this script:

1. Compiles the test in an empty directory that holds nothing but the test and the header, so that no
   other file of the repository can stand in for a system header.
2. Lets gcc expand the header where the test includes it, and checks what comes out: no attributes,
   assembly or pragmas, and no macros but plain constants.
3. Compiles that text on its own, and checks the names in the object file: the header may define only
   its own static names, and call nothing outside it.

What is left to a header is to compute, return and access memory. `--sanitize` also runs each test
with gcc's address and undefined behavior sanitizers, as Gate 3 does, to catch wrong accesses.
"""

from __future__ import annotations

import argparse
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[1]
GCC = ["gcc", "-O2", "-Wall", "-Wextra", "-Werror"]
SANITIZERS = ["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
TIMEOUT_SECONDS = 900


@dataclass(frozen=True)
class Suite:
    test: str
    header: str | None = None  # The header that it tests, if that is a file of its own
    sanitize: bool = True  # Whether it can run with the sanitizers


SUITES = {
    "bitmap64": Suite("runtime/arena_heap/tests/test_bitmap64.c", "runtime/arena_heap/bitmap64.h"),
    "slice_guard": Suite("runtime/ffi_guard/test_slice_guard.c", "runtime/ffi_guard/slice_guard.h"),
    "numa": Suite("models/diff_fuzz/test_numa_kernel_diff.c"),
    # This one maps more memory than the address sanitizer leaves room for
    "vma_stress": Suite("runtime/arena_heap/bench/vma_128gib_stress.c", sanitize=False),
    "safetensors": Suite(
        "verified_libs/safetensors/test_safetensors_mmap.c", "runtime/safetensors/safetensors_header.h"
    ),
    "quant_vnni": Suite("verified_libs/quant_kernels/test_quant_vnni_diff.c"),
}

# All that a header under test may include. They hold only types and constants.
ALLOWED_HEADERS = ("limits.h", "stdbool.h", "stddef.h", "stdint.h")
SYSTEM_HEADERS = "".join(f"#include <{name}>\n" for name in ALLOWED_HEADERS)
INCLUDE_RE = re.compile(r"""^\s*#\s*include\s*[<"]([^>"]*)""", re.MULTILINE)

# Names that begin with `__`, or `_` and a capital, are gcc's. These only compute.
SAFE_RESERVED_RE = re.compile(
    r"_Bool|_Alignof|_Static_assert|__int128|__extension__"
    r"|__builtin_(popcount|parity|ctz|clz|ffs)(l|ll)?"
    r"|__builtin_(bswap(16|32|64)|expect|(add|sub|mul)_overflow)"
    r"|__metadata__"  # Not gcc's, but a key in `safetensors` files
)
WORD_RE = re.compile(r"[A-Za-z_$][\w$]*")
MACRO_RE = re.compile(r"#define (?P<name>\w+)(?P<parameters>\(.*?\))? ?(?P<body>.*)")
MACRO_PREFIXES = ("RX_", "RATTLEX_")
NAME_PREFIX = "rx_"
# What gcc itself may call for plain arithmetic, copies and position-independent code
COMPILER_CALLS_RE = re.compile(
    r"mem(cpy|move|set|cmp)|_GLOBAL_OFFSET_TABLE_"
    r"|__(popcount|parity|ctz|clz|ffs|bswap|u?div|u?mod|u?divmod|mul)[sdt]i\d"
)


class Refused(Exception):
    pass


def run(command: List[str], failure: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
    if done.returncode != 0:
        raise Refused(f"{failure}:\n{done.stdout}{done.stderr}")
    return done.stdout


def is_one_value(body: str) -> bool:
    """Whether a macro's body is one word, or stands in one pair of parentheses."""
    if re.fullmatch(r"\w+", body):
        return True
    depth = 0
    for i, ch in enumerate(body):
        depth += (ch == "(") - (ch == ")")
        if depth <= 0:
            return i > 0 and i == len(body) - 1
    return False


def check_expanded(text: str) -> List[str]:
    """Check a header's text, as `gcc -E -P -dD` prints it. Return its macros that have a body."""
    constants: List[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            macro = MACRO_RE.fullmatch(line.strip())
            if macro is None:
                raise Refused(f"it may have no `{line.strip()}`")
            if not macro["name"].startswith(MACRO_PREFIXES):
                raise Refused(f"its macro `{macro['name']}` has to begin with {' or '.join(MACRO_PREFIXES)}")
            if macro["parameters"]:
                raise Refused(f"its macro `{macro['name']}` takes parameters: use a `static inline` function")
            if macro["body"]:
                if not is_one_value(macro["body"]):
                    raise Refused(f"the value of its macro `{macro['name']}` needs parentheses around it")
                constants.append(macro["name"])
        for word in WORD_RE.findall(line):
            if word == "asm" or (re.match(r"_[_A-Z]", word) and not SAFE_RESERVED_RE.fullmatch(word)):
                raise Refused(f"it may not use `{word}`")
    return constants


def check_names(symbols: str) -> None:
    """Check the names in an object file, as `nm --format=posix` prints them."""
    for line in symbols.splitlines():
        name, kind = line.split()[:2]
        if kind in "Uvw":
            if not COMPILER_CALLS_RE.fullmatch(name):
                raise Refused(f"it may not use `{name}`, which it doesn't define")
        elif kind.isupper():
            raise Refused(f"its `{name}` has to be `static`")
        elif not name.startswith(NAME_PREFIX) and "." not in name:
            raise Refused(f"the name of its `{name}` has to begin with {NAME_PREFIX}")


def check_header(test: Path, header: Path, content: str, flags: List[str]) -> None:
    """Check `content` as the header of `test`. This writes it to `header`, between two marks."""
    for name in INCLUDE_RE.findall(content):  # The checks below would refuse it too, less clearly
        if name not in ALLOWED_HEADERS:
            raise Refused(f"it may include only {', '.join(ALLOWED_HEADERS)}, and not {name}")

    begin, end = (f"rattlex_{secrets.token_hex(16)}" for _ in range(2))
    header.write_text(f"{SYSTEM_HEADERS}{begin}\n{content}\n{end}\n", encoding="utf-8")
    expanded = run([*GCC, *flags, "-E", "-P", "-dD", str(test)], "gcc can't expand it")
    before, _, rest = expanded.partition(begin)
    text, mark, after = rest.partition(end)
    if not mark or begin in after or end in after or end in before:
        raise Refused("the test has to include it just once, and it has to leave no comment or `#if` open")
    constants = check_expanded(text)

    alone = header.with_name("alone.c")
    alone.write_text(
        f"{SYSTEM_HEADERS}{text}\n"
        + "".join(f'_Static_assert((({name}) != 0) || 1, "a constant");\n' for name in constants),
        encoding="utf-8",
    )
    keep_all = ["-O0", "-fno-stack-protector", "-fkeep-static-functions", "-fkeep-inline-functions"]
    compiled = alone.with_suffix(".o")
    run(
        ["gcc", "-Wall", "-Wextra", "-Werror", "-Wno-unused", *keep_all, "-c", str(alone), "-o", str(compiled)],
        "it doesn't compile without the test, or one of its macros isn't a constant",
    )
    check_names(run(["nm", "--format=posix", str(compiled)], "nm can't read its object file"))


def run_suite(suite: Suite, flags: List[str], root: Path = ROOT) -> None:
    with tempfile.TemporaryDirectory() as directory:
        test = Path(directory) / suite.test
        test.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(root / suite.test, test)
        if suite.header is not None:
            header = Path(directory) / suite.header
            header.parent.mkdir(parents=True, exist_ok=True)
            content = (root / suite.header).read_text(encoding="utf-8")
            try:
                check_header(test, header, content, flags)
            except Refused as refusal:
                raise Refused(f"{suite.header}: {refusal}") from None
            header.write_text(f"{SYSTEM_HEADERS}{content}", encoding="utf-8")
        program = Path(directory) / "program"
        run([*GCC, *flags, str(test), "-o", str(program)], f"{suite.test} doesn't compile")
        output = run([str(program)], f"{suite.test} failed")
        print(output, end="")
        if not re.search(r"^\[PASS\]", output, re.MULTILINE):
            raise Refused(f"{suite.test} ended without a [PASS] line")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the C suites of Gate 3.")
    parser.add_argument("suites", nargs="*", metavar="SUITE", help=f"any of: {', '.join(SUITES)}")
    parser.add_argument(
        "--sanitize",
        action="store_true",
        help="also run the suites with gcc's sanitizers, where they can (needs libasan and libubsan)",
    )
    args = parser.parse_args(argv)
    unknown = sorted(set(args.suites) - set(SUITES))
    if unknown:
        parser.error(f"no such suite: {', '.join(unknown)}")

    runs: List[Tuple[str, List[str]]] = []
    for name in args.suites or SUITES:
        runs.append((name, []))
        if args.sanitize and SUITES[name].sanitize:
            runs.append((name, SANITIZERS))
    for name, flags in runs:
        print(f"=== {name}{' with sanitizers' if flags else ''} ===", flush=True)
        try:
            run_suite(SUITES[name], flags)
        except (Refused, subprocess.TimeoutExpired) as problem:
            print(f"[FAIL] {problem}", file=sys.stderr)
            return 1
    print(f"[PASS] {len(runs)} C suite run(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
