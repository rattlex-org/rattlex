#!/usr/bin/env python3
"""
Check the proofs of RattleX's `.rt` programs again, with both kernels and without the compiler.

Gate 4 believes its compiler: the kernel that checks the proofs is a part of it, and no theorem covers
that executable. This script takes the proofs that `check_verdicts.py --caches DIR` left, and trusts none
of them. For each program, `rattle/bootstrap/recheck/recheck.sh`, which is Rattle's own:

1. Has `antt` check the program's claim, in `rattle/bootstrap/recheck/claims/`, from source.
2. Has `antt` check the logic, the model of x86-64 and Linux, and the proof of the small backend.
3. Has `antt-core --kernel both` check all of that and all proofs: those of the library, of the program
   and of the backend. Together they have to prove the claim, with no axiom.
4. Compiles the MIR that was proved with that backend, inside of `antt`.

Then the program's own test runs on the executable that came out. It isn't the file that Gate 4 makes.

A hostile compiler must not have been able to change this folder, or `antt`. So CI runs this on a machine
that the compiler never ran on, and that gets only the proofs from the other one. This takes about 25
minutes on two processors, and up to 6 GiB of memory. Build `antt` first, as for Gate 2.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python3 -I` leaves it out
from check_contract_patterns import check_claim as check_claim_patterns  # noqa: E402
from check_verdicts import MOST_THREADS, ROOT, Refused, find_programs, sha256_of, test_program  # noqa: E402

RECHECK = Path("rattle") / "bootstrap" / "recheck"
BINARIES = Path("antt") / "target" / "debug"
NAME_RE = re.compile(r"\w[\w.-]*", re.ASCII)


def caches_of(program: str, folder: Path) -> List[Path]:
    """The folders with a program's proofs, each after those that it uses."""
    order = folder / f"{program}.order"
    if not order.is_file():
        raise Refused(f"there are no proofs of {program} in {folder}: make them with check_verdicts.py --caches")
    names = order.read_text(encoding="utf-8").splitlines()
    if not names:
        raise Refused(f"{order} lists no proof folders")
    for name in names:
        if not NAME_RE.fullmatch(name) or not (folder / name).is_dir() or (folder / name).is_symlink():
            raise Refused(f"{order} lists {name!r}, which isn't a folder beside it")
    return [folder / name for name in names]


def recheck(root: Path, program: str, caches: List[Path], work: Path) -> Path:
    """Check a program's claim with both kernels. Return the executable that meets it."""
    claim_file = root / RECHECK / "claims" / f"{program}.antt"
    if not claim_file.is_file():
        raise Refused(f"{program} has no claim in {RECHECK}/claims, so its proofs can't be rechecked")
    if findings := check_claim_patterns(claim_file, root):
        details = "\n".join(f"  {finding.format()}" for finding in findings)
        raise Refused(f"{program}'s recheck claim has misleading KD-008 pattern binder(s):\n{details}")
    antt, antt_core = root / BINARIES / "antt", root / BINARIES / "antt-core"
    for binary in (antt, antt_core):
        if not os.access(binary, os.X_OK):
            raise Refused(f"{binary} is missing: run cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core")
    executable, scratch = work / program, work / f"{program}.work"
    done = subprocess.run(
        ["bash", str(root / RECHECK / "recheck.sh"), program, str(executable), *map(str, caches)],
        env={
            "PATH": os.environ["PATH"],
            "ANTT": str(antt),
            "ANTT_CORE": str(antt_core),
            "KERNEL": "both",
            "JOBS": str(min(MOST_THREADS, os.cpu_count() or 1)),
            "WORK": str(scratch),
        },
        cwd=work,
    )
    shutil.rmtree(scratch, ignore_errors=True)
    if done.returncode != 0 or not executable.is_file():
        raise Refused(f"the recheck of {program} failed")
    return executable


def main(argv: List[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Check the proofs of RattleX's .rt programs again, with both kernels.")
    parser.add_argument("--caches", type=Path, required=True, help="the folder that check_verdicts.py --caches made")
    args = parser.parse_args(argv)
    try:
        programs = find_programs(root)
        if not programs:
            raise Refused("there is no program, so nothing was checked")
        with tempfile.TemporaryDirectory() as directory:
            executables = []
            for program in programs:
                caches = caches_of(program.name, args.caches.resolve())
                executables.append(recheck(root, program.name, caches, Path(directory)))
                print(f"[PASS] Both kernels accept {program.name}: SHA-256 {sha256_of(executables[-1])}", flush=True)
            # Last, since a test may also run code that no proof covers
            for program, executable in zip(programs, executables):
                test_program(program, executable)
    except (Refused, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print(f"[PASS] {len(programs)} program(s) rechecked with both kernels, and without the compiler.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
