#!/usr/bin/env python3
"""
RattleX Gate 2 Anti-Hollowing & Unlisted-Theorem Signature Lock Verifier.

Closes BOTH specification-weakening and unlisted-trivial-theorem bypasses:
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
4. When `--src-dir` is supplied (default in Gate 2 CI), scans all `.antt` source modules in
   that library and REJECTS any unlisted top-level public theorem (including `pub <name>`,
   `sealed pub <name>`, `opaque pub <name>`, or proposition-typed `abbrev pub <name>` such as
   `x ≤ x`) that is not explicitly registered in `THEOREM_SIGNATURES.lock`.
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
from typing import Dict, List, Set, Tuple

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
ANTT_MODIFIER_WORDS = {
    "pub",
    "abbrev",
    "unfoldable",
    "sealed",
    "opaque",
    "private",
    "abstract",
    "inline",
}
ANTT_TYPE_DECL_KEYWORDS = {"record", "data", "mod"}
ANTT_PROP_SYMBOLS = ("≡", "≤", "<", "≢", "↔", "⊎")
BUILTIN_DATA_RETURN_HEADS = {"ℕ", "Bool", "Option", "Type"}
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_'-]*$")
FILE_ADMITTED_RE = re.compile(
    r"^(?P<file>[^\s:]+\.antt):\s+(?P<admitted>\d+)\s+declaration\(s\)\s+admitted"
    r"(?:,\s+(?P<rejected>\d+)\s+rejected)?"
    r"(?:,\s+(?P<holes>\d+)\s+with\s+holes)?"
)
LIB_ADMITTED_RE = re.compile(
    r":\s+library\s+`(?P<lib>[^`]+)`[^:]*:\s+(?P<modules>\d+)\s+module\(s\)"
    r"[^,]*,\s+(?P<admitted>\d+)\s+declaration\(s\)\s+admitted,\s+(?P<not_admitted>\d+)\s+not\b"
)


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
    module_declarations: Dict[str, int]
    total_admitted_declarations: int | None = None


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def strip_antt_comments(text: str) -> str:
    """Strip `--` line comments and nested `{- ... -}` block comments, preserving line structure."""
    out: List[str] = []
    i = 0
    n = len(text)
    block_depth = 0
    in_line_comment = False
    in_string = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out.append("\n")
            i += 1
            continue
        if block_depth > 0:
            if ch == "{" and nxt == "-":
                block_depth += 1
                i += 2
            elif ch == "-" and nxt == "}":
                block_depth -= 1
                i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
            continue
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "{" and nxt == "-":
            block_depth = 1
            i += 2
            continue
        if ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_final_return_type(sig_rhs: str) -> str:
    """Return the final codomain segment after the top-level `→` arrow."""
    depth = 0
    last_arrow = -1
    for idx, ch in enumerate(sig_rhs):
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth = max(0, depth - 1)
        elif ch == "→" and depth == 0:
            last_arrow = idx
    return sig_rhs[last_arrow + 1 :].strip() if last_arrow != -1 else sig_rhs.strip()


def _is_pure_value_return_type(
    sig_rhs: str, declared_types: Set[str], bound_type_vars: Set[str]
) -> bool:
    """
    Return True only if an `abbrev pub` signature returns a concrete data/record/Type value
    (never a proposition operator or an opaque type alias hiding a theorem like `x ≤ x`).
    """
    if any(sym in sig_rhs for sym in ANTT_PROP_SYMBOLS):
        return False
    codomain = _extract_final_return_type(sig_rhs)
    if not codomain:
        return False
    # Allow product of concrete data/type components (e.g. `Mem × NumaResult`)
    parts = [p.strip().lstrip("(").rstrip(")") for p in codomain.split("×")]
    allowed_heads = BUILTIN_DATA_RETURN_HEADS | declared_types | bound_type_vars
    for part in parts:
        tokens = part.split()
        if not tokens:
            return False
        head = tokens[0].lstrip("(").rstrip(")")
        if head not in allowed_heads:
            return False
    return True


def find_public_theorems_in_src(
    src_dir: Path, library_name: str = "rattlex_core"
) -> Tuple[Set[str], List[str]]:
    """
    Scan `<src_dir>/*.antt` for public theorem declarations (top-level AND nested `mod ... where`).

    Returns `(qualified_public_theorem_names, parse_errors)`.
    - Allows `pub mod <M>` inside `Lib.antt` and `pub record` / `pub data` type decls.
    - Skips indented record fields inside `record ... where` / `data ... where` blocks,
      while catching indented `pub` items inside `mod ... where` blocks.
    - Catches `unfoldable pub`, `sealed pub`, `opaque pub`, and alias-hidden `abbrev pub`
      whose codomain is not a concrete declared `record`/`data`/builtin type.
    """
    found: Set[str] = set()
    errors: List[str] = []
    if not src_dir.is_dir():
        return found, [f"source directory not found: {src_dir}"]

    for path in sorted(src_dir.rglob("*.antt")):
        rel = path.relative_to(src_dir)
        mod_parts = list(rel.with_suffix("").parts)
        is_root_lib = mod_parts == ["Lib"]
        cleaned = strip_antt_comments(path.read_text(encoding="utf-8"))
        lines = cleaned.splitlines()

        # Pass 1: collect concrete `record` / `data` type names declared in this module
        declared_types: Set[str] = set()
        for raw_ln in lines:
            stripped = raw_ln.strip()
            toks = stripped.split()
            k = 0
            while k < len(toks) and toks[k] in ANTT_MODIFIER_WORDS:
                k += 1
            if k + 1 < len(toks) and toks[k] in ("record", "data"):
                declared_types.add(toks[k + 1].split(":", 1)[0].split("{", 1)[0])

        # Pass 2: walk declarations tracking `record`/`data` block indentation vs `mod ... where`
        # Stack entries: (indent_level, block_kind, submod_name_or_none)
        block_stack: List[Tuple[int, str, str | None]] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if not stripped:
                i += 1
                continue
            indent = len(line) - len(line.lstrip(" \t"))

            # Pop blocks whose indentation we have exited
            while block_stack and indent <= block_stack[-1][0]:
                block_stack.pop()

            # Inside a `record` or `data` body, indented `pub field : T` lines are fields/constructors
            if block_stack and block_stack[-1][1] in ("record", "data"):
                i += 1
                continue

            tokens = stripped.split()
            mods: List[str] = []
            tok_idx = 0
            while tok_idx < len(tokens) and tokens[tok_idx] in ANTT_MODIFIER_WORDS:
                mods.append(tokens[tok_idx])
                tok_idx += 1

            # Track nested `mod Name ... where` blocks (with or without `pub`)
            if tok_idx < len(tokens) and tokens[tok_idx] == "mod":
                if "where" in tokens[tok_idx + 1 :]:
                    sub_name = (
                        tokens[tok_idx + 1].split("{", 1)[0]
                        if tok_idx + 1 < len(tokens)
                        else None
                    )
                    block_stack.append((indent, "mod", sub_name))
                elif "pub" in mods and not is_root_lib:
                    errors.append(
                        f"{rel.as_posix()}:{i + 1}: unexpected `pub mod` outside Lib.antt"
                    )
                i += 1
                continue

            if tok_idx < len(tokens) and tokens[tok_idx] in ("record", "data"):
                if "where" in tokens[tok_idx + 1 :]:
                    block_stack.append((indent, tokens[tok_idx], None))
                i += 1
                continue

            if "pub" not in mods:
                i += 1
                continue

            if tok_idx >= len(tokens):
                errors.append(f"{rel.as_posix()}:{i + 1}: bare `pub` modifier without declaration name")
                i += 1
                continue

            head = tokens[tok_idx]
            if is_root_lib:
                errors.append(
                    f"{rel.as_posix()}:{i + 1}: unexpected public item `{head}` in Lib.antt (only `pub mod` allowed)"
                )
                i += 1
                continue

            decl_name = head.split(":", 1)[0].split("{", 1)[0]
            if not IDENT_RE.match(decl_name):
                errors.append(
                    f"{rel.as_posix()}:{i + 1}: could not parse public declaration name from `{stripped}`"
                )
                i += 1
                continue

            sig_lines = [stripped]
            j = i + 1
            while j < len(lines):
                nxt_line = lines[j]
                if not nxt_line.strip():
                    break
                nxt_indent = len(nxt_line) - len(nxt_line.lstrip(" \t"))
                if nxt_indent <= indent:
                    break
                sig_lines.append(nxt_line.strip())
                j += 1
            full_sig = "\n".join(sig_lines)

            nested_mods = [m for _, kind, m in block_stack if kind == "mod" and m]
            qual_name = ".".join([library_name, *mod_parts, *nested_mods, decl_name])

            if "abbrev" in mods and "unfoldable" not in mods:
                colon_idx = full_sig.find(":")
                sig_rhs = full_sig[colon_idx + 1 :] if colon_idx != -1 else full_sig
                # Extract implicit type parameter names like `{A B : Type 0}` or `{View : Type ℓ}`
                bound_type_vars: Set[str] = set()
                for grp in re.findall(r"\{([^}]+):\s*Type\b", sig_rhs):
                    for tok in grp.split():
                        if IDENT_RE.match(tok):
                            bound_type_vars.add(tok)
                if not _is_pure_value_return_type(sig_rhs, declared_types, bound_type_vars):
                    found.add(qual_name)
            else:
                found.add(qual_name)

            i = j

    return found, errors


def parse_antt_check_log(
    log_text: str, library_name: str = "rattlex_core"
) -> Tuple[Dict[str, int], Tuple[int, int] | None, List[str]]:
    """
    Parse `antt check src` output for per-file admitted declaration counts and library summary.

    Returns `(per_file_admitted_by_basename, (modules, total_admitted) | None, errors)`.
    """
    per_file: Dict[str, int] = {}
    lib_summary: Tuple[int, int] | None = None
    errors: List[str] = []

    for raw in log_text.replace("\r\n", "\n").splitlines():
        line = raw.strip()
        if not line:
            continue
        fm = FILE_ADMITTED_RE.match(line)
        if fm:
            fname = Path(fm.group("file")).name
            admitted = int(fm.group("admitted"))
            rejected = int(fm.group("rejected") or "0")
            holes = int(fm.group("holes") or "0")
            if rejected != 0 or holes != 0:
                errors.append(
                    f"antt check reported rejected/holes in {fname}: rejected={rejected}, holes={holes}"
                )
            per_file[fname] = admitted
            continue
        lm = LIB_ADMITTED_RE.search(line)
        if lm and lm.group("lib") == library_name:
            modules = int(lm.group("modules"))
            admitted = int(lm.group("admitted"))
            not_admitted = int(lm.group("not_admitted"))
            if not_admitted != 0:
                errors.append(
                    f"antt check library `{library_name}` reported {not_admitted} declaration(s) not admitted"
                )
            lib_summary = (modules, admitted)

    return per_file, lib_summary, errors


def verify_declaration_counts(
    lock: LockFile, check_log_text: str, library_name: str = "rattlex_core"
) -> List[str]:
    """
    Enforce compiler-reported per-file and total admitted declaration counts from `antt check src`.

    Catches EVERY unlisted declaration variant (`unfoldable pub`, alias-hidden `abbrev pub`,
    `mod ... where` nested `pub`, or hidden shadow files) regardless of surface syntax.
    """
    if not lock.module_declarations and lock.total_admitted_declarations is None:
        return []

    per_file, lib_summary, errors = parse_antt_check_log(check_log_text, library_name)
    if lib_summary is None:
        errors.append(
            f"could not find `library `{library_name}`: ... declaration(s) admitted` summary in antt check log"
        )
    else:
        actual_mods, actual_total = lib_summary
        if lock.module_declarations and actual_mods != len(lock.module_declarations):
            errors.append(
                f"ADMITTED MODULE COUNT MISMATCH: locked {len(lock.module_declarations)} module(s), "
                f"antt check reported {actual_mods}"
            )
        if (
            lock.total_admitted_declarations is not None
            and actual_total != lock.total_admitted_declarations
        ):
            errors.append(
                f"TOTAL ADMITTED DECLARATION COUNT MISMATCH: locked {lock.total_admitted_declarations}, "
                f"antt check reported {actual_total} (an unlisted declaration was added or removed)"
            )

    if lock.module_declarations:
        if not per_file:
            errors.append("no per-file `*.antt: N declaration(s) admitted` lines found in antt check log")
        else:
            locked_files = set(lock.module_declarations.keys())
            actual_files = set(per_file.keys())
            for extra in sorted(actual_files - locked_files):
                errors.append(
                    f"UNLISTED ANTT MODULE CHECKED: {extra} ({per_file[extra]} declarations) is not in THEOREM_SIGNATURES.lock"
                )
            for missing in sorted(locked_files - actual_files):
                errors.append(
                    f"LOCKED ANTT MODULE MISSING FROM CHECK LOG: {missing}"
                )
            for fname in sorted(locked_files & actual_files):
                exp = lock.module_declarations[fname]
                got = per_file[fname]
                if got != exp:
                    errors.append(
                        f"DECLARATION COUNT CHANGED in {fname}: locked {exp}, antt check reported {got} "
                        "(catches unlisted `unfoldable pub`, alias-hidden `abbrev pub`, or `mod ... where` declarations)"
                    )

    return errors


def verify_no_unlisted_public_theorems(
    lock: LockFile, src_dir: Path, library_name: str = "rattlex_core"
) -> List[str]:
    """Fail if any public theorem in `<src_dir>` is missing from `THEOREM_SIGNATURES.lock`."""
    discovered, parse_errors = find_public_theorems_in_src(src_dir, library_name)
    errors = list(parse_errors)
    locked_names = {e.name for e in lock.entries}

    unlisted = sorted(discovered - locked_names)
    for name in unlisted:
        errors.append(
            f"UNLISTED PUBLIC THEOREM: {name} is declared `pub` in {src_dir} "
            "but is NOT registered in THEOREM_SIGNATURES.lock (blocks trivial/unreviewed `x ≤ x` theorems)."
        )
    return errors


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

    mod_decls: Dict[str, int] = {}
    if "module_declarations" in meta and meta["module_declarations"]:
        for pair in meta["module_declarations"].split(","):
            pair = pair.strip()
            if not pair:
                continue
            if "=" not in pair:
                raise ValueError(f"invalid module_declarations entry in {lock_path}: {pair!r}")
            fname, cnt_s = pair.split("=", 1)
            mod_decls[fname.strip()] = int(cnt_s.strip())

    total_decl: int | None = None
    if "total_admitted_declarations" in meta and meta["total_admitted_declarations"]:
        total_decl = int(meta["total_admitted_declarations"])

    return LockFile(
        kernel=meta.get("kernel", "both"),
        allow_native_ext=meta.get("allow_native_ext", "nat"),
        axioms=meta.get("axioms", "none"),
        entries=entries,
        module_declarations=mod_decls,
        total_admitted_declarations=total_decl,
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
    ]
    if lock.module_declarations:
        pairs = ", ".join(
            f"{k}={lock.module_declarations[k]}"
            for k in sorted(lock.module_declarations.keys())
        )
        lines.append(f"module_declarations: {pairs}")
    if lock.total_admitted_declarations is not None:
        lines.append(f"total_admitted_declarations: {lock.total_admitted_declarations}")
    lines.append("")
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
        "--src-dir",
        type=Path,
        default=None,
        help="Optional library src/ directory to enforce zero unlisted public theorems",
    )
    parser.add_argument(
        "--antt-check-log",
        type=Path,
        default=None,
        help="Optional captured stdout+stderr log from `antt check src` to lock per-file & total declaration counts",
    )
    parser.add_argument(
        "--library-name",
        type=str,
        default="rattlex_core",
        help="Qualified AnTT library name matching --src-dir (default: rattlex_core)",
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
    if args.src_dir is not None:
        errors.extend(
            verify_no_unlisted_public_theorems(lock, args.src_dir, args.library_name)
        )
    if args.antt_check_log is not None:
        if not args.antt_check_log.is_file():
            errors.append(f"antt check log file not found: {args.antt_check_log}")
        else:
            errors.extend(
                verify_declaration_counts(
                    lock,
                    args.antt_check_log.read_text(encoding="utf-8"),
                    args.library_name,
                )
            )

    if errors:
        for err in errors:
            print(f"[FAIL] {err}", file=sys.stderr)
        return 1

    n_sub = sum(1 for e in lock.entries if e.kind == "substantive")
    n_stub = sum(1 for e in lock.entries if e.kind == "boundary_stub")
    src_note = f", 0 unlisted public theorems in {args.src_dir}" if args.src_dir else ""
    print(
        f"[PASS] Gate 2 Theorem Signature Lock verified ({lock.kernel} kernels, axioms: none{src_note}): "
        f"{n_sub} substantive theorems + {n_stub} definitional boundary stubs matched verbatim + transitive defs SHA-256."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
