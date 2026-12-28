#!/usr/bin/env python3
"""
Gate 1 / Gate 4 check: refuse misleading pattern binders (`KD-008`) in Rattle contracts, specs, and claims.

In AnTT and Rattle contracts, an unrecognized word or Rust-style literal is refused everywhere EXCEPT where
it binds a variable (in `elim`, `let`, `λ`, `do`, top-level or indented equations, or `(LIMIT : ℕ) × ...`
quantifiers). So instead of trying to recognize every syntactic pattern position, this check inspects every
AnTT word across:
  - every AnTT clause in `verified_libs/<program>/src/**/*.rt` (located by mirroring the compiler's own
    `Finder::pass` state machine in `rattle/compiler/syntax/expand/src/antt_text.rt`)
  - every `.antt` file in `verified_libs/<program>/specs/`
  - `verified_libs/<program>/proofs/Guarantee.antt`
  - every claim in `rattle/bootstrap/recheck/claims/*.antt`

AnTT tokenization mirrors `antt/crates/antt-elab/src/token.rs` (`{- ... -}` nested block comments, `--` line
comments only after whitespace/delimiters other than `«`, single-line `"..."` strings, `b'...'` byte literals,
and no `//` comments).

Rules checked on every unqualified AnTT word:
  1. Rust-only syntax (`::` paths, macro `$name`, char literals `'a'`, suffixed numeric literals such as
     `1u8`, `5u8`, `0x10u8`, `-1i32`) is refused.
  2. Any word matching a crate `const`/`static`, an imported `rattle/library/` constant, or a `use ... as`
     alias of one (when not declared in the `.antt` file itself) is refused.
  3. Any uppercase word (`Lu`) not declared/imported in scope and not an AnTT built-in is refused.
  4. Within each `[ ... ↦ ... ]` match block, all unqualified uppercase arm heads must belong to one enum /
     data-type constructor family (catching variants from another enum such as `Error` in a `Result` match).

Qualified names (`Option.Some`, `Option.Non`) are left to AnTT, which looks them up and refuses typos itself.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = Path("verified_libs")
LIBRARY = Path("rattle") / "library"
CLAIMS = Path("rattle") / "bootstrap" / "recheck" / "claims"
PRELUDE_FILE = Path("rattle") / "logic" / "generated" / "src" / "Prelude.antt"

# AnTT lexical rules (`antt/crates/antt-elab/src/token.rs`).
ANTT_DELIMITERS = frozenset('(){}⦃⦄.;,@"«»')
DASH_COMMENT_BEFORE = frozenset(' \t\n(){}⦃⦄.;,@"»')
BYTE_LIT_RE = re.compile(r"b'(?:\\x[0-9a-fA-F]{2}|\\.|[^'\\\n])'")
ANTT_STR_RE = re.compile(r'"(?:\\.|[^"\\\n])*"')

# AnTT built-ins that need no import.
BUILT_IN = frozenset(
    "Type Unit Path Id J J' Dec Discrete IsProp IsSet IsContr Fiber Equiv Self".split()
)
FALLBACK_RT_PRELUDE = frozenset(
    {"Some", "None", "Ok", "Err", "Option", "Result", "Ordering", "Less", "Equal", "Greater", "Bool", "List", "ThisTarget"}
)
BASE_FAMILIES: Tuple[Set[str], ...] = (
    {"Some", "None"},
    {"Ok", "Err"},
    {"Less", "Equal", "Greater"},
    {"Pending", "Ready"},
)

# Rust patterns that AnTT reads as a single variable name rather than a value/path.
RUST_NUM_SUFFIX_RE = re.compile(
    r"^-?(?:0x[0-9a-fA-F_]+|0b[01_]+|0o[0-7_]+|\d[\d_]*)"
    r"(?:u8|u16|u32|u64|u128|usize|i8|i16|i32|i64|i128|isize|f32|f64)$"
)
NEG_NUM_RE = re.compile(r"^-(?:0x[0-9a-fA-F_]+|0b[01_]+|0o[0-7_]+|\d[\d_]*)$")
# `&LIMIT`, `*limit`, `limit+1`, `+5`, `-LIMIT`, and `-limit` are each one name for AnTT
# (unary ASCII `-` preserves AnTT operators such as `-ℤ` and interior hyphens such as `header-State`).
JOINED_RE = re.compile(r"^(?:-[A-Za-z0-9]|(?=.*[A-Za-z0-9]).*[&*+|!<>=%^~?@#/\\≤≥≠≡∧∨¬])")
DIGIT_LETTERS_RE = re.compile(r"^\d[\d_]*[A-Za-z]")
ASCII_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
CONST_RE = re.compile(r"\b(?:const|static)\s+(?:mut\s+)?([A-Za-z_]\w*)\s*:")
USE_STMT_RE = re.compile(r"\buse\s+([^;]+);")
CHAR_LIT_RUST_RE = re.compile(
    r"b?'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\}|.)|[^'\\\n])'"
)
RAW_STR_START_RE = re.compile(r'b?r(#*)"')

# An import goes on only over lines that stand further in than the line where it begins. Without that, one in a
# `mod` block would hide the rest of the block.
IMPORT_RE = re.compile(
    r"(?m)(?<![^\s{;])(?:pub[ \t]+)?"
    r"(?:from[ \t]+[\w.-]+[ \t]+use\b|(?:from|use)[ \t]+[\w.-]+([ \t]+as[ \t]+[^\s(){}⦃⦄.;,@\"«»]+)?)"
)
IMPORTED_ON_LINE_RE = re.compile(r"[^\n;}]*")
NOT_A_NAME = frozenset("↦ = | → λ let in elim do have if then else".split())
# `name : `, `name {level} : ` or `data name (parameters) : `. A line such as `LIMIT ↦ let x : ℕ = 0 in …` declares nothing.
DECLARED_RE = re.compile(
    r"(?m)^([ \t]*)(?:(?:pub|abbrev|unfoldable|instance)[ \t]+)*"
    r"(?:(?:data|record|mod)[ \t]+([^\s(){}⦃⦄.;,@\"«»:=]+)(?=[^\n]*[ \t](?::|where)(?:[ \t]|$))"
    r"|«?([^(){}⦃⦄.;,@\"«»:\n]+?)»?(?:[ \t]*\{[^{}:\n]*\})?[ \t]+:(?=[ \t]|$))"
)
TYPE_BINDER_RE = re.compile(r"[({⦃]([^:(){}⦃⦄]+?)[ \t]*:[ \t]*Type\b")

_LIBRARY_CONSTANTS_CACHE: Dict[Path, Set[str]] = {}
_PRELUDE_CACHE: Dict[Path, Set[str]] = {}


@dataclass(frozen=True)
class PatternFinding:
    path: str
    line: int
    word: str
    context: str
    reason: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: misleading pattern binder `{self.word}` ({self.reason}): {self.context}"


def _spaces(segment: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in segment)


def _is_antt_name_char(ch: str) -> bool:
    return not ch.isspace() and ch not in ANTT_DELIMITERS


def _antt_byte_end(text: str, i: int) -> Optional[int]:
    """Mirror `byte_at` in `antt/crates/antt-elab/src/token.rs`."""
    if text[i] != "b":
        return None
    if i > 0 and (_is_antt_name_char(text[i - 1]) or text[i - 1] in ".«"):
        return None
    m = BYTE_LIT_RE.match(text, i)
    if m is None:
        return None
    end = m.end()
    if end < len(text) and _is_antt_name_char(text[end]):
        return None
    return end


def _antt_block_comment_end(text: str, i: int) -> int:
    """Mirror `block_comment_end` in `antt/crates/antt-elab/src/token.rs`."""
    n = len(text)
    depth = 0
    while i < n:
        pair = text[i : i + 2]
        if pair == "{-":
            depth += 1
            i += 2
        elif pair == "-}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return n


def _antt_brace_end(text: str, open_brace: int) -> int:
    """Return index just past the `}` matching `text[open_brace] == '{'` using AnTT comment/literal rules."""
    i, n, depth = open_brace + 1, len(text), 1
    while i < n and depth > 0:
        ch = text[i]
        if text.startswith("{-", i):
            i = _antt_block_comment_end(text, i)
        elif text.startswith("--", i) and (i == 0 or text[i - 1] in DASH_COMMENT_BEFORE):
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
        elif (bend := _antt_byte_end(text, i)) is not None:
            i = bend
        elif ch == '"' and (sm := ANTT_STR_RE.match(text, i)) is not None:
            i = sm.end()
        elif ch == "{":
            depth += 1
            i += 1
        elif ch == "}":
            depth -= 1
            i += 1
        else:
            i += 1
    return i


def strip_antt_comments_and_literals(text: str, blank_strings: bool = True) -> str:
    """Replace AnTT comments, byte literals, and optionally strings with spaces (preserving newlines)."""
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("{-", i):
            end = _antt_block_comment_end(text, i)
            out.append(_spaces(text[i:end]))
            i = end
        elif text.startswith("--", i) and (i == 0 or text[i - 1] in DASH_COMMENT_BEFORE):
            nl = text.find("\n", i + 2)
            end = n if nl == -1 else nl
            out.append(" " * (end - i))
            i = end
        elif (bend := _antt_byte_end(text, i)) is not None:
            out.append(" " * (bend - i))
            i = bend
        elif blank_strings and ch == '"' and (sm := ANTT_STR_RE.match(text, i)) is not None:
            out.append(" " * (sm.end() - i))
            i = sm.end()
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def antt_words(text: str) -> Iterator[Tuple[int, str, bool]]:
    """Yield `(offset, word, is_qualified)` following AnTT's lexer rules."""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        before = text[i - 1] if i > 0 else " "
        if text.startswith("{-", i):
            i = _antt_block_comment_end(text, i)
        elif text.startswith("--", i) and (i == 0 or before in DASH_COMMENT_BEFORE):
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
        elif (bend := _antt_byte_end(text, i)) is not None:
            i = bend
        elif ch == '"' and (sm := ANTT_STR_RE.match(text, i)) is not None:
            i = sm.end()
        elif ch.isspace() or ch in ANTT_DELIMITERS:
            i += 1
        else:
            start = i
            while i < n and _is_antt_name_char(text[i]):
                i += 1
            # In AnTT, `A.b` or `A.«b»` (dot followed by non-whitespace) is always a qualified name, never a binder;
            # a lambda binder's dot must be followed by whitespace (`λ LIMIT. body`).
            before_dot = before == "." or (before == "«" and start >= 2 and text[start - 2] == ".")
            after_dot = (
                i < n and text[i] == "." and (i + 1 < n and not text[i + 1].isspace())
            ) or (
                i + 1 < n
                and text[i] == "»"
                and text[i + 1] == "."
                and (i + 2 < n and not text[i + 2].isspace())
            )
            yield start, text[start:i], before_dot or after_dot


def strip_rust_comments_and_strings(text: str) -> str:
    """Blank out Rust comments and string/char literals while preserving newlines."""
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            nl = text.find("\n", i + 2)
            end = n if nl == -1 else nl
            out.append(" " * (end - i))
            i = end
        elif text.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth > 0:
                if text.startswith("/*", j):
                    depth += 1
                    j += 2
                elif text.startswith("*/", j):
                    depth -= 1
                    j += 2
                else:
                    j += 1
            out.append(_spaces(text[i:j]))
            i = j
        elif (raw := RAW_STR_START_RE.match(text, i)) is not None:
            closing = '"' + raw.group(1)
            end = text.find(closing, raw.end())
            j = n if end == -1 else end + len(closing)
            out.append(_spaces(text[i:j]))
            i = j
        elif ch == '"' or text.startswith('b"', i):
            j = i + (2 if ch == "b" else 1)
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                elif text[j] == '"':
                    j += 1
                    break
                else:
                    j += 1
            out.append(_spaces(text[i:j]))
            i = j
        elif ch in ("'", "b") and (cm := CHAR_LIT_RUST_RE.match(text, i)) is not None:
            out.append(" " * (cm.end() - i))
            i = cm.end()
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _next_rust_token(text: str, pos: int) -> Optional[Tuple[int, int, str, str]]:
    """
    Scan the next Rust token starting at or after `pos`, skipping whitespace and Rust comments.
    Returns `(start, end, kind, spelling)` where `kind` is one of `"ident"`, `"string"`, `"punct"`, `"other"`.
    Never crashes on non-ASCII characters.
    """
    i, n = pos, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if text.startswith("//", i):
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if text.startswith("/*", i):
            depth, i = 1, i + 2
            while i < n and depth > 0:
                if text.startswith("/*", i):
                    depth += 1
                    i += 2
                elif text.startswith("*/", i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
            continue
        if (raw := RAW_STR_START_RE.match(text, i)) is not None:
            closing = '"' + raw.group(1)
            end = text.find(closing, raw.end())
            j = n if end == -1 else end + len(closing)
            return i, j, "string", text[i:j]
        if ch == '"' or text.startswith('b"', i):
            j = i + (2 if ch == "b" else 1)
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                elif text[j] == '"':
                    j += 1
                    break
                else:
                    j += 1
            return i, j, "string", text[i:j]
        if ch in ("'", "b") and (cm := CHAR_LIT_RUST_RE.match(text, i)) is not None:
            return i, cm.end(), "other", cm.group(0)
        if (m := ASCII_IDENT_RE.match(text, i)) is not None:
            return i, m.end(), "ident", m.group(0)
        for two in ("->", "::"):
            if text.startswith(two, i):
                return i, i + 2, "punct", two
        return i, i + 1, "punct", ch
    return None


def extract_rt_clauses(text: str) -> Iterator[Tuple[int, str]]:
    """
    Yield `(start_line, body)` for every AnTT block in a `.rt` file, mirroring `Finder::pass`
    in `rattle/compiler/syntax/expand/src/antt_text.rt` and using AnTT's brace/comment/literal rules
    to find the closing `}`.
    """
    after = "Other"
    depth = 0
    header: Optional[int] = None
    pos = 0
    n = len(text)
    while pos < n:
        tok = _next_rust_token(text, pos)
        if tok is None:
            break
        start, end, kind, spelling = tok
        if spelling == "{" and after in ("Keyword", "Ghost", "Opening"):
            close_end = _antt_brace_end(text, start)
            body_end = close_end - 1 if close_end > start and text[close_end - 1] == "}" else close_end
            start_line = text.count("\n", 0, start) + 1
            yield start_line, text[start + 1 : body_end]
            after = "Text"
            pos = close_end
            continue

        is_name = kind == "ident"
        is_in_header = header == depth

        if after == "Fn" and (is_name or spelling == "$"):
            header = depth
        elif is_in_header and spelling in (";", "{", "}", ")", "]"):
            header = None
        if spelling in ("(", "[", "{"):
            depth += 1
        elif spelling in (")", "]", "}"):
            depth = max(0, depth - 1)

        if spelling == "$":
            after = "Dollar"
        elif after == "Dollar" and is_name:
            after = "Other"
        elif spelling == "prove" and after not in ("Keyword", "Ghost"):
            after = "Prove"
        elif spelling == "!" and after == "Prove":
            after = "Opening"
        elif spelling == ":" and after == "GhostName":
            after = "Opening"
        elif spelling in ("->", ":", "::", "+", "&", "const", "dyn", "impl", "mut"):
            after = "Prefix"
        elif after == "Prefix" and is_name:
            after = "Other"
        elif spelling == "fn":
            after = "Fn"
        elif spelling in ("ensures", "requires"):
            after = "Keyword"
        elif spelling in ("always", "canceled", "panics_only_if", "spec", "total_if") and is_in_header:
            after = "Keyword"
        elif spelling == "for" and is_in_header:
            after = "For"
        elif after == "For" and kind == "string":
            after = "Opening"
        elif spelling == "ghost" and after != "Dollar":
            after = "Ghost"
        elif spelling == "*" and after == "Keyword":
            after = "Keyword"
        elif spelling == "=" and after in ("GhostName", "Text"):
            after = "Opening"
        elif is_name and after == "Keyword":
            after = "Opening"
        elif is_name and after == "Ghost":
            after = "GhostName"
        else:
            after = "Other"

        pos = end


def extract_rt_enum_families(clean_rust: str) -> List[Set[str]]:
    """Return one set of variant names per `enum` declared in comment/string-stripped `.rt` source."""
    families: List[Set[str]] = []
    n = len(clean_rust)
    for m in re.finditer(r"\benum\s+[A-Za-z_]\w*\b", clean_rust):
        i = m.end()
        angle = 0
        while i < n:
            ch = clean_rust[i]
            if ch == "<":
                angle += 1
            elif ch == ">" and angle > 0:
                angle -= 1
            elif ch == ";" and angle == 0:
                i = n
                break
            elif ch == "{" and angle == 0:
                break
            i += 1
        if i >= n or clean_rust[i] != "{":
            continue
        body_start = i + 1
        depth, j = 1, body_start
        while j < n and depth > 0:
            if clean_rust[j] == "{":
                depth += 1
            elif clean_rust[j] == "}":
                depth -= 1
            j += 1
        body = clean_rust[body_start : j - 1 if depth == 0 else n]
        parts: List[str] = []
        cur: List[str] = []
        pdepth = 0
        for ch in body:
            if ch in "([{":
                pdepth += 1
                cur.append(ch)
            elif ch in ")]}":
                pdepth = max(0, pdepth - 1)
                cur.append(ch)
            elif ch == "," and pdepth == 0:
                parts.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        if cur:
            parts.append("".join(cur))
        variants: Set[str] = set()
        for part in parts:
            item = part.strip()
            while item.startswith("#["):
                bdepth, pos = 0, 1
                while pos < len(item):
                    if item[pos] == "[":
                        bdepth += 1
                    elif item[pos] == "]":
                        bdepth -= 1
                        if bdepth == 0:
                            pos += 1
                            break
                    pos += 1
                item = item[pos:].strip()
            vm = re.match(r"([A-Z]\w*)\b", item)
            if vm:
                variants.add(vm.group(1))
        if variants:
            families.append(variants)
    return families


def extract_rt_use_edges(clean_rust: str) -> Tuple[Set[str], List[Tuple[str, str]]]:
    """Return `(plain_imported_names, [(old_name, alias_name), ...])` from `use ...;` statements."""
    plain: Set[str] = set()
    aliases: List[Tuple[str, str]] = []
    for m in USE_STMT_RE.finditer(clean_rust):
        for item in re.split(r"[,{}]", m.group(1)):
            part = item.strip()
            if not part or part in ("self", "super", "crate", "*"):
                continue
            if " as " in part:
                left, right = part.split(" as ", 1)
                old = left.rsplit("::", 1)[-1].strip()
                new = right.strip()
                if ASCII_IDENT_RE.fullmatch(old) and ASCII_IDENT_RE.fullmatch(new):
                    aliases.append((old, new))
            else:
                leaf = part.rsplit("::", 1)[-1].strip()
                if ASCII_IDENT_RE.fullmatch(leaf):
                    plain.add(leaf)
    return plain, aliases


def extract_rt_type_params(clean_rust: str) -> Set[str]:
    """Return generic type parameter names `<T, ...>` without whitelisting `<const N: usize>`."""
    params: Set[str] = set()
    for group in re.findall(r"<[^<>]*>", clean_rust):
        cleaned = re.sub(r"\bconst\s+[A-Za-z_]\w*", "", group)
        for m in re.finditer(r"\b([A-Z]\w*)\s*[:,>]", cleaned):
            params.add(m.group(1))
    return params


def extract_rt_constants(clean_rust: str) -> Set[str]:
    """Return `const`/`static` names in comment/string-stripped `.rt`, ignoring raw pointers (`*const T:`)."""
    names: Set[str] = set()
    for m in CONST_RE.finditer(clean_rust):
        if clean_rust[: m.start()].rstrip().endswith("*"):
            continue
        names.add(m.group(1))
    return names


def collect_library_constants(root: Path) -> Set[str]:
    """Collect `const`/`static` names declared in `rattle/library/*/src/**/*.rt` (cached per root)."""
    resolved = root.resolve()
    if resolved in _LIBRARY_CONSTANTS_CACHE:
        return _LIBRARY_CONSTANTS_CACHE[resolved]
    constants: Set[str] = set()
    lib_dir = resolved / LIBRARY
    if lib_dir.is_dir():
        for path in sorted(lib_dir.glob("*/src/**/*.rt")):
            if path.is_symlink() or not path.is_file():
                continue
            clean = strip_rust_comments_and_strings(
                path.read_text(encoding="utf-8", errors="replace")
            )
            constants.update(extract_rt_constants(clean))
    _LIBRARY_CONSTANTS_CACHE[resolved] = constants
    return constants


def _import_spans(text: str) -> List[Tuple[int, int]]:
    """Where the imports of AnTT text without comments stand."""
    spans: List[Tuple[int, int]] = []
    past = 0
    for m in IMPORT_RE.finditer(text):
        if m.start() < past:
            continue
        end = m.end()
        if re.search(r"\buse$", m.group(0)):
            line = text.rfind("\n", 0, m.start()) + 1
            indent = len(text[line:]) - len(text[line:].lstrip(" \t"))
            end = IMPORTED_ON_LINE_RE.match(text, end).end()
            while text[end : end + 1] == "\n":
                more = re.compile(r"\n([ \t]*)([^\n;}]*)").match(text, end)
                if more is None or (more.group(2).strip() and len(more.group(1)) <= indent):
                    break
                end = more.end()
        spans.append((m.start(), end))
        past = end
    return spans


def antt_imports(stripped_antt: str) -> Set[str]:
    """Names brought into scope by `from ... use ...` or `use ... as ...`."""
    names: Set[str] = set()
    for start, end in _import_spans(stripped_antt):
        text = stripped_antt[start:end]
        if (alias := re.search(r"[ \t]as[ \t]+(\S+)$", text)) and not re.match(r"(?:pub[ \t]+)?from\b.*\buse\b", text, re.S):
            names.add(alias.group(1))
        elif listed := re.match(r"(?:pub[ \t]+)?from[ \t]+\S+[ \t]+use\b(.*)", text, re.S):
            for item in listed.group(1).split(","):
                parts = item.split()
                if parts and parts[-1] != "*":
                    names.add(parts[-1])
    return names


def antt_declared_defs(stripped_antt: str, only_outermost: bool = False) -> Set[str]:
    """Names of definitions, fields and constructors that a line declares with `name : ...`."""
    names: Set[str] = set()
    for m in DECLARED_RE.finditer(stripped_antt):
        if only_outermost and m.group(1):
            continue
        words = (m.group(2) or m.group(3)).split()
        if not NOT_A_NAME.intersection(words):
            names.update(words)
    return names


def antt_type_binders(stripped_antt: str) -> Set[str]:
    """Type-level binder names such as `{A B : Type 0}` within one block/file."""
    names: Set[str] = set()
    for group in TYPE_BINDER_RE.findall(stripped_antt):
        for word in group.split():
            if word and word != "_":
                names.add(word)
    return names


def antt_declared(stripped_antt: str) -> Set[str]:
    """Names declared in an `.antt` file (definitions plus `: Type` binders)."""
    return antt_declared_defs(stripped_antt) | antt_type_binders(stripped_antt)


def antt_data_families(stripped_antt: str) -> List[Set[str]]:
    """Return one set of constructor names per `data ... where` block (including indented blocks)."""
    families: List[Set[str]] = []
    lines = stripped_antt.split("\n")
    i, n = 0, len(lines)
    while i < n:
        m = re.match(r"^([ \t]*)(?:pub[ \t]+)?data\b.*\bwhere\b", lines[i])
        if m is None:
            i += 1
            continue
        base_indent = len(m.group(1))
        ctors: Set[str] = set()
        i += 1
        while i < n:
            line = lines[i]
            if line.strip() == "":
                i += 1
                continue
            indent = len(line) - len(line.lstrip(" \t"))
            if indent <= base_indent:
                break
            cm = re.match(r"^[ \t]+«?([A-Za-z_][\w'-]*)»?[ \t]*:", line)
            if cm:
                ctors.add(cm.group(1))
            i += 1
        if ctors:
            families.append(ctors)
    return families


def collect_rt_prelude(root: Optional[Path]) -> Set[str]:
    """Load prelude names from `rattle/logic/generated/src/Prelude.antt` when present."""
    if root is None:
        return set(FALLBACK_RT_PRELUDE)
    resolved = root.resolve()
    if resolved in _PRELUDE_CACHE:
        return _PRELUDE_CACHE[resolved]
    prelude_path = resolved / PRELUDE_FILE
    if prelude_path.is_file() and not prelude_path.is_symlink():
        stripped = strip_antt_comments_and_literals(
            prelude_path.read_text(encoding="utf-8", errors="replace"), blank_strings=False
        )
        names = (
            antt_imports(stripped)
            | antt_declared_defs(stripped)
            | {"Ok", "Err", "Result", "Pending", "Ready", "Poll"}
        )
    else:
        names = set(FALLBACK_RT_PRELUDE)
    _PRELUDE_CACHE[resolved] = names
    return names


def _arm_patterns(stripped_text: str) -> List[Tuple[int, int]]:
    """The patterns of all arms, from the `[` or `|` before each to its `↦`."""
    spans: List[Tuple[int, int]] = []
    begins: List[int] = [-1]
    for position, ch in enumerate(stripped_text):
        if ch in "([{⦃":
            begins.append(position)
        elif ch in ")]}⦄" and len(begins) > 1:
            begins.pop()
        elif ch == "|":
            begins[-1] = position
        elif ch == "↦":
            spans.append((begins[-1], position))
    return spans


def _check_match_families(
    stripped_text: str,
    rel_path: str,
    base_line: int,
    families: Sequence[Set[str]],
) -> List[PatternFinding]:
    """Refuse `[ ... ↦ ... ]` match blocks whose unqualified uppercase arm heads mix different types."""
    findings: List[PatternFinding] = []
    n = len(stripped_text)
    for idx, ch in enumerate(stripped_text):
        if ch != "[":
            continue
        depth = 1
        j = idx + 1
        has_arrow_at_1 = False
        while j < n and depth > 0:
            c = stripped_text[j]
            if c in "([{⦃":
                depth += 1
            elif c in ")]}⦄":
                depth -= 1
            elif c == "↦" and depth == 1:
                has_arrow_at_1 = True
            j += 1
        if not has_arrow_at_1:
            continue
        inner = stripped_text[idx + 1 : j - 1 if depth == 0 else n]
        arms: List[str] = []
        arm_start, adepth = 0, 0
        for pos, c in enumerate(inner):
            if c in "([{⦃":
                adepth += 1
            elif c in ")]}⦄":
                adepth = max(0, adepth - 1)
            elif c == "|" and adepth == 0:
                arms.append(inner[arm_start:pos])
                arm_start = pos + 1
        arms.append(inner[arm_start:])

        heads: Set[str] = set()
        for arm in arms:
            # Find depth-0 `↦` in this arm.
            d, arrow = 0, -1
            for pos, c in enumerate(arm):
                if c in "([{⦃":
                    d += 1
                elif c in ")]}⦄":
                    d = max(0, d - 1)
                elif c == "↦" and d == 0:
                    arrow = pos
                    break
            if arrow == -1:
                continue
            pat = arm[:arrow].lstrip()
            while pat[:1] in ("(", "«"):
                pat = pat[1:].lstrip()
            if not pat:
                continue
            # Read first token up to whitespace or delimiter (keeping `.` to detect qualified constructors).
            k = 0
            while k < len(pat) and not pat[k].isspace() and pat[k] not in '(){}⦃⦄;,@"«»':
                k += 1
            head = pat[:k]
            if not head or "." in head:
                continue
            if unicodedata.category(head[0]) == "Lu":
                heads.add(head)

        if heads and not any(heads <= fam for fam in families):
            line = base_line + stripped_text.count("\n", 0, idx)
            snippet = " ".join(inner.split())[:80]
            findings.append(
                PatternFinding(
                    rel_path,
                    line,
                    " ".join(sorted(heads)),
                    snippet,
                    "match arms mix constructors from different types",
                )
            )
    return findings


def check_antt_block(
    raw_text: str,
    rel_path: str,
    known: Set[str],
    constants: Set[str],
    families: Sequence[Set[str]],
    base_line: int = 1,
    mask_imports: bool = False,
    variants: Set[str] = frozenset(),
) -> List[PatternFinding]:
    """Run word-level and match-family checks on one AnTT contract block or `.antt` file."""
    scan_text = raw_text
    if mask_imports:
        # Blank import headers (`from ... use ...`) only outside comments so module paths are not flagged.
        no_comments = strip_antt_comments_and_literals(raw_text, blank_strings=False)
        scan_text = no_comments
        for start, end in _import_spans(no_comments):
            scan_text = scan_text[:start] + _spaces(scan_text[start:end]) + scan_text[end:]

    findings: List[PatternFinding] = []
    lines: Optional[List[str]] = None
    arms = _arm_patterns(strip_antt_comments_and_literals(scan_text)) if variants else []

    def emit(offset: int, word: str, reason: str) -> None:
        nonlocal lines
        if lines is None:
            lines = raw_text.splitlines()
        line_off = scan_text.count("\n", 0, offset)
        line = base_line + line_off
        ctx = lines[line_off].strip()[:80] if line_off < len(lines) else word
        findings.append(PatternFinding(rel_path, line, word, ctx, reason))

    for offset, word, is_qualified in antt_words(scan_text):
        if is_qualified:
            continue

        if "::" in word:
            emit(offset, word, "Rust `::` path is only a name here")
            continue
        if word.startswith("$"):
            emit(offset, word, "macro `$name` binds a variable in a pattern")
            continue
        if len(word) > 2 and word.startswith("'") and word.endswith("'"):
            emit(offset, word, "Rust char literal is only a name here")
            continue
        if (
            RUST_NUM_SUFFIX_RE.match(word)
            or NEG_NUM_RE.match(word)
            or (
                DIGIT_LETTERS_RE.match(word)
                and not word.startswith(("0x", "0X", "0b", "0B", "0o", "0O"))
            )
        ):
            emit(offset, word, "Rust numeric literal is only a name here")
            continue

        if word in known:
            continue
        if word in variants and word not in constants:
            # AnTT finds a variant by its bare name only in the pattern of an arm. Elsewhere it is a variable's name
            if not any(start < offset < end for start, end in arms):
                emit(offset, word, "a variant's bare name binds a variable here")
            continue
        if JOINED_RE.match(word):
            emit(offset, word, "one name for AnTT, since no space parts its marks")
            continue
        if word in constants:
            emit(
                offset,
                word,
                "has the name of a crate/imported constant, but is not that constant in AnTT",
            )
            continue
        if word and unicodedata.category(word[0]) == "Lu" and word not in BUILT_IN:
            emit(
                offset,
                word,
                "not declared in scope, so AnTT reads it as a bound variable",
            )

    stripped_for_matches = strip_antt_comments_and_literals(scan_text, blank_strings=True)
    findings.extend(_check_match_families(stripped_for_matches, rel_path, base_line, families))
    return findings


def check_program(
    program: Path,
    root: Optional[Path] = None,
    library_constants: Optional[Set[str]] = None,
) -> List[PatternFinding]:
    """Check one verified program (`src/**/*.rt`, `specs/**/*.antt`, and `proofs/Guarantee.antt`)."""
    base = root.resolve() if root is not None else program.parent.resolve()
    lib_consts = (
        library_constants
        if library_constants is not None
        else (collect_library_constants(root) if root is not None else set())
    )
    prelude = collect_rt_prelude(root)

    def rel(path: Path) -> str:
        try:
            return path.resolve().relative_to(base).as_posix()
        except ValueError:
            return path.as_posix()

    findings: List[PatternFinding] = []
    src_dir = program / "src"
    rt_files: List[Path] = []
    if src_dir.is_dir():
        for p in sorted(src_dir.rglob("*.rt")):
            if p.is_symlink():
                findings.append(PatternFinding(rel(p), 1, p.name, p.name, "symlink is not allowed"))
            elif p.is_file():
                rt_files.append(p)

    crate_constants: Set[str] = set()
    enum_families: List[Set[str]] = []
    plain_uses: Set[str] = set()
    alias_uses: List[Tuple[str, str]] = []
    raw_texts: List[Tuple[Path, str, str]] = []
    for path in rt_files:
        raw = path.read_text(encoding="utf-8", errors="replace")
        clean = strip_rust_comments_and_strings(raw)
        raw_texts.append((path, raw, clean))
        crate_constants.update(extract_rt_constants(clean))
        enum_families.extend(extract_rt_enum_families(clean))
        p_uses, a_uses = extract_rt_use_edges(clean)
        plain_uses.update(p_uses)
        alias_uses.extend(a_uses)

    constants = crate_constants | (plain_uses & lib_consts)
    # Propagate `use inner::LIMIT as limit` and `use std::u8::MAX as max_u8` aliases.
    changed = True
    while changed:
        changed = False
        for old, new in alias_uses:
            if new not in constants and (
                old in constants or old in lib_consts or (len(old) > 1 and old.isupper())
            ):
                constants.add(new)
                changed = True

    all_enum_variants = set().union(*enum_families) if enum_families else set()
    rt_families: List[Set[str]] = [*BASE_FAMILIES, *enum_families]

    for path, raw, clean in raw_texts:
        rpath = rel(path)
        type_params = extract_rt_type_params(clean)
        clauses = list(extract_rt_clauses(raw))
        file_clause_known: Set[str] = set()
        file_clause_families: List[Set[str]] = []
        for _, body in clauses:
            no_comments = strip_antt_comments_and_literals(body, blank_strings=False)
            file_clause_known |= antt_imports(no_comments) | antt_declared_defs(no_comments)
            file_clause_families.extend(antt_data_families(no_comments))
        # Crate constants take precedence over generic names or local spec defs if both share a spelling.
        file_known = (prelude | type_params | file_clause_known) - constants
        file_families = [*rt_families, *file_clause_families]
        for start_line, body in clauses:
            no_comments = strip_antt_comments_and_literals(body, blank_strings=False)
            clause_known = file_known | (antt_type_binders(no_comments) - constants)
            findings.extend(
                check_antt_block(
                    body,
                    rpath,
                    known=clause_known,
                    constants=constants,
                    families=file_families,
                    base_line=start_line,
                    mask_imports=True,
                    variants=all_enum_variants - file_known - BUILT_IN,
                )
            )

    specs_dir = program / "specs"
    antt_targets: List[Path] = []
    if specs_dir.is_dir():
        for p in sorted(specs_dir.rglob("*.antt")):
            if p.is_symlink():
                findings.append(PatternFinding(rel(p), 1, p.name, p.name, "symlink is not allowed"))
            elif p.is_file():
                antt_targets.append(p)
    guarantee = program / "proofs" / "Guarantee.antt"
    if guarantee.is_symlink():
        findings.append(PatternFinding(rel(guarantee), 1, guarantee.name, guarantee.name, "symlink is not allowed"))
    elif guarantee.is_file():
        antt_targets.append(guarantee)

    for path in antt_targets:
        raw = path.read_text(encoding="utf-8", errors="replace")
        no_comments = strip_antt_comments_and_literals(raw, blank_strings=False)
        # A name inside a definition is no reason to take a constant's name for its own
        known = (
            antt_imports(no_comments)
            | antt_type_binders(no_comments)
            | antt_declared_defs(no_comments, only_outermost=True)
            | (antt_declared_defs(no_comments) - constants)
        )
        data_fams = antt_data_families(no_comments)
        findings.extend(
            check_antt_block(
                raw,
                rel(path),
                known=known,
                constants=constants,
                families=[*rt_families, *data_fams],
                base_line=1,
                mask_imports=True,
            )
        )
    return findings


def check_claim(
    claim_path: Path,
    root: Optional[Path] = None,
    constants: Set[str] = frozenset(),
) -> List[PatternFinding]:
    """Check one recheck claim file in `rattle/bootstrap/recheck/claims/`."""
    base = root.resolve() if root is not None else claim_path.parent.resolve()
    try:
        rpath = claim_path.resolve().relative_to(base).as_posix()
    except ValueError:
        rpath = claim_path.as_posix()
    if claim_path.is_symlink():
        return [PatternFinding(rpath, 1, claim_path.name, claim_path.name, "symlink is not allowed")]
    raw = claim_path.read_text(encoding="utf-8", errors="replace")
    no_comments = strip_antt_comments_and_literals(raw, blank_strings=False)
    known = antt_imports(no_comments) | antt_declared(no_comments)
    data_fams = antt_data_families(no_comments)
    return check_antt_block(
        raw,
        rpath,
        known=known,
        constants=set(constants),
        families=[*BASE_FAMILIES, *data_fams],
        base_line=1,
        mask_imports=True,
    )


def check_repository(root: Path) -> List[PatternFinding]:
    """Check all verified programs under `verified_libs/` and all claims under `recheck/claims/`."""
    resolved = root.resolve()
    lib_consts = collect_library_constants(resolved)
    findings: List[PatternFinding] = []

    programs_root = resolved / PROGRAMS
    if programs_root.is_dir():
        for main_rt in sorted(programs_root.glob("*/src/main.rt")):
            if main_rt.is_symlink():
                findings.append(
                    PatternFinding(
                        main_rt.relative_to(resolved).as_posix(),
                        1,
                        main_rt.name,
                        main_rt.name,
                        "symlink is not allowed",
                    )
                )
            elif main_rt.is_file():
                findings.extend(check_program(main_rt.parents[1], resolved, lib_consts))

    claims_root = resolved / CLAIMS
    if claims_root.is_dir():
        for claim in sorted(claims_root.glob("*.antt")):
            if claim.is_symlink() or claim.is_file():
                findings.extend(check_claim(claim, resolved))

    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refuse KD-008 misleading contract/spec/claim pattern binders."
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument(
        "--program", type=Path, help="check one program directory instead of the repository"
    )
    args = parser.parse_args(argv)
    findings = (
        check_program(args.program.resolve(), args.root.resolve())
        if args.program
        else check_repository(args.root.resolve())
    )
    if findings:
        for finding in findings:
            print(f"[FAIL] {finding.format()}", file=sys.stderr)
        return 1
    print("[PASS] No misleading contract/spec/claim pattern binders found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
