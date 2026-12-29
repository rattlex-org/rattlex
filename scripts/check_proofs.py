#!/usr/bin/env python3
"""
Gate 2: check every AnTT proof of RattleX with the real `antt` and `antt-core`.

1. `verified_libs/rattlex_core`: `antt` accepts all of it, and `check_theorem_signatures.py` holds its
   theorems and public names to THEOREM_SIGNATURES.lock.
2. Each pending goal (RFC-0003), which is a small library in `tasks/<node>/<task>/goal/`:
   - `src/Goal.antt` says what to prove, as the type `Goal`. SPEC_LOCK locks its text, and GOALS.lock
     locks its meaning: the hash of `Goal` with every definition that it rests on.
   - `src/Proof.antt` is for the contributor. It may hold unfinished work, but no broken proof. Once
     it has an `answer`, that must be a proof of `Goal` itself, for both kernels and with no axioms.
3. All of these texts but `Proof.antt` do without notation that is easily misread: check_notation.py.

It uses new caches each time. Without `antt` it fails: a check that didn't run must not look like a pass.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python3 -I` leaves it out
import check_notation as notation  # noqa: E402
import check_theorem_signatures as signatures  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CORE = Path("verified_libs") / "rattlex_core"
GOALS_LOCK = "GOALS.lock"
GOALS_HEADER = """\
# RattleX pending goals (RFC-0003): the meaning of each `Goal` that is still to be proved
# Protected by SPEC_LOCK.sha256. Each line is the SHA-256 of what `antt-core --show` prints for a goal,
# with all definitions that it rests on, and then the name of its library.
# A maintainer writes it with: python3 -I scripts/check_proofs.py --update-goals

"""


class Refused(Exception):
    pass


def read_goals_lock(path: Path) -> Dict[str, str]:
    """Read GOALS.lock into {library: hash}."""
    if not path.is_file():
        raise Refused(f"{path.name} is missing")
    goals: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        digest, _, library = line.partition("  ")
        if len(digest) != 64 or not library or library in goals:
            raise Refused(f"{path.name} has a malformed or repeated line: {line!r}")
        goals[library] = digest
    return goals


def find_goals(root: Path) -> Dict[str, Path]:
    """Find the goal libraries: {library: folder}."""
    goals: Dict[str, Path] = {}
    for project in sorted(root.glob("tasks/*/*/goal/antt-project.json")):
        library = json.loads(project.read_text(encoding="utf-8"))["name"]
        if library in goals:
            raise Refused(f"two goals have the name {library}")
        goals[library] = project.parent
    return goals


def check_library(root: Path, folder: Path, library: str, cache: Path, any_notation: str = "") -> None:
    """Have `antt` check a library into an empty cache. It must report no problem, and nor may check_notation.py."""

    def antt(*words: str, stderr: int) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(root / "antt" / "target" / "debug" / "antt"), *words],
            cwd=folder,
            env=os.environ | {"ANTT_CACHE_DIR": str(cache)},
            stdout=subprocess.PIPE,
            stderr=stderr,
            encoding="utf-8",
        )

    def tokens_of(file: str) -> List[dict]:
        listed = antt("tokens", file, stderr=subprocess.DEVNULL)
        answer = json.loads(listed.stdout) if listed.returncode == 0 else {}
        if answer.get("version") != 3 or answer["refused"] is not None:
            raise Refused(f"`antt tokens` can't list the names in {folder.relative_to(root)}/{file}")
        return answer["tokens"]

    checked = antt("check", "src", stderr=subprocess.STDOUT)
    errors = signatures.verify_check_log(checked.stdout, library)
    if checked.returncode != 0 or errors:
        raise Refused("\n".join([f"antt refused {folder.relative_to(root)}:", checked.stdout.rstrip(), *errors]))
    pattern_warnings = [
        line
        for line in checked.stdout.splitlines()
        if ": warning: this pattern binds a variable" in line
        and (not any_notation or not line.startswith(f"{any_notation}:"))
    ]
    if pattern_warnings:
        raise Refused(
            "\n".join([f"antt warned of a misleading pattern in {folder.relative_to(root)}:", *pattern_warnings])
        )
    misleading = notation.check_library(folder, root / "antt", tokens_of, skip=any_notation)
    if misleading:
        reason = "is easily misread (docs/DEVELOPING.md, section 6)"
        raise Refused("\n".join([f"antt accepts {folder.relative_to(root)}, but its text {reason}:", *misleading]))


def check_core(root: Path) -> None:
    with tempfile.TemporaryDirectory() as directory:
        cache = Path(directory) / "cache"
        check_library(root, root / CORE, CORE.name, cache)
        arguments = {
            "--antt-core": root / "antt" / "target" / "debug" / "antt-core",
            "--cache-dir": cache,
            "--src-dir": root / CORE / "src",
            "--lock": root / "THEOREM_SIGNATURES.lock",
        }
        if signatures.main([str(word) for pair in arguments.items() for word in pair]) != 0:
            raise Refused(f"{CORE} doesn't match THEOREM_SIGNATURES.lock")


def has_answer(cache: Path, library: str) -> bool:
    """Whether Proof.antt defines `answer`, by the interface that `antt` wrote for it."""
    found = []
    for path in cache.glob("*.oantt"):
        header = signatures.read_checked_header(path)
        if header["library"] == library and header["module"] == f"{library}.Proof":
            rows = json.loads(header["interface"])["globals"]
            found.append(any(f"{library}.Proof.answer" in row["kernel"].values() for row in rows))
    if len(found) != 1:
        raise Refused(f"expected one checked file for {library}.Proof, and there are {len(found)}")
    return found[0]


def check_goal(root: Path, folder: Path, library: str) -> Tuple[str, bool]:
    """Check a goal and its proof. Return the hash of the goal's meaning, and whether it is proved."""
    with tempfile.TemporaryDirectory() as directory:
        cache = Path(directory) / "cache"
        check_library(root, folder, library, cache, any_notation="src/Proof.antt")
        # `antt-core` shows only the type of `Goal` itself, so Goal.antt has a lemma that mentions it
        goal, locked, answer = (f"{library}.{name}" for name in ("Goal.Goal", "Goal.locked", "Proof.answer"))
        names = [locked] + ([answer] if has_answer(cache, library) else [])
        shown = signatures.parse_antt_core_stdout(
            signatures.run_antt_core(root / "antt" / "target" / "debug" / "antt-core", cache, "both", "nat", names),
            names,
            "both",
        )
    expected = {locked: f'"{locked}" : "{goal}" → "{goal}"', answer: f'"{answer}" : "{goal}"'}
    for name in names:
        if shown[name][1] != expected[name]:
            raise Refused(f"this must be `{expected[name]}`, and it is:\n{shown[name][1]}")
    return shown[locked][0], len(names) == 2


def main(argv: List[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Check all AnTT proofs of RattleX, as Gate 2 does.")
    parser.add_argument(
        "--require", metavar="GOAL", help="also fail unless this pending goal is proved, such as p1_01c"
    )
    parser.add_argument(
        "--update-goals", action="store_true", help=f"write {GOALS_LOCK} anew, for a maintainer to review"
    )
    args = parser.parse_args(argv)
    try:
        for binary in ("antt", "antt-core"):
            if not os.access(root / "antt" / "target" / "debug" / binary, os.X_OK):
                raise Refused(
                    f"antt/target/debug/{binary} isn't built, so nothing was checked. Build it first:\n"
                    "  cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core"
                )
        folders = find_goals(root)
        if args.require is not None and args.require not in folders:
            raise Refused(f"there is no pending goal {args.require}")
        lock = {} if args.update_goals else read_goals_lock(root / GOALS_LOCK)
        if not args.update_goals and set(lock) != set(folders):
            raise Refused(f"{GOALS_LOCK} lists {sorted(lock)}, and tasks/ has {sorted(folders)}")

        check_core(root)
        proved: Dict[str, bool] = {}
        for library, folder in folders.items():
            digest, proved[library] = check_goal(root, folder, library)
            if args.update_goals:
                lock[library] = digest
            elif lock[library] != digest:
                raise Refused(
                    f"the meaning of goal {library} changed, through Goal.antt or a definition that it uses: "
                    f"{GOALS_LOCK} has {lock[library][:16]}..., and it is now {digest[:16]}..."
                )
            state = "[PASS] proved" if proved[library] else "[OPEN] not proved yet"
            print(f"{state}: goal {library} in {folder.relative_to(root)}")
        if args.update_goals:
            lines = "".join(f"{lock[library]}  {library}\n" for library in sorted(lock))
            (root / GOALS_LOCK).write_text(GOALS_HEADER + lines, encoding="utf-8")
            print(f"[UPDATED] {GOALS_LOCK}")
        if args.require is not None and not proved[args.require]:
            raise Refused(f"goal {args.require} has no `answer` yet, in {folders[args.require].relative_to(root)}/src/Proof.antt")
    except (Refused, OSError, RuntimeError, ValueError, LookupError, TypeError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print(f"[PASS] All AnTT proofs checked: {CORE.name}, and {sum(proved.values())} of {len(proved)} pending goal(s) proved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
