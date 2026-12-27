#!/usr/bin/env python3
"""
Runs the C suites of Gate 3 (all of them, or those named):

  python3 -I scripts/run_c_suites.py bitmap64 slice_guard

SPEC_LOCK.sha256 locks each test program, but not the header that some of them test: anyone may
improve that. A header is part of the program that includes it, so it could make the program exit
with 0 before it tests anything, or switch its checks off. So, for such a header, this script:

1. Compiles the test in an empty directory that holds nothing but the test and the header, so that no
   other file of the repository can stand in for a system header.
2. Lets gcc expand the header where the test includes it (requiring identical expansion with and
   without sanitizers), checks what comes out (no attributes, assembly, pragmas or non-constant
   macros), and compiles that exact checked text both on its own and inside the test binary. Gcc
   reads that text a second time then, so it has to be one in which gcc finds nothing more to expand.
   It also has to be the same text without the test, so that the header can't tell that it is tested.
3. Compiles the checked text on its own under strict `-std=c17 -pedantic-errors -Wtrampolines`
   (refusing C23 `[[...]]` attributes in every spelling, nested functions and GNU extensions), and
   verifies the resulting ELF object file against a section and symbol-type allowlist (no init/ctor
   or custom sections, no data in `.text`, no `IFUNC`, no executable stack, only `static` `rx_*`
   definitions and allowed compiler arithmetic helpers).

What is left to a header is to compute, return and access memory. Because a header still runs in the
same process as its test, static checks raise the bar against shortcuts and accidental or blatant
bypasses, while header changes remain subject to human code review (`CODEOWNERS`). `--sanitize` also
runs each test with gcc's address and undefined behavior sanitizers, as Gate 3 does.
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
GCC = ["gcc", "-std=gnu17", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-implicit-fallthrough"]
HEADER_GCC = [
    "gcc",
    "-std=c17",
    "-pedantic-errors",
    "-Wall",
    "-Wextra",
    "-Werror",
    "-Wno-unused",
    "-Wtrampolines",
    "-Wno-implicit-fallthrough",
    "-O0",
    "-fno-stack-protector",
    "-fkeep-static-functions",
    "-fkeep-inline-functions",
]
SANITIZERS = ["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
TIMEOUT_SECONDS = 900
C_LOCALE_ENV = {**os.environ, "LC_ALL": "C"}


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
# `__extension__` is deliberately excluded because it silences `-pedantic-errors`.
SAFE_RESERVED_RE = re.compile(
    r"_Bool|_Alignof|_Static_assert"
    r"|__builtin_(popcount|parity|ctz|clz|ffs)(l|ll)?"
    r"|__builtin_(bswap(16|32|64)|expect|(add|sub|mul)_overflow)"
    r"|__metadata__"  # Not gcc's, but a key in `safetensors` files
)
WORD_RE = re.compile(r"[A-Za-z_$][\w$]*")
MACRO_RE = re.compile(r"#define (?P<name>\w+)(?P<parameters>\(.*?\))? ?(?P<body>.*)")
MACRO_PREFIXES = ("RX_", "RATTLEX_")
DIRECTIVE_MARKS = ("#", "%:", "??=")  # C has these three spellings of `#`
NAME_PREFIX = "rx_"
# What gcc itself may call for plain arithmetic, copies and position-independent code
COMPILER_CALLS_RE = re.compile(
    r"mem(cpy|move|set|cmp)|_GLOBAL_OFFSET_TABLE_"
    r"|__(popcount|parity|ctz|clz|ffs|bswap|u?div|u?mod|u?divmod|mul)[sdt]i\d"
)

RODATA_SECTION_RE = re.compile(r"\.rodata(?:\.[A-Za-z0-9_.]+)?")
RELA_RODATA_SECTION_RE = re.compile(r"\.rela\.rodata(?:\.[A-Za-z0-9_.]+)?")
DATA_SECTIONS = frozenset({".data", ".data.rel.ro", ".data.rel.ro.local"})
RELA_SECTIONS = frozenset({".rela.text", ".rela.eh_frame", ".rela.data", ".rela.data.rel.ro", ".rela.data.rel.ro.local"})
SECTION_LINE_RE = re.compile(
    r"^\s*\[\s*(?P<idx>\d+)\]\s+"
    r"(?:(?P<null_type>NULL)|(?P<name>\S+)\s+(?P<type>[A-Z0-9_]+))\s+"
    r"[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+"
    r"(?P<flags>[A-Za-z]*)\s+\d+\s+\d+\s+\d+\s*$"
)
SYMBOL_LINE_RE = re.compile(
    r"^\s*(?P<num>\d+):\s+[0-9a-fA-F]+\s+(?:0x)?[0-9a-fA-F]+\s+"
    r"(?P<type>\S+)\s+(?P<bind>\S+)\s+(?P<vis>\S+)\s+(?P<ndx>\S+)(?:\s+(?P<name>.*?))?\s*$"
)


class Refused(Exception):
    pass


def run(command: List[str], failure: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, env=C_LOCALE_ENV)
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
        if line.lstrip().startswith(DIRECTIVE_MARKS):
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


def is_allowed_section(idx: int, name: str, sec_type: str, flags: str) -> bool:
    """Strict ELF section allowlist (name, type, and flags) for a header compiled on its own."""
    if idx == 0:
        return name == "" and sec_type == "NULL" and flags == ""
    if name == ".text":
        return sec_type == "PROGBITS" and set(flags) <= {"A", "X"}
    if name == ".note.GNU-stack":
        return sec_type == "PROGBITS" and flags == ""
    if "X" in flags:
        return False
    if RODATA_SECTION_RE.fullmatch(name):
        return sec_type == "PROGBITS" and "W" not in flags
    if name in DATA_SECTIONS:
        return sec_type == "PROGBITS"
    if name == ".bss":
        return sec_type == "NOBITS"
    if name in RELA_SECTIONS or RELA_RODATA_SECTION_RE.fullmatch(name):
        return sec_type == "RELA" and "W" not in flags
    if name == ".comment":
        return sec_type == "PROGBITS" and "W" not in flags
    if name == ".note.gnu.property":
        return sec_type == "NOTE" and "W" not in flags
    if name == ".eh_frame":
        return sec_type in ("PROGBITS", "X86_64_UNWIND") and "W" not in flags
    if name == ".symtab":
        return sec_type == "SYMTAB" and flags == ""
    if name in (".strtab", ".shstrtab"):
        return sec_type == "STRTAB" and flags == ""
    return False


def check_sections(output: str) -> Dict[int, str]:
    """Verify `readelf -SW` output against the section allowlist and return `{index: name}`."""
    sections: Dict[int, str] = {}
    has_gnu_stack = False
    for line in output.splitlines():
        stripped = line.lstrip()
        if not stripped.startswith("[") or stripped.startswith("[Nr]"):
            continue
        match = SECTION_LINE_RE.match(line)
        if match is None:
            raise Refused(f"cannot parse ELF section line: `{stripped}`")
        idx = int(match["idx"])
        name = "" if match["null_type"] else match["name"]
        sec_type = match["null_type"] or match["type"]
        flags = match["flags"]
        if not is_allowed_section(idx, name, sec_type, flags):
            raise Refused(f"disallowed ELF section `{name}` (type `{sec_type}`, flags `{flags or '-'}`)")
        if name == ".note.GNU-stack":
            has_gnu_stack = True
        sections[idx] = name
    if not sections:
        raise Refused("readelf reported no ELF sections")
    if not has_gnu_stack:
        raise Refused("its object file lacks a non-executable `.note.GNU-stack` section")
    return sections


def check_symbols(output: str, sections: Dict[int, str]) -> None:
    """Verify `readelf -sW` output against the symbol-type, binding, section, and name allowlist."""
    sym_count = 0
    for line in output.splitlines():
        if not re.match(r"^\s*\d+:", line):
            continue
        match = SYMBOL_LINE_RE.match(line)
        if match is None:
            raise Refused(f"cannot parse ELF symbol line: `{line.strip()}`")
        sym_count += 1
        num = int(match["num"])
        sym_type, bind, vis, ndx = match["type"], match["bind"], match["vis"], match["ndx"]
        name = match["name"] or ""
        if num == 0:
            if (sym_type, bind, ndx, name) != ("NOTYPE", "LOCAL", "UND", ""):
                raise Refused(f"unexpected null ELF symbol entry: `{line.strip()}`")
            continue
        if vis != "DEFAULT":
            raise Refused(f"its `{name}` has non-default visibility `{vis}`")
        if sym_type in ("IFUNC", "GNU_IFUNC") or sym_type.startswith(("OS", "PROC")):
            raise Refused(f"it may not define indirect or special symbol `{name}` (`{sym_type}`)")
        if sym_type == "FILE":
            if bind != "LOCAL" or ndx != "ABS":
                raise Refused(f"unexpected FILE symbol `{name}` (`{bind}`, `{ndx}`)")
            continue
        if sym_type == "SECTION":
            if bind != "LOCAL" or not ndx.isdigit() or int(ndx) not in sections:
                raise Refused(f"unexpected SECTION symbol `{name}` (`{bind}`, `{ndx}`)")
            continue
        if ndx == "UND":
            if sym_type not in ("NOTYPE", "FUNC") or bind not in ("GLOBAL", "WEAK"):
                raise Refused(f"unexpected undefined symbol `{name}` (`{sym_type}`, `{bind}`)")
            if not COMPILER_CALLS_RE.fullmatch(name):
                raise Refused(f"it may not use `{name}`, which it doesn't define")
            continue
        if not ndx.isdigit() or int(ndx) not in sections:
            raise Refused(f"its `{name}` has disallowed section index `{ndx}` (`{sym_type}`)")
        if bind != "LOCAL":
            raise Refused(f"its `{name}` has to be `static`")
        sec_name = sections[int(ndx)]
        if sec_name == ".text":
            if sym_type != "FUNC":
                raise Refused(f"its `{name}` in `.text` has type `{sym_type}`, not `FUNC`")
        elif RODATA_SECTION_RE.fullmatch(sec_name) or sec_name in DATA_SECTIONS or sec_name == ".bss":
            if sym_type != "OBJECT":
                raise Refused(f"its `{name}` in `{sec_name}` has type `{sym_type}`, not `OBJECT`")
        else:
            raise Refused(f"its `{name}` lies in disallowed section `{sec_name}`")
        if not name.startswith(NAME_PREFIX) and "." not in name:
            raise Refused(f"the name of its `{name}` has to begin with {NAME_PREFIX}")
    if sym_count == 0:
        raise Refused("readelf reported no ELF symbols")


def check_object(compiled: Path) -> None:
    """Check the compiled header's ELF sections and symbol table via `readelf`."""
    sections = check_sections(run(["readelf", "-SW", str(compiled)], "readelf can't read its sections"))
    check_symbols(run(["readelf", "-sW", str(compiled)], "readelf can't read its symbols"), sections)


def expand_header(test: Path, header: Path, content: str, flags: List[str]) -> str:
    """Expand `content` where `test` includes `header` and return the text between two unique marks."""
    begin, end = (f"rattlex_{secrets.token_hex(16)}" for _ in range(2))
    header.write_text(f"{SYSTEM_HEADERS}{begin}\n{content}\n{end}\n", encoding="utf-8")
    expanded = run([*GCC, *flags, "-E", "-P", "-dD", str(test)], "gcc can't expand it")
    before, _, rest = expanded.partition(begin)
    text, mark, after = rest.partition(end)
    if not mark or begin in after or end in after or end in before:
        raise Refused("the test has to include it just once, and it has to leave no comment or `#if` open")
    return text


def check_header(
    test: Path, header: Path, content: str, flags: List[str], check_sanitizers: bool = True
) -> str:
    """Check `content` as the header of `test` and return the exact expanded text to compile."""
    for name in INCLUDE_RE.findall(content):  # The checks below would refuse it too, less clearly
        if name not in ALLOWED_HEADERS:
            raise Refused(f"it may include only {', '.join(ALLOWED_HEADERS)}, and not {name}")

    text = expand_header(test, header, content, flags)
    reference_sets: List[List[str]] = [[]]
    if check_sanitizers:
        reference_sets.append(SANITIZERS)
    for other in reference_sets:
        if other != flags:
            other_text = expand_header(test, header, content, other)
            if other_text != text:
                raise Refused("its expanded text differs with and without sanitizers")
    by_itself = header.with_name("by_itself.c")
    by_itself.write_text(f'#include "{header.name}"\n', encoding="utf-8")
    if expand_header(by_itself, header, content, flags) != text:
        raise Refused("its expanded text differs with and without the test")
    constants = check_expanded(text)
    if expand_header(test, header, text, flags).split() != text.split():
        raise Refused("gcc would expand its text a second time, so the test would get other code than this checks")

    alone = header.with_name("alone.c")
    alone.write_text(
        f"{SYSTEM_HEADERS}{text}\n"
        + "".join(f'_Static_assert((({name}) != 0) || 1, "a constant");\n' for name in constants),
        encoding="utf-8",
    )
    compiled = alone.with_suffix(".o")
    run(
        [*HEADER_GCC, "-c", str(alone), "-o", str(compiled)],
        "it doesn't compile under strict C17 without the test, or one of its macros isn't a constant",
    )
    check_object(compiled)
    return text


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
                checked_text = check_header(test, header, content, flags, check_sanitizers=suite.sanitize)
            except Refused as refusal:
                raise Refused(f"{suite.header}: {refusal}") from None
            header.write_text(f"{SYSTEM_HEADERS}{checked_text}\n", encoding="utf-8")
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
