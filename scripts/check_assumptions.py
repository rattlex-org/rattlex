#!/usr/bin/env python3
"""
RattleX Proof-Gate Assumption & Frozen-Spec Integrity Scanner (P0-02).

Enforces core Phase 0 mechanical CI guardrails:
1. Parses ACTIVE assumption IDs (ASM-NNN) from TRUST_LEDGER.md.
2. Scans code, proof, spec, and build files for:
   - Unregistered ASSUME_ID(ASM-XXX) or ASSUME_TODO(ASM-XXX) references.
   - Bare `sorry` / `admit` placeholders in proof/code files.
   - Bare `axiom` / `assume` declarations lacking an adjacent registered ASSUME_ID(ASM-NNN).
   - Unannotated `--unproved` compiler flags in code/build scripts.
   - Active temporary debt (`ASM-005`) when running in `--strict-tier2` mode.
3. Cryptographic Spec Hash Lock (`--spec-lock SPEC_LOCK.sha256`):
   - Verifies every frozen `.spec`, `NorthStar.antt`, ledger, and CI gate file
     against its SHA-256 digest (blocks 1-byte silent spec tampering).
   - Rejects missing locked files and untracked `.spec` / `NorthStar.antt` files.
   - Supports Track-1 maintainer regeneration via `--update-spec-lock`.
4. Optional `--changed-files` inspection to route Track-1 Spec/TCB PRs to RFC review.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Set

# Extensions subject to proof/code assumption scanning
CODE_EXTENSIONS = {
    ".rattle",
    ".rt",
    ".antt",
    ".lean",
    ".rs",
    ".c",
    ".h",
    ".s",
    ".S",
    ".spec",
}
BUILD_FILENAMES = {"Makefile", "Justfile", "BUILD.bazel"}
BUILD_EXTENSIONS = {".sh", ".mk", ".bzl"}

SKIP_DIRS = {
    ".git",
    "__pycache__",
    "target",
    "build",
    "dist",
    "node_modules",
    ".venv",
    "venv",
    "scripts",
    "docs",
    "rfcs",
    "blueprint",
    "skills",
    ".github",
}

LOCK_SKIP_DIRS = {
    ".git",
    "__pycache__",
    "target",
    "build",
    "dist",
    "node_modules",
    ".venv",
    "venv",
}

# Upstream snapshot roots excluded from default fast RattleX scanning
# (override with --include-upstream for full upstream audit)
UPSTREAM_ROOT_DIRS = {
    "rattle",
    "antt",
    "x86-model",
}

# Fixed core governance & gate files locked in SPEC_LOCK.sha256 (when present)
CORE_LOCKED_FILES = (
    ".github/CODEOWNERS",
    ".github/workflows/proof-gate.yml",
    "NORTH_STAR.md",
    "THEOREM_SIGNATURES.lock",
    "TRUST_LEDGER.md",
    "scripts/check_assumptions.py",
    "scripts/check_theorem_signatures.py",
)

# Protected paths requiring Spec RFC + core-maintainer review (Track 1)
PROTECTED_PREFIXES = (
    "antt/kernels/",
    "antt/crates/",
    "antt/Cargo.toml",
    "antt/Cargo.lock",
    "antt/rust-toolchain.toml",
    "rattle/logic/",
    "rattle/bootstrap/",
    "x86-model/",
    "models/",
    "rfcs/",
    "THEOREM_SIGNATURES.lock",
    "scripts/check_assumptions.py",
    "scripts/check_theorem_signatures.py",
    ".github/workflows/proof-gate.yml",
    ".github/CODEOWNERS",
    "SPEC_LOCK.sha256",
    "TRUST_LEDGER.md",
    "NORTH_STAR.md",
)

LEDGER_ROW_RE = re.compile(
    r"^\|\s*`(ASM-\d{3,})`\s*\|\s*`(ACTIVE|RETIRED|DEPRECATED)`\s*\|"
)
ASSUME_TAG_RE = re.compile(r"\b(?:ASSUME_ID|ASSUME_TODO)\(\s*(ASM-\d{3,})\s*\)")
FORBIDDEN_PLACEHOLDER_RE = re.compile(r"\b(?:sorry|admit)\b")
ANTT_HOLE_RE = re.compile(r"(?:^|[\s(\[{=:,])(\?[A-Za-z_][A-Za-z0-9_-]*|\{\!|\!\})")
BAZEL_UNPROVED_RE = re.compile(r"\bproved\s*=\s*False\b")
AXIOM_OR_ASSUME_RE = re.compile(r"\b(?:axiom|assume)\b")
UNPROVED_FLAG_RE = re.compile(r"--unproved\b")
LOCK_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s{2}(.+)$")


@dataclass
class Violation:
    path: str
    line: int
    code: str
    message: str


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_lockable_files(root: Path) -> List[str]:
    """Return sorted repo-relative POSIX paths of all files governed by SPEC_LOCK."""
    locked: Set[str] = set()
    for rel in CORE_LOCKED_FILES:
        if (root / rel).is_file():
            locked.add(rel)

    for top in sorted(root.iterdir()):
        if not top.is_dir():
            continue
        if top.name in LOCK_SKIP_DIRS or top.name in UPSTREAM_ROOT_DIRS:
            continue
        for path in top.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(root).parts
            if any(part in LOCK_SKIP_DIRS for part in rel_parts[:-1]):
                continue
            if path.suffix == ".spec" or path.name == "NorthStar.antt":
                locked.add(path.relative_to(root).as_posix())

    return sorted(locked)


def write_spec_lock(root: Path, lock_path: Path) -> List[str]:
    """Generate deterministic SPEC_LOCK.sha256 (Track-1 RFC maintainers only)."""
    files = collect_lockable_files(root)
    header = [
        "# RattleX Frozen Spec & Gate Integrity Lock (SHA-256)",
        "# DO NOT EDIT MANUALLY in Track-2 PRs. Regenerate only after Track-1 RFC approval:",
        "#   python3 scripts/check_assumptions.py --update-spec-lock SPEC_LOCK.sha256 --root .",
        "",
    ]
    lines = header + [f"{sha256_file(root / rel)}  {rel}" for rel in files]
    lock_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return files


def parse_spec_lock(lock_path: Path) -> tuple[Dict[str, str], List[Violation]]:
    """Parse SPEC_LOCK.sha256 into {rel_path: expected_sha256}."""
    if not lock_path.is_file():
        return {}, [
            Violation(
                lock_path.name,
                0,
                "SPEC_LOCK_NOT_FOUND",
                f"Spec lock file not found: {lock_path}",
            )
        ]

    entries: Dict[str, str] = {}
    violations: List[Violation] = []
    for idx, raw in enumerate(
        lock_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = LOCK_LINE_RE.match(raw)
        if not m:
            violations.append(
                Violation(
                    lock_path.name,
                    idx,
                    "SPEC_LOCK_SYNTAX",
                    "Malformed line in SPEC_LOCK.sha256 (expected '<64-hex>  <path>').",
                )
            )
            continue
        digest, rel_path = m.group(1).lower(), m.group(2).strip()
        entries[rel_path] = digest
    return entries, violations


def verify_spec_lock(root: Path, lock_path: Path) -> List[Violation]:
    """Verify all locked files match their SHA-256 and no lockable spec is untracked."""
    entries, violations = parse_spec_lock(lock_path)
    if violations and not entries:
        return violations

    lockable = set(collect_lockable_files(root))

    for rel_path, expected_digest in sorted(entries.items()):
        target = root / rel_path
        if not target.is_file():
            violations.append(
                Violation(
                    rel_path,
                    0,
                    "SPEC_LOCK_MISSING",
                    "Locked spec/gate file listed in SPEC_LOCK.sha256 is missing.",
                )
            )
            continue
        actual_digest = sha256_file(target)
        if actual_digest != expected_digest:
            violations.append(
                Violation(
                    rel_path,
                    0,
                    "SPEC_LOCK_MISMATCH",
                    f"Frozen spec/gate file modified without Track-1 RFC lock update (expected {expected_digest[:12]}..., got {actual_digest[:12]}...).",
                )
            )

    for rel_path in sorted(lockable - set(entries.keys())):
        violations.append(
            Violation(
                rel_path,
                0,
                "SPEC_LOCK_UNTRACKED",
                "Frozen spec/gate file is missing from SPEC_LOCK.sha256 (Track-1 RFC required).",
            )
        )

    return violations


def parse_active_assumptions(ledger_path: Path) -> Set[str]:
    """Extract all ACTIVE ASM-NNN IDs from TRUST_LEDGER.md."""
    if not ledger_path.is_file():
        raise FileNotFoundError(f"Trust ledger not found: {ledger_path}")

    active: Set[str] = set()
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        m = LEDGER_ROW_RE.match(line.strip())
        if m and m.group(2) == "ACTIVE":
            active.add(m.group(1))
    return active


def strip_line_comment(line: str, is_shell: bool = False, is_antt: bool = False) -> str:
    """Remove trailing line comment for keyword detection (best-effort)."""
    if is_shell:
        marker = "#"
    elif is_antt:
        marker = "--"
    else:
        marker = "//"
    idx = line.find(marker)
    return line if idx == -1 else line[:idx]


def is_scannable_file(path: Path) -> bool:
    if path.name in BUILD_FILENAMES:
        return True
    return path.suffix in CODE_EXTENSIONS or path.suffix in BUILD_EXTENSIONS


def iter_project_files(root: Path, include_upstream: bool = False) -> Iterable[Path]:
    """Yield scannable files under RattleX-governed roots in O(RattleX files) time."""
    skip_top = SKIP_DIRS if include_upstream else (SKIP_DIRS | UPSTREAM_ROOT_DIRS)
    for entry in sorted(root.iterdir()):
        if entry.name in skip_top:
            continue
        if entry.is_file():
            if is_scannable_file(entry):
                yield entry
            continue
        if not entry.is_dir():
            continue
        for path in sorted(entry.rglob("*")):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(root).parts
            if any(part in SKIP_DIRS for part in rel_parts[:-1]):
                continue
            if is_scannable_file(path):
                yield path


def scan_file(
    path: Path,
    root: Path,
    active_ids: Set[str],
    strict_tier2: bool = False,
) -> tuple[List[Violation], int]:
    """Scan a single file; return (violations, asm005_count)."""
    violations: List[Violation] = []
    asm005_count = 0
    rel = path.relative_to(root).as_posix()
    is_build = path.name in BUILD_FILENAMES or path.suffix in BUILD_EXTENSIONS
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    for idx, raw_line in enumerate(lines, start=1):
        prev_line = lines[idx - 2] if idx >= 2 else ""
        context = f"{prev_line}\n{raw_line}"

        # 1. Validate every ASSUME_ID(...) / ASSUME_TODO(...) reference
        tags_in_line = ASSUME_TAG_RE.findall(raw_line)
        for asm_id in tags_in_line:
            if asm_id not in active_ids:
                violations.append(
                    Violation(
                        rel,
                        idx,
                        "UNREGISTERED_ASSUMPTION",
                        f"Assumption ID `{asm_id}` is not ACTIVE in TRUST_LEDGER.md.",
                    )
                )
            if asm_id == "ASM-005":
                asm005_count += 1
                if strict_tier2:
                    violations.append(
                        Violation(
                            rel,
                            idx,
                            "TIER2_DEBT_FORBIDDEN",
                            "Temporary Tier 0 debt `ASM-005` is forbidden under --strict-tier2.",
                        )
                    )

        has_valid_tag = any(t in active_ids for t in ASSUME_TAG_RE.findall(context))

        # 2. Check `--unproved` or Bazel `proved = False` in any scannable file
        if UNPROVED_FLAG_RE.search(raw_line) or (
            is_build and BAZEL_UNPROVED_RE.search(strip_line_comment(raw_line, is_shell=True))
        ):
            if strict_tier2 or not has_valid_tag:
                violations.append(
                    Violation(
                        rel,
                        idx,
                        "UNPROVED_FLAG",
                        "`--unproved` / `proved = False` is forbidden unless strictly annotated with a registered ASSUME_ID (and never allowed in Tier 2).",
                    )
                )

        if is_build:
            continue

        is_antt = path.suffix == ".antt"
        code_only = strip_line_comment(raw_line, is_shell=False, is_antt=is_antt)

        # 3. Disallow bare `sorry` / `admit` and AnTT `?hole` / `{! ... !}` placeholders
        if FORBIDDEN_PLACEHOLDER_RE.search(code_only) or (
            is_antt and ANTT_HOLE_RE.search(code_only)
        ):
            violations.append(
                Violation(
                    rel,
                    idx,
                    "PROOF_PLACEHOLDER",
                    "Unfinished proof placeholder (`sorry` / `admit` / AnTT `?hole` / `{! !}`) is not allowed.",
                )
            )

        # 4. Require adjacent registered ASSUME_ID for any `axiom` / `assume`
        if AXIOM_OR_ASSUME_RE.search(code_only) and not has_valid_tag:
            violations.append(
                Violation(
                    rel,
                    idx,
                    "UNANNOTATED_AXIOM",
                    "`axiom`/`assume` must reference an ACTIVE ASSUME_ID(ASM-NNN) from TRUST_LEDGER.md.",
                )
            )

    return violations, asm005_count


def detect_protected_changes(changed_files: List[str]) -> List[str]:
    flagged: List[str] = []
    for raw in changed_files:
        norm = raw.strip().lstrip("./")
        if not norm:
            continue
        if (
            norm.endswith(".spec")
            or norm.endswith("/NorthStar.antt")
            or norm == "NorthStar.antt"
            or any(
                norm == prefix or norm.startswith(prefix)
                for prefix in PROTECTED_PREFIXES
            )
        ):
            flagged.append(norm)
    return flagged


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="RattleX Proof-Gate assumption and frozen-spec integrity scanner."
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path("TRUST_LEDGER.md"),
        help="Path to TRUST_LEDGER.md",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root directory to scan",
    )
    parser.add_argument(
        "--spec-lock",
        type=Path,
        default=None,
        help="Optional path to SPEC_LOCK.sha256 to verify frozen spec/gate integrity",
    )
    parser.add_argument(
        "--update-spec-lock",
        type=Path,
        default=None,
        help="Regenerate SPEC_LOCK.sha256 at the given path (Track-1 RFC maintainers only)",
    )
    parser.add_argument(
        "--strict-tier2",
        action="store_true",
        help="Fail on any ASM-005 temporary Tier 0 debt or --unproved usage",
    )
    parser.add_argument(
        "--include-upstream",
        action="store_true",
        help="Also scan upstream rattle/, antt/, and x86-model/ trees (slow on 59k files)",
    )
    parser.add_argument(
        "--changed-files",
        nargs="*",
        default=[],
        help="Optional list of changed paths to check whether Track-1 Spec RFC review is required",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()

    if args.update_spec_lock is not None:
        lock_out = (
            args.update_spec_lock
            if args.update_spec_lock.is_absolute()
            else (root / args.update_spec_lock)
        )
        locked_files = write_spec_lock(root, lock_out)
        print(
            f"[UPDATED] Wrote {len(locked_files)} SHA-256 entries to {lock_out.relative_to(root)}"
        )
        for rel in locked_files:
            print(f"  - {rel}")
        return 0

    ledger = args.ledger if args.ledger.is_absolute() else (root / args.ledger)

    try:
        active_ids = parse_active_assumptions(ledger)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    if not active_ids:
        print(
            f"[ERROR] No ACTIVE ASM-NNN entries parsed from {ledger}",
            file=sys.stderr,
        )
        return 2

    all_violations: List[Violation] = []
    total_files = 0
    total_asm005 = 0

    if args.spec_lock is not None:
        lock_path = (
            args.spec_lock
            if args.spec_lock.is_absolute()
            else (root / args.spec_lock)
        )
        all_violations.extend(verify_spec_lock(root, lock_path))

    for file_path in iter_project_files(root, include_upstream=args.include_upstream):
        total_files += 1
        file_violations, file_asm005 = scan_file(
            file_path, root, active_ids, strict_tier2=args.strict_tier2
        )
        all_violations.extend(file_violations)
        total_asm005 += file_asm005

    protected_hits = detect_protected_changes(args.changed_files)

    print("RattleX Proof-Gate Scanner")
    print(f"  Active assumptions in ledger   : {sorted(active_ids)}")
    print(f"  Code/spec files scanned        : {total_files}")
    print(f"  Temporary Tier-0 debt (ASM-005): {total_asm005}")
    if args.spec_lock is not None:
        print(f"  Frozen Spec Lock checked       : {args.spec_lock}")

    if protected_hits:
        print("  Track-1 Spec RFC Review        : REQUIRED")
        for hit in protected_hits:
            print(f"    - protected path modified: {hit}")
    elif args.changed_files:
        print("  Track-1 Spec RFC Review        : not required (Track-2 Proof/Impl PR)")

    if all_violations:
        print(
            f"\n[FAIL] Found {len(all_violations)} proof-gate violation(s):",
            file=sys.stderr,
        )
        for v in all_violations:
            print(f"  {v.path}:{v.line} [{v.code}] {v.message}", file=sys.stderr)
        return 1

    print("\n[PASS] Proof-gate scan succeeded with 0 violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
