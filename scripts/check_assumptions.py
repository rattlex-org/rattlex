#!/usr/bin/env python3
"""
RattleX Proof-Gate Assumption & Frozen-Spec Integrity Scanner (P0-02).

Enforces core Phase 0 mechanical CI guardrails:
1. Parses ACTIVE assumption IDs (ASM-NNN) AND their allowed path scopes from TRUST_LEDGER.md.
2. Scans code, proof, spec, and build files for:
   - Unregistered ASSUME_ID(ASM-XXX) or ASSUME_TODO(ASM-XXX) references.
   - Out-of-scope ASSUME_ID(ASM-NNN) references outside the paths registered in TRUST_LEDGER.md.
   - Bare `sorry` / `admit` / AnTT `?hole` / `{! !}` placeholders in proof/code files.
   - Bare `axiom` / `assume` declarations lacking an adjacent in-scope registered ASSUME_ID(ASM-NNN).
   - `--unproved` (including backslash-continued shell lines) and Bazel `proved = False`
     (strictly forbidden under `--strict-tier2`, and never authorized by permanent `ASM-001..ASM-004`).
   - Bazel `unproved = [...]`, which leaves modules out of a theorem (the same rule).
   - Forbidden `.cargo/config*` overrides anywhere in the repository (blocks Cargo `rustc-wrapper`
     CI hijack / Gate 2 forgery).
   - Committed files that hide code from this scan or change what a tool runs: symbolic links,
     compiled Python, build output, and settings of AI tools.
   - Committed proofs and Rattle code where no gate checks them (RFC-0003 and RFC-0005).
   - Active temporary debt (`ASM-005`) when running in `--strict-tier2` mode.
3. Cryptographic Spec Hash Lock (`--spec-lock SPEC_LOCK.sha256`):
   - Verifies every frozen `.spec`, `NorthStar.antt`, `verify_task.sh`, `CONTEXT.md`,
     `antt-project.json`, pending goal (all of `goal/` but `Proof.antt`), claim and test of a proved program,
     ledger, governance file, AI instruction file, Gate 1–4 test, and everything in `.github/`, `scripts/`, `skills/` and
     `rattle/bootstrap/recheck/` against its SHA-256 digest (blocks 1-byte silent spec/gate tampering).
   - Rejects missing locked files and untracked lockable files (without nested `SKIP_DIRS` blind spots).
   - Supports Track-1 maintainer regeneration via `--update-spec-lock` (mutually exclusive with checks).
4. Default-Deny change review classification (`detect_protected_changes`):
   - Mirrors `.github/CODEOWNERS` (`* @rattlex-org/core-maintainers`) during Bootstrap / v0.x so no
     path can silently slip through as "unowned / zero-human auto-merge".
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Set, Tuple

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python3 -I` leaves it out
from check_contract_patterns import check_repository as check_contract_pattern_repository  # noqa: E402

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

# Top-level directories excluded from RattleX code/proof scanning
TOP_LEVEL_SKIP_DIRS = {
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

# Top-level build output, which the scan and SPEC_LOCK skip, so nothing in it may be committed
OUTPUT_DIRS = {
    "target",
    "build",
    "dist",
    "node_modules",
    ".venv",
    "venv",
}

# Settings of AI tools. Some make the tool run commands on the machine of whoever opens the repository.
AGENT_SETTINGS = {
    ".claude",
    ".codex",
    ".cursor",
    ".cursorrules",
    ".clinerules",
    ".gemini",
    ".windsurf",
    ".windsurfrules",
    "AGENTS.override.md",
    "CLAUDE.local.md",
}

# Instructions that AI agents read, in whatever directory they are
AGENT_INSTRUCTIONS = {"AGENTS.md", "CLAUDE.md", "GEMINI.md"}

# Only VCS / Python bytecode cache directories are skipped recursively inside subtrees.
# Never skip nested `docs/`, `build/`, `scripts/`, etc. (blocks intermediate-dir evasion).
RECURSIVE_SKIP_DIRS = {
    ".git",
    "__pycache__",
}

# Upstream snapshot roots excluded from default fast RattleX scanning
# (override with --include-upstream for full upstream audit)
UPSTREAM_ROOT_DIRS = {
    "rattle",
    "antt",
    "x86-model",
}

# Proofs, and code that needs a proof. Upstream's own are for its own tests.
PROOF_SUFFIXES = (".antt", ".lean", ".rattle", ".rt")
# Where Gate 2 checks AnTT proofs. The records in `evidence/` aren't checked: each says how to do it.
# A gate that checks proofs elsewhere adds its place here.
PROOF_PLACES_RE = re.compile(
    r"verified_libs/rattlex_core/src/.+\.antt"
    r"|tasks/[^/]+/[^/]+/goal/src/(?:Goal|Lib|Proof)\.antt"
    r"|docs/audit_logs/evidence/.+"
)
# A program that Gate 4 proves is a folder with a `src/main.rt`, and it has its code and proofs here.
PROGRAM_ROOT_RE = re.compile(r"verified_libs/([^/]+)/src/main\.rt")
PROGRAM_PLACES_RE = re.compile(r"verified_libs/([^/]+)/(?:src/.+\.rt|(?:specs|proofs)/.+\.antt)")

# Directories locked whole in SPEC_LOCK.sha256, so that a new file in one needs a Track-1 change too
LOCKED_DIRS = {
    ".github",
    "scripts",
    "skills",
}

# The one folder of an upstream root that is locked whole. It holds the claims that both kernels hold a program to
RECHECK = ("rattle", "bootstrap", "recheck")

# Code of the standard library that no theorem covers, besides that in files and folders named `unproved`. The first two
# have a module of that name. The third declares functions for each program to define, with contracts that cite the rest.
UNPROVED_CODE = (
    "rattle/library/core/src/any/outline.rt",
    "rattle/library/core/src/object.rt",
    "rattle/library/global/src/lib.rt",
    "rattle/library/global/specs/Allows.antt",
    "rattle/library/global/specs/Held.antt",
    "rattle/library/global/specs/Lib.antt",
)

# Other files locked in SPEC_LOCK.sha256: governance, licenses, proof projects and Gate 3 suites
CORE_LOCKED_FILES = (
    "GOVERNANCE.md",
    "GOVERNANCE.zh-CN.md",
    "GOALS.lock",
    "LICENSE",
    "MAINTAINERS.md",
    "NORTH_STAR.md",
    "NOTICE",
    "SECURITY.md",
    "THEOREM_SIGNATURES.lock",
    "TRUST_LEDGER.md",
    "models/diff_fuzz/test_numa_kernel_diff.c",
    "prototypes/ffi_guard_python_demo/test_adversarial_ffi.py",
    "runtime/LLVM-EXCEPTION.txt",
    "runtime/arena_heap/bench/vma_128gib_stress.c",
    "runtime/arena_heap/tests/test_bitmap64.c",
    "runtime/ffi_guard/test_slice_guard.c",
    "verified_libs/quant_kernels/test_quant_vnni_diff.c",
    "verified_libs/rattlex_core/antt-project.json",
    "verified_libs/safetensors/test_safetensors_mmap.c",
    "verified_libs/safetensors/test_safetensors_parser.py",
)

# High-sensitivity Track-1 RFC prefixes (informational classification on top of Default-Deny).
CORE_TCB_PREFIXES = (
    "AGENTS.md",
    "CLAUDE.md",
    "skills/",
    "NORTH_STAR.md",
    "TRUST_LEDGER.md",
    "GOVERNANCE.md",
    "GOVERNANCE.zh-CN.md",
    "MAINTAINERS.md",
    "SECURITY.md",
    "SPEC_LOCK.sha256",
    "THEOREM_SIGNATURES.lock",
    "GOALS.lock",
    "LICENSE",
    "NOTICE",
    "runtime/LLVM-EXCEPTION.txt",
    "rfcs/",
    ".github/",
    ".cargo/",
    "scripts/",
    "models/",
    "tasks/",
    "antt/",
    "rattle/",
    "x86-model/",
    "verified_libs/rattlex_core/antt-project.json",
    "runtime/arena_heap/bench/",
    "runtime/arena_heap/tests/test_bitmap64.c",
    "runtime/ffi_guard/test_slice_guard.c",
    "prototypes/ffi_guard_python_demo/test_adversarial_ffi.py",
    "verified_libs/safetensors/test_safetensors_mmap.c",
    "verified_libs/safetensors/test_safetensors_parser.py",
    "verified_libs/quant_kernels/test_quant_vnni_diff.c",
)

LEDGER_ROW_RE = re.compile(
    r"^\|\s*`(ASM-\d{3,})`\s*\|\s*`(ACTIVE|RETIRED|DEPRECATED)`\s*\|\s*([^|]+)\|"
)
BACKTICK_TOKEN_RE = re.compile(r"`([^`]+)`")
ASSUME_TAG_RE = re.compile(r"\b(?:ASSUME_ID|ASSUME_TODO)\(\s*(ASM-\d{3,})\s*\)")
FORBIDDEN_PLACEHOLDER_RE = re.compile(r"\b(?:sorry|admit)\b")
ANTT_HOLE_RE = re.compile(r"(?:^|[\s(\[{=:,])(\?[A-Za-z_][A-Za-z0-9_-]*|\{\!|\!\})")
# `proved` with anything but a plain `True`, or any list of unproved modules or tests
BAZEL_UNPROVED_RE = re.compile(
    r"""\bproved\b["']?\s*[=:](?!=)(?!\s*True\s*(?:[,)}]|$))|\bunproved(?:_tests)?\b["']?\s*[=:](?!=)"""
)
AXIOM_OR_ASSUME_RE = re.compile(r"\b(?:axiom|assume)\b")
UNPROVED_FLAG_RE = re.compile(r"--unproved\b")
LOCK_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s{2}(.+)$")
# What can end a string or a block comment, for each marker of a line comment. See strip_line_comment.
EDGE_RES = {
    "#": re.compile(r"""["']"""),
    "--": re.compile(r"""["»]|\{-|-\}|/-|-/"""),
    "//": re.compile(r"""["]|/\*|\*/"""),
}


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


def is_goal_answer(parts: Tuple[str, ...]) -> bool:
    """Whether this is `tasks/<node>/<task>/goal/src/Proof.antt`, the one file of a goal that a contributor writes."""
    return len(parts) == 6 and parts[0] == "tasks" and parts[3:] == ("goal", "src", "Proof.antt")


def is_program_claim(parts: Tuple[str, ...]) -> bool:
    """Whether this says what a program of `verified_libs/` claims, or tests it. Its code and proofs are free to change."""
    return (
        len(parts) >= 4 and parts[0] == "verified_libs" and parts[2] == "specs"
        or len(parts) == 4 and parts[0] == "verified_libs" and parts[2:] == ("proofs", "Guarantee.antt")
        or len(parts) == 3 and parts[0] == "verified_libs" and parts[2] == "test_program.py"
    )


def is_unproved_code(parts: Tuple[str, ...]) -> bool:
    """Whether this is library code that no theorem covers, although other proofs may rest on its contracts."""
    if parts[:2] != ("rattle", "library") or parts[2] == "third_party":  # The crates have links to that folder
        return False
    return "unproved" in parts[:-1] or parts[-1] == "unproved.rt" or "/".join(parts) in UNPROVED_CODE


def is_lockable(parts: Tuple[str, ...]) -> bool:
    """Whether SPEC_LOCK governs the file with these path components, whatever it holds."""
    name = parts[-1]
    if name in AGENT_INSTRUCTIONS:
        return True
    if parts[0] in UPSTREAM_ROOT_DIRS:
        return parts[:3] == RECHECK or is_unproved_code(parts)
    return (
        parts[0] in LOCKED_DIRS
        or name.endswith(".spec")
        or name in ("NorthStar.antt", "verify_task.sh")
        or (parts[0] == "tasks" and name == "CONTEXT.md")
        or (parts[0] == "tasks" and "goal" in parts[:-1] and not is_goal_answer(parts))
        or is_program_claim(parts)
        or "/".join(parts) in CORE_LOCKED_FILES
    )


def collect_lockable_files(root: Path) -> List[str]:
    """Return sorted repo-relative POSIX paths of all files governed by SPEC_LOCK."""
    locked: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath).relative_to(root).parts
        skipped = RECURSIVE_SKIP_DIRS if base else RECURSIVE_SKIP_DIRS | OUTPUT_DIRS
        dirnames[:] = [name for name in dirnames if name not in skipped]
        locked.extend(
            "/".join(base + (name,)) for name in filenames if is_lockable(base + (name,))
        )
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


def check_forbidden_cargo_configs(root: Path) -> List[Violation]:
    """
    Reject ANY entry named `.cargo` (directory, regular file, OR symlink) anywhere in the repo.

    Blocks both direct `.cargo/config.toml` and symlink-based `.cargo -> some_dir` Cargo overrides
    that bypass non-dereferencing `find`/`rglob` scans while still being honored by Cargo.
    """
    violations: List[Violation] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        if ".git" in dirnames:
            dirnames.remove(".git")
        base = Path(dirpath)
        for name in sorted(dirnames) + sorted(filenames):
            if name == ".cargo":
                target = base / name
                rel = target.relative_to(root).as_posix()
                kind = "symlink" if target.is_symlink() else ("directory" if target.is_dir() else "file")
                violations.append(
                    Violation(
                        rel,
                        0,
                        "FORBIDDEN_CARGO_CONFIG",
                        f"Repository-local `.cargo` {kind} is forbidden (prevents rustc-wrapper Gate 2 hijack / RCE).",
                    )
                )
        # Do not descend into any `.cargo` directory after flagging it
        if ".cargo" in dirnames:
            dirnames.remove(".cargo")
    return violations


def list_committed_files(root: Path) -> List[Tuple[str, str]]:
    """The (mode, path) of each file that git tracks in `root`, or nothing outside a repository."""
    if not (root / ".git").exists():
        return []
    proc = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--stage", "-z"], stdout=subprocess.PIPE, check=True
    )
    files: List[Tuple[str, str]] = []
    for entry in proc.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            files.append((meta.split(" ")[0], path))
    return files


def check_committed_files(files: List[Tuple[str, str]]) -> List[Violation]:
    """
    Reject committed files that this scan can't see through, that change what a tool runs, or that look
    like a proof where no gate checks them.

    Only what is committed counts: a contributor's own `target/`, `__pycache__/` or `.claude/` is fine.
    """
    violations: List[Violation] = []
    programs = {found[1] for _, path in files if (found := PROGRAM_ROOT_RE.fullmatch(path))}
    for mode, path in files:
        parts = path.split("/")
        of_program = PROGRAM_PLACES_RE.fullmatch(path)
        if not AGENT_SETTINGS.isdisjoint(parts):
            code, why = "COMMITTED_AGENT_SETTINGS", "settings of an AI tool can run commands for whoever opens the repository"
        elif "__pycache__" in parts or path.endswith((".pyc", ".pyo")):
            code, why = "COMMITTED_BUILD_OUTPUT", "Python can run compiled code in place of the source that was reviewed"
        elif parts[0] in OUTPUT_DIRS and len(parts) > 1:
            code, why = "COMMITTED_BUILD_OUTPUT", "this directory is for build output, and no gate reads it"
        elif mode not in ("100644", "100755") and parts[0] not in UPSTREAM_ROOT_DIRS:
            code, why = "COMMITTED_LINK", "a symbolic link or submodule can hide code from this scan"
        elif (
            path.lower().endswith(PROOF_SUFFIXES)
            and parts[0] not in UPSTREAM_ROOT_DIRS
            and not PROOF_PLACES_RE.fullmatch(path)
            and not (of_program and of_program[1] in programs)
        ):
            code, why = "UNCHECKED_PROOF", (
                "no gate checks a proof or Rattle code here, so it would pass whatever it says. "
                "docs/DEVELOPING.md, section 7, says where proofs go"
            )
        else:
            continue
        violations.append(Violation(path, 0, code, f"This may not be committed: {why}."))
    return violations


def parse_active_assumption_scopes(ledger_path: Path) -> Dict[str, List[str]]:
    """
    Extract all ACTIVE ASM-NNN IDs and their path scope prefixes from TRUST_LEDGER.md.

    Backticked tokens in the 3rd table column (`适用范围`) that look like repo paths
    (contain `/` or a file extension) restrict where that `ASM-NNN` may be cited.
    An empty scope list means no path restriction was declared in the ledger row.
    """
    if not ledger_path.is_file():
        raise FileNotFoundError(f"Trust ledger not found: {ledger_path}")

    scopes: Dict[str, List[str]] = {}
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        m = LEDGER_ROW_RE.match(line.strip())
        if m and m.group(2) == "ACTIVE":
            asm_id = m.group(1)
            scope_cell = m.group(3)
            path_tokens = [
                normalize_repo_path(tok)
                for tok in BACKTICK_TOKEN_RE.findall(scope_cell)
                if "/" in tok or "." in tok
            ]
            scopes[asm_id] = [t for t in path_tokens if t]
    return scopes


def parse_active_assumptions(ledger_path: Path) -> Set[str]:
    """Extract all ACTIVE ASM-NNN IDs from TRUST_LEDGER.md."""
    return set(parse_active_assumption_scopes(ledger_path).keys())


def is_assumption_in_scope(
    rel_path: str, asm_id: str, scopes: Dict[str, List[str]] | None
) -> bool:
    """Return True if `rel_path` falls within the allowed path scopes of `asm_id`."""
    if scopes is None:
        return True
    allowed = scopes.get(asm_id, [])
    if not allowed:
        return True
    norm = normalize_repo_path(rel_path)
    return any(
        norm == prefix or (prefix.endswith("/") and norm.startswith(prefix))
        for prefix in allowed
    )


def line_comment_marker(path: Path) -> str:
    """What begins a line comment in this file."""
    if path.name in BUILD_FILENAMES or path.suffix in BUILD_EXTENSIONS:
        return "#"
    return "--" if path.suffix in (".antt", ".lean") else "//"


def strip_line_comment(line: str, marker: str) -> str:
    """
    Remove the line comment that ends this line, if it surely is one.

    One line can't show whether it begins inside a block comment or a string, where `marker` means
    nothing: in `{- -- -} axiom`, the axiom is real. But code can only follow on the same line once
    that comment or string ends. So a comment stays if it holds anything that could end one, and the
    words in it count as code. So do those after a marker that may be inside a word: `x--y` is a name
    in AnTT.
    """
    quote: str | None = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote is not None:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch == '"' or (ch == "'" and marker == "#"):
            quote = ch
        elif line.startswith(marker, i) and (i == 0 or line[i - 1].isspace() or line[i - 1] in "(){},;"):
            return line if EDGE_RES[marker].search(line, i) else line[:i]
        i += 1
    return line


def logical_build_lines(lines: List[str]) -> List[Tuple[int, str]]:
    """Join backslash-continued build/shell lines, returning (start_line_no, joined_text)."""
    result: List[Tuple[int, str]] = []
    buf = ""
    start_ln = 1
    for idx, raw in enumerate(lines, start=1):
        stripped_r = raw.rstrip("\r\n")
        if not buf:
            start_ln = idx
        if stripped_r.endswith("\\") and not stripped_r.endswith("\\\\"):
            buf += stripped_r[:-1]
        else:
            buf += stripped_r
            result.append((start_ln, buf))
            buf = ""
    if buf:
        result.append((start_ln, buf))
    return result


def is_scannable_file(path: Path) -> bool:
    if path.name in BUILD_FILENAMES:
        return True
    return path.suffix in CODE_EXTENSIONS or path.suffix in BUILD_EXTENSIONS


def iter_project_files(root: Path, include_upstream: bool = False) -> Iterable[Path]:
    """Yield scannable files under RattleX-governed roots without nested SKIP_DIRS blind spots."""
    skip_top = (
        TOP_LEVEL_SKIP_DIRS
        if include_upstream
        else (TOP_LEVEL_SKIP_DIRS | UPSTREAM_ROOT_DIRS)
    )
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
            if any(part in RECURSIVE_SKIP_DIRS for part in rel_parts[:-1]):
                continue
            if is_scannable_file(path):
                yield path


def scan_file(
    path: Path,
    root: Path,
    active_ids: Set[str] | Dict[str, List[str]],
    strict_tier2: bool = False,
) -> tuple[List[Violation], int]:
    """Scan a single file; return (violations, asm005_count)."""
    if isinstance(active_ids, dict):
        scopes: Dict[str, List[str]] | None = active_ids
        active_set = set(active_ids.keys())
    else:
        scopes = None
        active_set = set(active_ids)

    violations: List[Violation] = []
    asm005_count = 0
    rel = path.relative_to(root).as_posix()
    marker = line_comment_marker(path)
    is_build = marker == "#"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    if is_build:
        for start_ln, logical in logical_build_lines(lines):
            prev_line = lines[start_ln - 2] if start_ln >= 2 else ""
            context = f"{prev_line}\n{logical}"
            tags_in_ctx = ASSUME_TAG_RE.findall(context)
            has_asm005 = "ASM-005" in tags_in_ctx and "ASM-005" in active_set and is_assumption_in_scope(
                rel, "ASM-005", scopes
            )
            code_part = strip_line_comment(logical, marker)
            if UNPROVED_FLAG_RE.search(logical) or BAZEL_UNPROVED_RE.search(code_part):
                if strict_tier2 or not has_asm005:
                    violations.append(
                        Violation(
                            rel,
                            start_ln,
                            "UNPROVED_FLAG",
                            "`--unproved`, `proved = False` and `unproved = [...]` are forbidden under --strict-tier2 "
                            "and may never be authorized by permanent assumptions (only in-scope ASM-005 in Tier 0).",
                        )
                    )

    for idx, raw_line in enumerate(lines, start=1):
        prev_line = lines[idx - 2] if idx >= 2 else ""
        context = f"{prev_line}\n{raw_line}"

        # 1. Validate every ASSUME_ID(...) / ASSUME_TODO(...) reference (active + in-scope)
        tags_in_line = ASSUME_TAG_RE.findall(raw_line)
        for asm_id in tags_in_line:
            if asm_id not in active_set:
                violations.append(
                    Violation(
                        rel,
                        idx,
                        "UNREGISTERED_ASSUMPTION",
                        f"Assumption ID `{asm_id}` is not ACTIVE in TRUST_LEDGER.md.",
                    )
                )
            elif not is_assumption_in_scope(rel, asm_id, scopes):
                violations.append(
                    Violation(
                        rel,
                        idx,
                        "ASSUMPTION_OUT_OF_SCOPE",
                        f"Assumption ID `{asm_id}` is not scoped for `{rel}` in TRUST_LEDGER.md.",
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

        if is_build:
            continue

        ctx_tags = ASSUME_TAG_RE.findall(context)
        has_valid_in_scope_tag = any(
            t in active_set and is_assumption_in_scope(rel, t, scopes)
            for t in ctx_tags
        )
        has_asm005_tag = (
            "ASM-005" in ctx_tags
            and "ASM-005" in active_set
            and is_assumption_in_scope(rel, "ASM-005", scopes)
        )

        # 2. Check `--unproved` in non-build code/spec files
        if UNPROVED_FLAG_RE.search(raw_line):
            if strict_tier2 or not has_asm005_tag:
                violations.append(
                    Violation(
                        rel,
                        idx,
                        "UNPROVED_FLAG",
                        "`--unproved` is forbidden under --strict-tier2 and may only be annotated with in-scope ASM-005 in Tier 0.",
                    )
                )

        is_antt = path.suffix == ".antt"
        code_only = strip_line_comment(raw_line, marker)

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

        # 4. Require adjacent registered + in-scope ASSUME_ID for any `axiom` / `assume`
        if AXIOM_OR_ASSUME_RE.search(code_only) and not has_valid_in_scope_tag:
            violations.append(
                Violation(
                    rel,
                    idx,
                    "UNANNOTATED_AXIOM",
                    "`axiom`/`assume` must reference an ACTIVE, in-scope ASSUME_ID(ASM-NNN) from TRUST_LEDGER.md.",
                )
            )

    return violations, asm005_count


def normalize_repo_path(raw: str) -> str:
    """Strip whitespace and leading `./` segments WITHOUT stripping leading dotfiles like `.github/`."""
    norm = raw.strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def is_core_tcb_path(norm: str) -> bool:
    """Return True if a normalized path touches high-sensitivity Spec/TCB/CI/AI-instruction surfaces."""
    if is_goal_answer(tuple(norm.split("/"))):
        return False
    return (
        norm.endswith(".spec")
        or norm.endswith("/NorthStar.antt")
        or norm == "NorthStar.antt"
        or norm.endswith("/verify_task.sh")
        or norm == "verify_task.sh"
        or norm.endswith("/CLAUDE.md")
        or norm.endswith("/AGENTS.md")
        or norm.endswith("/GEMINI.md")
        or norm == "GEMINI.md"
        or "/.cargo/" in f"/{norm}"
        or is_program_claim(tuple(norm.split("/")))
        or any(
            norm == prefix or (prefix.endswith("/") and norm.startswith(prefix))
            for prefix in CORE_TCB_PREFIXES
        )
    )


def detect_protected_changes(changed_files: List[str]) -> List[str]:
    """
    Default-Deny protected path detector (mirrors `.github/CODEOWNERS` `* @rattlex-org/core-maintainers`).

    Every non-empty changed file requires maintainer review during the Bootstrap / v0.x phase,
    preventing blocklist drift and zero-human auto-merge escapes.
    """
    flagged: List[str] = []
    for raw in changed_files:
        norm = normalize_repo_path(raw)
        if norm:
            flagged.append(norm)
    return flagged


def read_nul_changed_files(raw_bytes: bytes) -> List[str]:
    """Parse NUL-delimited paths (from `git diff -z --name-only`) safely with zero option injection."""
    return [
        chunk.decode("utf-8", errors="surrogateescape")
        for chunk in raw_bytes.split(b"\0")
        if chunk
    ]


def compare_spec_lock_with_base(
    root: Path, lock_path: Path, base_ref: str
) -> Tuple[bool, List[str]]:
    """
    Compare current SPEC_LOCK.sha256 against `base_ref:SPEC_LOCK.sha256`.
    Returns (changed, human_readable_diff_summary).
    """
    rel = lock_path.resolve().relative_to(root).as_posix()
    proc = subprocess.run(
        ["git", "-C", str(root), "show", f"{base_ref}:{rel}"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return False, [f"(could not read {base_ref}:{rel} for base comparison)"]

    base_entries: Dict[str, str] = {}
    for raw in proc.stdout.splitlines():
        m = LOCK_LINE_RE.match(raw)
        if m:
            base_entries[m.group(2).strip()] = m.group(1).lower()

    head_entries, _ = parse_spec_lock(lock_path)
    if base_entries == head_entries:
        return False, []

    notes: List[str] = []
    all_keys = sorted(set(base_entries) | set(head_entries))
    for k in all_keys:
        if k not in base_entries:
            notes.append(f"+ added locked entry: {k}")
        elif k not in head_entries:
            notes.append(f"- removed locked entry: {k}")
        elif base_entries[k] != head_entries[k]:
            notes.append(f"~ updated hash for: {k}")
    return True, notes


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
        "--base-ref",
        type=str,
        default=None,
        help="Optional git ref (e.g. origin/main) to report Track-1 SPEC_LOCK changes against base",
    )
    parser.add_argument(
        "--update-spec-lock",
        type=Path,
        default=None,
        help="Regenerate SPEC_LOCK.sha256 at the given path (Track-1 RFC maintainers only; mutually exclusive with verification flags)",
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
        help="Optional list of changed paths (prefer --changed-files-nul in CI to avoid arg injection)",
    )
    parser.add_argument(
        "--changed-files-nul",
        action="store_true",
        help="Read NUL-delimited changed file paths from stdin (`git diff -z --name-only`)",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()

    if args.update_spec_lock is not None:
        if (
            args.spec_lock is not None
            or args.changed_files
            or args.changed_files_nul
            or args.strict_tier2
            or args.base_ref is not None
        ):
            print(
                "[ERROR] --update-spec-lock cannot be combined with verification flags "
                "(--spec-lock / --changed-files / --changed-files-nul / --strict-tier2 / --base-ref).",
                file=sys.stderr,
            )
            return 2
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

    changed_files = list(args.changed_files)
    if args.changed_files_nul:
        changed_files.extend(read_nul_changed_files(sys.stdin.buffer.read()))

    ledger = args.ledger if args.ledger.is_absolute() else (root / args.ledger)

    try:
        active_scopes = parse_active_assumption_scopes(ledger)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    if not active_scopes:
        print(
            f"[ERROR] No ACTIVE ASM-NNN entries parsed from {ledger}",
            file=sys.stderr,
        )
        return 2

    all_violations: List[Violation] = []
    total_files = 0
    total_asm005 = 0
    lock_changed_vs_base = False
    lock_base_notes: List[str] = []

    all_violations.extend(check_forbidden_cargo_configs(root))
    all_violations.extend(check_committed_files(list_committed_files(root)))
    all_violations.extend(
        Violation(
            finding.path,
            finding.line,
            "MISLEADING_CONTRACT_PATTERN",
            f"Misleading pattern binder `{finding.word}` ({finding.reason}): {finding.context}",
        )
        for finding in check_contract_pattern_repository(root)
    )

    if args.spec_lock is not None:
        lock_path = (
            args.spec_lock
            if args.spec_lock.is_absolute()
            else (root / args.spec_lock)
        )
        all_violations.extend(verify_spec_lock(root, lock_path))
        if args.base_ref is not None and lock_path.is_file():
            lock_changed_vs_base, lock_base_notes = compare_spec_lock_with_base(
                root, lock_path, args.base_ref
            )

    for file_path in iter_project_files(root, include_upstream=args.include_upstream):
        total_files += 1
        file_violations, file_asm005 = scan_file(
            file_path, root, active_scopes, strict_tier2=args.strict_tier2
        )
        all_violations.extend(file_violations)
        total_asm005 += file_asm005

    protected_hits = detect_protected_changes(changed_files)
    tcb_hits = [p for p in protected_hits if is_core_tcb_path(p)]

    print("RattleX Proof-Gate Scanner")
    print(f"  Active assumptions in ledger   : {sorted(active_scopes.keys())}")
    print(f"  Code/spec files scanned        : {total_files}")
    print(f"  Temporary Tier-0 debt (ASM-005): {total_asm005}")
    print(f"  Strict Tier-2 mode             : {'ON' if args.strict_tier2 else 'OFF'}")
    if args.spec_lock is not None:
        print(f"  Frozen Spec Lock checked       : {args.spec_lock}")
    if lock_changed_vs_base:
        print(
            f"  [TRACK-1 LOCK DELTA] SPEC_LOCK.sha256 modified relative to {args.base_ref} "
            "(mandatory CODEOWNERS approval enforced by protect-main Ruleset):"
        )
        for note in lock_base_notes:
            print(f"    {note}")

    if protected_hits:
        print("  Maintainer Review (Default-Deny): REQUIRED")
        if tcb_hits:
            print(f"  Core TCB / Spec / CI paths hit  : {len(tcb_hits)}")
        for hit in protected_hits:
            tag = " [CORE-TCB/SPEC]" if is_core_tcb_path(hit) else ""
            print(f"    - protected path modified: {hit}{tag}")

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
