#!/usr/bin/env python3
"""
Runs the proved `slice_guard`, and holds the C guard to its answers. Gate 4 starts it:

  python3 -I verified_libs/slice_guard/test_program.py EXECUTABLE

The proof covers every list of arguments, so the first test only shows that the executable starts and
that its statuses mean what its README says. The second test is about `runtime/ffi_guard/slice_guard.h`,
which has no proof: it gets the same cases, most of them at the edges, and has to give the same answers.
That header is checked first as Gate 3 checks it, so it can only compute, and can't tell what this test does.
"""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))  # `python3 -I` leaves it out
from run_c_suites import SYSTEM_HEADERS, check_header  # noqa: E402

HEADER = ROOT / "runtime" / "ffi_guard" / "slice_guard.h"
LIMIT = 1 << 64
CASES = 6000
FEWEST_OF_EACH = 100  # Cases with each of the statuses 0 to 6
EMPTY = ("0", "0", "1", "1")

EXAMPLES: List[Tuple[int, List[str]]] = [
    (0, ["4096", "16", "8", "8", "8192", "16", "8", "8"]),
    (0, ["4096", "16", "8", "8", "4224", "16", "8", "8"]),  # They touch, and share no byte
    (0, ["123", "0", "1", "1", "123", "0", "1", "1"]),
    (1, ["0", "16", "8", "8", *EMPTY]),
    (2, ["4097", "16", "8", "8", *EMPTY]),
    (3, ["4096", str(2**61), "8", "8", *EMPTY]),  # 2^64 bytes, and not 0
    (4, [str(LIMIT - 8), "1", "8", "8", *EMPTY]),
    (5, ["4096", "16", "8", "8", "4223", "1", "1", "1"]),
    (6, ["4096", "16", "8", "12", *EMPTY]),
    (6, ["4096", "16", "0", "8", *EMPTY]),
    (7, []),
    (7, ["4096", "16", "8", "8"]),
    (7, ["4096", "16", "8", "8", "8192", "16", "8", "8", "0"]),
    (7, [str(LIMIT), "0", "1", "1", *EMPTY]),
    (7, ["+1", "0", "1", "1", *EMPTY]),
    (7, ["", "0", "1", "1", *EMPTY]),
]

HARNESS = """\
#include <inttypes.h>
#include <stdio.h>
#include "slice_guard.h"

int main(void) {
    rx_raw_tainted_slice_t s, d;
    while (scanf("%" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64,
                 &s.ptr, &s.elem_count, &s.elem_size, &s.align, &d.ptr, &d.elem_count, &d.elem_size, &d.align) == 8) {
        rx_verified_slice_t vs, vd;
        printf("%d\\n", (int)-rx_validate_disjoint_pair(s, d, &vs, &vd));
    }
    return 0;
}
"""


def status_of(executable: Path, words: List[str]) -> int:
    return subprocess.run([str(executable), *words], timeout=10).returncode


def random_slice(rng: random.Random, near: Tuple[int, int] | None) -> List[int]:
    """A pointer, count, size and alignment. `near` has the start and end of another slice."""
    align = rng.choice([1, 1, 2, 4, 8, 8, 16, 4096, 1 << 63])
    size = rng.choice([1, 2, 3, 4, 8, 8, 12, 4096, 1 << 32, 1 << 61, 1 << 63, LIMIT - 1, rng.randrange(1, LIMIT)])
    most = (LIMIT - 1) // size  # The most elements whose length fits
    count = rng.choice([0, 1, 2, 3, rng.randrange(1, 100), rng.randrange(1, 100), most - 1, most, most + 1])
    count = min(max(count, 0), LIMIT - 1)
    length = count * size
    places = [0, 1, align, rng.randrange(LIMIT), *(LIMIT - length + step for step in (-align, -1, 0, 1))]
    if near is not None:
        start, end = near
        places += [end - 1, end, end + 1, start - length - 1, start - length, start - length + 1, start] * 3
    ptr = rng.choice(places)
    if rng.random() < 0.7:
        ptr -= ptr % align
    if rng.random() < 0.04:
        align = rng.choice([0, 3, 6, 12, LIMIT - 1, (1 << 63) + 1])
    if rng.random() < 0.03:
        size = 0
    return [ptr % LIMIT, count, size, align]


def random_cases() -> List[List[int]]:
    rng, cases = random.Random(20261223), []
    for _ in range(CASES):
        first = random_slice(rng, None)
        second = random_slice(rng, (first[0], first[0] + first[1] * first[2]))
        cases.append(first + second if rng.random() < 0.5 else second + first)
    return cases


def answers_of_c(cases: List[List[int]]) -> List[int]:
    with tempfile.TemporaryDirectory() as directory:
        source, header, program = (Path(directory) / name for name in ("compare.c", HEADER.name, "compare"))
        source.write_text(HARNESS, encoding="utf-8")
        checked = check_header(source, header, HEADER.read_text(encoding="utf-8"), [])
        header.write_text(f"{SYSTEM_HEADERS}{checked}\n", encoding="utf-8")
        subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(program)], check=True)
        given = "".join(" ".join(map(str, case)) + "\n" for case in cases)
        shown = subprocess.run([str(program)], input=given, stdout=subprocess.PIPE, encoding="ascii", check=True)
    return [int(line) for line in shown.stdout.splitlines()]


def main(executable: Path) -> int:
    for expected, words in EXAMPLES:
        found = status_of(executable, words)
        if found != expected:
            print(f"[FAIL] {words} gives {found}, and should give {expected}", file=sys.stderr)
            return 1

    cases = random_cases()
    proved = [status_of(executable, [str(number) for number in case]) for case in cases]
    seen = Counter(proved)
    if set(seen) != set(range(7)) or min(seen.values()) < FEWEST_OF_EACH:
        print(f"[FAIL] the cases are no longer varied enough: {sorted(seen.items())}", file=sys.stderr)
        return 1
    answers = answers_of_c(cases)
    if len(answers) != len(cases):
        print(f"[FAIL] slice_guard.h gave {len(answers)} answers for {len(cases)} cases", file=sys.stderr)
        return 1
    for case, ours, theirs in zip(cases, proved, answers):
        if ours != theirs:
            print(f"[FAIL] {case}: the proved program gives {ours}, and slice_guard.h gives {theirs}", file=sys.stderr)
            return 1
    print(f"[PASS] {len(EXAMPLES)} examples, and slice_guard.h agrees on {len(cases)} cases: {sorted(seen.items())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]).resolve()))
