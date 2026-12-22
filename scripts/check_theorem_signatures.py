#!/usr/bin/env python3
"""
RattleX Gate 2 Anti-Hollowing Theorem Signature Lock Verifier.

Closes the specification-weakening / theorem-hollowing bypass:
1. Reads the frozen manifest of substantive theorems and definitional boundary stubs
   from `THEOREM_SIGNATURES.lock` (itself SHA-256 locked in `SPEC_LOCK.sha256` and `.github/CODEOWNERS`).
2. Runs `antt-core --kernel both --allow-native-ext nat --show <theorem>... <cache_dir>`.
3. Strictly asserts:
   - Exit status 0.
   - Both `kernel: new` (`judge`) and `kernel: proved` (Aeneas-verified) executed with
     `not checked: 0 files with statements alone, 0 second files with the same items`.
   - Every `--show` block reports `axioms: none` (zero custom axioms).
   - Final line is `passed`.
   - For EVERY locked theorem, BOTH its verbatim statement type AND the SHA-256 of all
     definitions/records/datatypes transitively referenced by its statement match
     `THEOREM_SIGNATURES.lock` byte-for-byte.
4. Any attempt to hollow a theorem conclusion (e.g. `distinct_slots_disjoint` -> `base_addr ≡ base_addr`)
   or silently weaken a referenced predicate (e.g. `valid_range_bool` `ltb` -> `leb`) fails immediately
   with a clear diff. Pure proof-body refactors (keeping statements and referenced defs unchanged) pass.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

RESTS_RE = re.compile(
    r"^-- it rests on (?P<rests>\d+)(?: other items?)?; "
    r"items that took an answer from native code: (?P<native>\d+); "
    r"axioms: (?P<axioms>.+)$"
)
KERNEL_LINE_RE = re.compile(r"^kernel:\s*(\S+)$")
CHECKED_DIR_RE = re.compile(
    r'^"[^"]+":\s+\d+\s+modules checked;\s+'
    r"not checked:\s+0 files with statements alone,\s+0 second files with the same items;"
)
NATIVE_HDR_RE = re.compile(r"^native extensions enabled:\s*(.+?);")


@dataclass
class TheoremEntry:
    name: str
    kind: str  # "substantive" or "boundary_stub"
    block_sha256: str
    statement: str


@dataclass
class LockFile:
    kernel: str
    allow_native_ext: str
    axioms: str
    entries: List[TheoremEntry]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_antt_core_stdout(
    raw_stdout: str, expected_names: List[str], expected_kernel: str
) -> Dict[str, Tuple[str, str]]:
    """
    Parse `antt-core --show ...` stdout, enforcing kernel headers, zero unchecked files,
    zero axioms on every theorem, and `passed` trailer.

    Returns `{qualified_name: (block_sha256, statement_text)}`.
    """
    lines = raw_stdout.replace("\r\n", "\n").splitlines()
    while lines and not lines[-1].strip():
        lines.pop()

    if not lines or lines[-1].strip() != "passed":
        last = lines[-1] if lines else "<empty>"
        raise ValueError(f"antt-core output did not end with 'passed' (last line: {last!r})")
    lines = lines[:-1]

    # Parse header up to the first blank line after `native extensions enabled:` / `checked:`
    seen_kernels: List[str] = []
    verified_dir_lines = 0
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line == "":
            idx += 1
            break
        km = KERNEL_LINE_RE.match(line)
        if km:
            seen_kernels.append(km.group(1))
        elif CHECKED_DIR_RE.match(line):
            verified_dir_lines += 1
        elif line.startswith('"') and "modules checked;" in line:
            raise ValueError(f"unexpected unchecked files in antt-core header: {line!r}")
        idx += 1

    if expected_kernel == "both":
        if "new" not in seen_kernels or "proved" not in seen_kernels:
            raise ValueError(
                f"expected both 'new' and 'proved' kernels to run; saw {seen_kernels!r}"
            )
        if verified_dir_lines < 2:
            raise ValueError(
                f"expected 2 verified module-check lines (both kernels); saw {verified_dir_lines}"
            )
    elif expected_kernel not in seen_kernels:
        raise ValueError(f"expected kernel {expected_kernel!r}; saw {seen_kernels!r}")

    # Split remaining lines into one block per `-- it rests on ...` footer
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in lines[idx:]:
        m = RESTS_RE.match(line.strip())
        if m:
            axioms = m.group("axioms").strip()
            if axioms != "none":
                raise ValueError(
                    f"forbidden axioms reported in --show block #{len(blocks) + 1}: {axioms!r}"
                )
            blocks.append(current)
            current = []
        else:
            current.append(line)

    if any(line.strip() for line in current):
        raise ValueError("unexpected trailing lines after last '-- it rests on' block")

    if len(blocks) != len(expected_names):
        raise ValueError(
            f"expected {len(expected_names)} --show blocks from antt-core, got {len(blocks)}"
        )

    parsed: Dict[str, Tuple[str, str]] = {}
    for expected_name, block_lines in zip(expected_names, blocks):
        # Trim leading/trailing blank lines inside block
        while block_lines and not block_lines[0].strip():
            block_lines = block_lines[1:]
        while block_lines and not block_lines[-1].strip():
            block_lines = block_lines[:-1]
        if not block_lines:
            raise ValueError(f"empty --show block for {expected_name}")

        # Extract the final statement item (starts with `"<expected_name>"` followed by `:` or `{`)
        stmt_start = None
        quoted = f'"{expected_name}"'
        for i in range(len(block_lines) - 1, -1, -1):
            ln = block_lines[i]
            if ln.startswith(quoted + " :") or ln.startswith(quoted + " {"):
                stmt_start = i
                break
        if stmt_start is None:
            raise ValueError(
                f"could not locate statement header for {expected_name!r} in --show block "
                f"(last line: {block_lines[-1]!r})"
            )

        statement = "\n".join(block_lines[stmt_start:]).strip()
        full_block = "\n".join(block_lines) + "\n"
        parsed[expected_name] = (sha256_text(full_block), statement)

    return parsed


def parse_lock_file(lock_path: Path) -> LockFile:
    if not lock_path.is_file():
        raise FileNotFoundError(f"Theorem signature lock not found: {lock_path}")

    meta: Dict[str, str] = {}
    entries: List[TheoremEntry] = []
    cur_kind: str | None = None
    cur_name: str | None = None
    cur_sha: str | None = None
    cur_stmt_lines: List[str] = []

    def flush() -> None:
        nonlocal cur_kind, cur_name, cur_sha, cur_stmt_lines
        if cur_name is not None:
            assert cur_kind is not None
            entries.append(
                TheoremEntry(
                    name=cur_name,
                    kind=cur_kind,
                    block_sha256=cur_sha or "",
                    statement="\n".join(cur_stmt_lines).strip(),
                )
            )
        cur_kind = None
        cur_name = None
        cur_sha = None
        cur_stmt_lines = []

    for raw in lock_path.read_text(encoding="utf-8").replace("\r\n", "\n").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            flush()
            header = stripped[1:-1].strip()
            parts = header.split(None, 1)
            if len(parts) != 2 or parts[0] not in ("substantive", "boundary_stub"):
                raise ValueError(f"invalid section header in {lock_path}: {stripped!r}")
            cur_kind, cur_name = parts[0], parts[1].strip()
            continue

        if cur_name is None:
            if ":" not in raw:
                raise ValueError(f"malformed header line in {lock_path}: {raw!r}")
            k, v = raw.split(":", 1)
            meta[k.strip()] = v.strip()
        elif stripped.startswith("block_sha256:"):
            cur_sha = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("statement:"):
            rest = raw.split("statement:", 1)[1].strip()
            if rest:
                cur_stmt_lines.append(rest)
        else:
            cur_stmt_lines.append(raw)

    flush()
    if not entries:
        raise ValueError(f"no theorem entries found in {lock_path}")

    return LockFile(
        kernel=meta.get("kernel", "both"),
        allow_native_ext=meta.get("allow_native_ext", "nat"),
        axioms=meta.get("axioms", "none"),
        entries=entries,
    )


def format_lock_file(lock: LockFile, parsed: Dict[str, Tuple[str, str]]) -> str:
    n_sub = sum(1 for e in lock.entries if e.kind == "substantive")
    n_stub = sum(1 for e in lock.entries if e.kind == "boundary_stub")
    lines = [
        "# RattleX Frozen AnTT Theorem Signature Lock (Gate 2 Anti-Hollowing Guard)",
        "# DO NOT EDIT MANUALLY in Track-2 PRs. Protected by SPEC_LOCK.sha256 and .github/CODEOWNERS.",
        "# Locks BOTH each theorem's verbatim type statement AND the SHA-256 of every definition,",
        "# record, and datatype transitively referenced by that statement (`antt-core --show`).",
        "#",
        "# Regenerate only after Track-1 RFC approval:",
        "#   python3 scripts/check_theorem_signatures.py --cache-dir <ANTT_CACHE_DIR> --update",
        "",
        f"kernel: {lock.kernel}",
        f"allow_native_ext: {lock.allow_native_ext}",
        "axioms: none",
        f"substantive_count: {n_sub}",
        f"boundary_stub_count: {n_stub}",
        "",
    ]
    for entry in lock.entries:
        block_sha, stmt = parsed[entry.name]
        lines.append(f"[{entry.kind} {entry.name}]")
        lines.append(f"block_sha256: {block_sha}")
        lines.append(f"statement: {stmt}")
        lines.append("")
    return "\n".join(lines)


def verify_entries(
    lock: LockFile, actual: Dict[str, Tuple[str, str]]
) -> List[str]:
    errors: List[str] = []
    if lock.axioms != "none":
        errors.append(f"lock file must require axioms: none (got {lock.axioms!r})")

    for entry in lock.entries:
        if entry.name not in actual:
            errors.append(f"missing theorem from antt-core output: {entry.name}")
            continue
        act_sha, act_stmt = actual[entry.name]
        if act_stmt != entry.statement:
            diff = "".join(
                difflib.unified_diff(
                    [entry.statement + "\n"],
                    [act_stmt + "\n"],
                    fromfile=f"frozen:{entry.name}",
                    tofile=f"actual:{entry.name}",
                )
            )
            errors.append(
                f"THEOREM STATEMENT CHANGED / HOLLOWED: {entry.name}\n{diff}"
            )
        elif act_sha != entry.block_sha256:
            errors.append(
                f"REFERENCED DEFINITION CHANGED for {entry.name}: "
                f"expected block_sha256={entry.block_sha256[:16]}..., "
                f"got {act_sha[:16]}... (a helper/record/predicate referenced by the theorem statement was altered)"
            )
    return errors


def run_antt_core(
    antt_core: Path,
    cache_dir: Path,
    kernel: str,
    allow_native_ext: str,
    names: List[str],
) -> str:
    cmd = [
        str(antt_core),
        "--kernel",
        kernel,
        "--allow-native-ext",
        allow_native_ext,
    ]
    for name in names:
        cmd.extend(["--show", name])
    cmd.append(str(cache_dir))

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"antt-core failed (exit {proc.returncode}):\n{proc.stderr or proc.stdout}"
        )
    return proc.stdout


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify AnTT dual-kernel theorem signatures against THEOREM_SIGNATURES.lock."
    )
    parser.add_argument(
        "--antt-core",
        type=Path,
        default=Path("antt/target/debug/antt-core"),
        help="Path to antt-core binary",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        required=True,
        help="ANTT_CACHE_DIR directory populated by `antt check`",
    )
    parser.add_argument(
        "--lock",
        type=Path,
        default=Path("THEOREM_SIGNATURES.lock"),
        help="Path to THEOREM_SIGNATURES.lock",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Regenerate THEOREM_SIGNATURES.lock from current cache (Track-1 RFC maintainers only)",
    )
    args = parser.parse_args(argv)

    lock = parse_lock_file(args.lock)
    names = [e.name for e in lock.entries]

    try:
        raw_stdout = run_antt_core(
            args.antt_core,
            args.cache_dir,
            lock.kernel,
            lock.allow_native_ext,
            names,
        )
        actual = parse_antt_core_stdout(raw_stdout, names, lock.kernel)
    except (RuntimeError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    if args.update:
        rendered = format_lock_file(lock, actual)
        args.lock.write_text(rendered, encoding="utf-8")
        n_sub = sum(1 for e in lock.entries if e.kind == "substantive")
        n_stub = sum(1 for e in lock.entries if e.kind == "boundary_stub")
        print(
            f"[UPDATED] {args.lock}: locked {n_sub} substantive theorems + "
            f"{n_stub} boundary stubs (dual-kernel, axioms: none)"
        )
        return 0

    errors = verify_entries(lock, actual)
    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    n_sub = sum(1 for e in lock.entries if e.kind == "substantive")
    n_stub = sum(1 for e in lock.entries if e.kind == "boundary_stub")
    print(
        f"[PASS] Gate 2 Theorem Signature Lock verified ({lock.kernel} kernels, axioms: none): "
        f"{n_sub} substantive theorems + {n_stub} definitional boundary stubs matched verbatim + transitive defs SHA-256."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
