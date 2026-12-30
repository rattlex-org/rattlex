#!/usr/bin/env python3
"""
What a release needs to know of `verified_libs/safetensors_check/` beyond its verdict, as BLUEPRINT.md's section 3 asks.

A verdict is about the MIR that Rattle's front end made, and it needs no input to be ever tried. So this looks at the
front end, and at what the program's own test reaches:

  1. Damaged text: the front end refuses or takes it, and doesn't crash. Most of it is damaged in the code, and some
     in a contract, where only the `theorem` step reads all of it. This lists the damaged contracts that still have a
     proof. A person has to see whether each says less than it seems to.
  2. Wrong versions: each compiles, and none gets a verdict with the proofs as they are. Some fail since a proof
     names something that is gone, and not because a kernel saw the mistake.
  3. The program itself: the proved executable, Rattle's unproved one, rustc's, and the grammar in `test_program.py`
     agree on random files. Inputs that aren't ordinary files give the exit statuses in `OTHER_INPUTS`.
  4. Branches: which of them does `test_program.py` never take? rustc builds a copy that counts them. Each has to be
     in `NEVER_TAKEN` below, with the reason why nothing can take it. These are the branches in the program's own
     text: both outcomes of each comparison, `?` and `let` with `else`, and each alternative of a pattern. What a
     function of the library decides, as `sort_unstable` does, isn't counted.

`compare_front_end.py` compares mutations of the program with rustc, which finds a front end that misreads them.

CI doesn't run this. It is run by hand before a release, and needs `rustc` 1.85 or later:

  python3 -I scripts/fuzz_safetensors_check_frontend.py --work ~/.cache/rattlex-verdicts
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_verdicts as cv  # noqa: E402
import compare_front_end as both  # noqa: E402
from fuzz_slice_guard_frontend import run_rattle_step_checked, run_self_tests, run_theorem_for_program_dir  # noqa: E402

NAME = "safetensors_check"
PROGRAM = ROOT / "verified_libs" / NAME
MODULES = ["header", "main", "table"]

# ---- 2. Wrong versions ----

HEADER, TABLE, MAIN = "header.rt", "table.rt", "main.rt"
WRONG: List[Tuple[str, str, str, str]] = [
    ("it says of each whole header that it is bad", MAIN,
     "            return Ok(table::differ(&mut names));",
     "            table::differ(&mut names);\n            return Ok(false);"),
    ("it calls a bad header a failure", MAIN, "Ok(false) => 1,", "Ok(false) => 2,"),
    ("it calls a failure a bad header", MAIN, "Err(_) => 2,", "Err(_) => 1,"),
    ("it gives up after a short read", MAIN, "if count == 0 {", "if count < 8 {"),
    ("it doesn't go back to the start", MAIN, "linux::lseek(0, 0, 0)", "linux::lseek(0, 0, 1)"),
    ("it reads another file", MAIN, "io::read(0, ", "io::read(3, "),
    ("it takes a wrong start for the right one", MAIN, " || back != 0", ""),
    ("it lets a gap through", TABLE, "it.first != end", "it.first < end"),
    ("it doesn't check a tensor's size", TABLE, " || it.after - end != it.size", ""),
    ("it lets a name come twice", TABLE,
     "if !less(&names[index - 1], &names[index]) {", "if less(&names[index], &names[index - 1]) {"),
    ("it doesn't sort the names", TABLE, "    names.sort_unstable();\n", ""),
    ("it doesn't sort the tensors", TABLE, "    spans.sort_unstable();\n", ""),
    ("it lets a file be too long", TABLE, "size - before == after", "size - before >= after"),
    ("it forgets the first 8 bytes", TABLE, "header_len.checked_add(8)", "header_len.checked_add(0)"),
    ("it takes `__metadata__` for a tensor", TABLE,
     "Phase::AfterMeta => *current = Vec::new(),", "Phase::AfterMeta => names.push(mem::take(current)),"),
    ("it keeps half of a tensor's size", TABLE, "size: before.size / 8", "size: before.size / 16"),
    ("it doesn't know F4", HEADER, "        1060 => Some(4),\n", ""),
    ("it lets a surrogate through", HEADER, "{ 0x9f } else { 0xbf }", "{ 0xbf } else { 0xbf }"),
    ("it reads `1 2` as 12", HEADER, "{ 0 } else { 2 }", "{ 0 } else { 1 }"),
    ("it takes white space inside a field's name", HEADER,
     "Phase::AfterName => state.at < 3 ||", "Phase::AfterName => state.at < 4 ||"),
    ("it takes white space inside a tensor's name", HEADER,
     "Phase::Open | Phase::Name | Phase::Kind", "Phase::Open | Phase::Kind"),
    ("it doesn't take a tab", HEADER, " || byte == b'\\t'", ""),
    ("it takes `__metadata__` twice", HEADER, "if state.meta != 0 {", "if state.meta > 1 {"),
    ("it takes a header of 100,000,001 bytes", HEADER, "100_000_000;", "100_000_001;"),
    ("it doesn't ask that the header is whole", HEADER,
     "    if reader.left == 1 && !is_last(state) {\n        return None;\n    }\n", ""),
    ("it lets half of a surrogate pair stand alone", HEADER,
     "Phase::Pair => only(byte == b'\\\\', state, Phase::PairU),", "Phase::Pair => text(state, byte),"),
    ("it takes a leading zero", HEADER, " || (state.digits > 0 && state.so_far == 0)", ""),
]  # fmt: skip

# ---- 4. Branches ----

# What the test never does, and why nothing can do it with a file that nobody changes
SMALL = "4 bytes give a number below 2^32"
NEVER_TAKEN: Dict[str, str] = {
    "header.rt: `state.at >= word.len() as u64` is true": "`at` starts at 0 again once the word is whole",
    "header.rt: `state.so_far >= 0x1000` is true": "three digits give at most 0xFFF",
    "header.rt: `?`, in `let more = (byte as u64).checked_mul(reader.weight)?;` returns": SMALL,
    "header.rt: `?`, in `let header_len = reader.header_len.checked_add(more)?;` returns": SMALL,
    "header.rt: `?`, in `let weight = reader.weight.checked_mul(256)?;` returns": SMALL,
    "main.rt: `back != 0` is true": "Linux goes back to the start of any input that has a length",
    "table.rt: `here < there` is false": "the names are sorted",
    "table.rt: `let` with `else` takes its `else`": "a header has at most 100,000,000 bytes",
    "table.rt: `before <= size` is false": "a file that is shorter ends before its header does",
}  # fmt: skip

TOKEN = re.compile(
    r"""(?P<skip>\s+|//[^\n]*)|b?"(?:[^"\\]|\\.)*"|b'(?:[^'\\]|\\.)'|\w+|=>|->|==|!=|<=|>=|&&|\|\||::|\.\.|."""
)
UNCOUNTED = re.compile(  # Of a program with counters. This knows no `if let`, for one, and would rather say so
    r"""(?:\b(?:if|while)|&&|\|\|)(?!\s*\(?crate::counters::is\()[^\n]*  # A condition
    |=>(?!\s*\{\ (?:crate::counters::is\(|let\ _\ =\ match\ )|\ unreachable!)[^\n]*  # An arm
    |(?<!\d\))\?[^\n]*
    |(?<![\s}])\s+else\s*\{(?!\ crate::counters::is\()[^\n]*  # Only the `else` of a `let` has no `}` before it""",
    re.VERBOSE,
)
# What the counting has to find: a function, and how many outcomes it has. None if it has to refuse it
KNOWN: List[Tuple[str, int | None]] = [
    ("fn f(x: u8) -> u8 { match x { 1 | 2 | 3 => 0, 4..=9 => 1, _ => 2 } }", 1 + 5),
    ("fn f(x: u8, y: bool) -> bool { let z = x < 3 || (y && x != 9); if z { return !y; } z }", 1 + 4 * 2 + 2),
    ("fn f(x: Option<u8>) -> Option<u8> { let y = x?.checked_add(1)?; Some(y) }", 1 + 2 * 2),
    ("fn f(x: (u8, u8)) -> u8 { let (1, y) = x else { return 0; }; while y > 7 {} y }", 1 + 2 + 2),
    ("fn f(x: S) -> u8 { let S { a: 0, b } = x else { return 0; }; b }", 1 + 2),
    ("fn f(x: Option<u8>) -> u8 { if let Some(y) = x { y } else { 0 } }", None),
    ("fn f(x: Option<u8>) -> u8 { x.map_or(0, |y| y / 2) }", None),
    ("fn f(x: Option<u8>) -> u8 { x.unwrap_or_else(|| 0) }", None),
    ("fn f(x: u8) -> u8 { match x { 1 | 2 if x > 1 => 0, _ => 1 } }", None),
    ("fn f(x: u8) -> u8 { match x / 2 { 1 | 2 => 0, _ => 1 } }", None),
]
CLOSES = {"(": ")", "[": "]", "{": "}"}
COMPARES = {"==", "!=", "<=", ">=", "<", ">"}
COUNTERS = """
use std::sync::atomic::{AtomicU8, Ordering};
static SEEN: [AtomicU8; SIZE] = [const { AtomicU8::new(0) }; SIZE];
pub fn is(number: usize, value: bool) -> bool {
    SEEN[number].fetch_or(if value { 1 } else { 2 }, Ordering::Relaxed);
    value
}
pub trait Counted {
    fn seen(self, number: usize) -> Self;
}
impl<T> Counted for Option<T> {
    fn seen(self, number: usize) -> Self {
        is(number, self.is_some());
        self
    }
}
impl<T, E> Counted for Result<T, E> {
    fn seen(self, number: usize) -> Self {
        is(number, self.is_ok());
        self
    }
}
pub fn report() {
    let all: String = SEEN.iter().map(|it| char::from(b'0' + it.load(Ordering::Relaxed))).collect();
    eprint!("{all}");
}
"""


class Token(NamedTuple):
    text: str
    start: int
    inside: List["Token"] | None = None  # Of a bracket. `text` is then the one that opens it
    end: int = 0


class Branch(NamedTuple):
    what: str
    line: str
    outcomes: Dict[int, str]  # By the counter's bit


def name_of(tokens: List[Token], at: int) -> str:
    """The function whose block this is."""
    return next(tokens[it + 1].text for it in range(at, -1, -1) if tokens[it].text == "fn")


class Counting:
    """Puts counters into rustc's copy of a program. Each branch gets one, and none changes what the program does."""

    def __init__(self) -> None:
        self.branches: List[Branch] = []

    def module(self, name: str, text: str) -> str:
        self.name, self.text = name, text
        self.added: List[Tuple[int, int, int, str]] = []  # Where, whether it closes, how long what it wraps is, and what
        tokens = self.brackets(self.tokens(text), 0, "")[0]
        for at, it in enumerate(tokens):
            if it.text == "{" and any(before.text == "fn" for before in self.back_to(tokens, at, {"{", ";", "}"})):
                mark = self.counter(f"`{name_of(tokens, at)}`", it.start, runs="is called")
                self.add(it.start + 1, f" let _ = {mark}, true);")
                self.block(it.inside)
        for where, _, _, added in sorted(self.added, reverse=True):
            text = text[:where] + added + text[where:]
        if missed := UNCOUNTED.search(re.sub(r"//[^\n]*", "", text)):
            raise cv.Refused(f"{name}.rt has a branch without a counter: {missed[0]!r}")
        return text if name == "main" else "use crate::counters::Counted as _;\n" + text

    def names(self) -> List[Dict[int, str]]:
        """Each branch's outcomes by their whole names. A line is only named where it takes one to tell them apart."""
        alike = Counter(it.what for it in self.branches)
        seen: Counter[str] = Counter()
        found = []
        for it in self.branches:
            name = it.what if alike[it.what] == 1 else f"{it.what}, in `{it.line}`"
            seen[name] += 1
            name += f" (number {seen[name]} there)" if seen[name] > 1 else ""
            found.append({bit: f"{name} {outcome}" for bit, outcome in it.outcomes.items()})
        return found

    @staticmethod
    def tokens(text: str) -> List[Token]:
        return [Token(it[0], it.start(), None, it.end()) for it in TOKEN.finditer(text) if not it["skip"]]

    def brackets(self, flat: List[Token], at: int, closing: str) -> Tuple[List[Token], int]:
        found = []
        while at < len(flat) and flat[at].text != closing:
            it = flat[at]
            if it.text in CLOSES:
                inside, at = self.brackets(flat, at + 1, CLOSES[it.text])
                it = Token(it.text, it.start, inside, flat[at].end)
            found.append(it)
            at += 1
        return found, at

    @staticmethod
    def back_to(tokens: List[Token], at: int, ends: set) -> List[Token]:
        start = at
        while start > 0 and tokens[start - 1].text not in ends:
            start -= 1
        return tokens[start:at]

    def add(self, where: int, text: str, closes: bool = False, length: int = 0) -> None:
        # What is added last comes first in the text. So of two at one place, the longer one's has to open first
        # and to close last, and what closes comes before what opens.
        self.added.append((where, 0 if closes else 1, length if closes else -length, text))

    def counter(self, what: str, at: int, runs: str = "", **outcomes: str) -> str:
        names = {1: runs} if runs else {1: outcomes["yes"], 2: outcomes["no"]}
        self.branches.append(Branch(f"{self.name}.rt: {what}", self.line_at(at), names))
        return f"crate::counters::is({len(self.branches) - 1}"

    def line_at(self, at: int) -> str:
        return self.text.splitlines()[self.text.count("\n", 0, at)].strip()

    def wrap(self, tokens: List[Token]) -> None:
        start, end = tokens[0].start, tokens[-1].end
        opening = self.counter(f"`{self.text[start:end]}`", start, yes="is true", no="is false")
        self.add(start, f"{opening}, ", length=end - start)
        self.add(end, ")", closes=True, length=end - start)

    def block(self, tokens: List[Token]) -> None:
        """Counters for what is between two brackets, and in the brackets inside."""
        part: List[Token] = []
        condition = False  # Whether `if` or `while` came before this part
        for at, it in enumerate([*tokens, Token(";", 0)]):
            ends = it.text in {",", ";", "=>", "=", "return", "if", "while", "else", "let", "match", "{", ":"}
            if not ends:
                part.append(it)
            if it.text in {"|", "||"} and len(part) == 1:
                raise cv.Refused(f"{self.name}.rt has a closure, which this doesn't count: {self.line_at(it.start)!r}")
            if it.text == "?":
                self.add(it.start, f".seen({self.question(it.start)})")
            if ends and part:
                self.conditions(part, condition)
                part = []
            if ends:
                condition = it.text in {"if", "while"}
            if it.inside is not None:
                before = self.back_to(tokens, at, {";", "{", "=>", ",", "match"})
                if it.text == "{" and at > len(before) and tokens[at - len(before) - 1].text == "match":
                    self.arms(it.inside, self.text[before[0].start : before[-1].end])
                self.block(it.inside)
                if it.text == "{" and at > 1 and tokens[at - 1].text == "else" and tokens[at - 2].text != "{":
                    self.let_else(next(word for word in reversed(tokens[:at]) if word.text == "let"), it, tokens[at + 1])

    def question(self, at: int) -> int:
        self.counter("`?`", at, yes="goes on", no="returns")
        return len(self.branches) - 1

    def conditions(self, part: List[Token], condition: bool) -> None:
        joints = [at for at, it in enumerate(part) if it.text in {"&&", "||"}]
        if not (joints or condition or any(it.text in COMPARES for it in part)):
            return
        for first, last in zip([0, *(at + 1 for at in joints)], [*joints, len(part)]):
            self.wrap(part[first:last])

    def arms(self, tokens: List[Token], value: str) -> None:
        at = 0
        while at < len(tokens):
            first = at
            while tokens[at].text != "=>":
                at += 1
            pattern = tokens[first:at]
            bars = [number for number, it in enumerate(pattern) if it.text == "|"]
            parts = zip([0, *(number + 1 for number in bars)], [*bars, len(pattern)])
            alternatives = [self.text[pattern[one].start : pattern[last - 1].end] for one, last in parts]
            if bars and (any(it.text == "if" for it in pattern) or not re.fullmatch(r"[\w.]+", value)):
                # The alternatives are told apart by one more `match` of the value
                raise cv.Refused(f"{self.name}.rt has an arm that this can't count: {self.line_at(pattern[0].start)!r}")
            at += 1
            start = tokens[at]
            if start.text != "{":
                while at + 1 < len(tokens) and tokens[at + 1].text != ",":
                    at += 1
            marks = [f"{self.counter(f'`{it}`', pattern[0].start, runs='is taken')}, true)" for it in alternatives]
            mark = marks[0]
            if bars:
                which = ", ".join(f"{it} => {{ {mark} }}" for it, mark in zip(alternatives, marks))
                mark = f"let _ = match {value} {{ {which}, _ => unreachable!() }}"
            self.add(start.start, f"{{ {mark}; ", length=tokens[at].end - start.start + 1)
            self.add(tokens[at].end, " }", closes=True, length=tokens[at].end - start.start + 1)
            at += 1
            if at < len(tokens) and tokens[at].text == ",":
                at += 1

    def let_else(self, let: Token, block: Token, semicolon: Token) -> None:
        mark = self.counter("`let` with `else`", let.start, yes="goes on", no="takes its `else`")
        self.add(block.start + 1, f" {mark}, false);")
        self.add(semicolon.end, f" {mark}, true);")


def check_counting() -> None:
    """Counting has to find each outcome of some small functions, and refuse those that it doesn't know how to count."""
    for text, outcomes in KNOWN:
        counting = Counting()
        try:
            counting.module("table", text)
            found = sum(len(it.outcomes) for it in counting.branches)
        except cv.Refused:
            found = None
        if found != outcomes:
            raise cv.Refused(f"the counting finds {found} outcomes, and there are {outcomes}: {text}")


def counting_program(place: Path) -> List[Dict[int, str]]:
    """Write the program with counters, for rustc alone. It writes them to its standard error as it ends."""
    counting, modules = Counting(), both.without_contracts(NAME, MODULES)
    both.write_program(place, modules)
    for name in MODULES:
        text = (place / "rust" / f"{name}.rs").read_text(encoding="utf-8").removesuffix(both.RUST_MAIN)
        start = re.match(r"(?://!?[^\n]*\n|\n)*", text).end()  # `//!` has to stay first
        text = text[:start] + counting.module(name, text[start:])
        if name == "main":
            text = text.replace("mod shim;\n", "mod counters;\nmod shim;\nuse counters::Counted as _;\n", 1)
            text += both.RUST_MAIN.replace(
                "std::process::exit(rattle_main() as i32)",
                "let status = rattle_main();\n    counters::report();\n    std::process::exit(status as i32)",
            )
        (place / "rust" / f"{name}.rs").write_text(text, encoding="utf-8")
    counters = COUNTERS.replace("SIZE", str(len(counting.branches)))
    (place / "rust" / "counters.rs").write_text(counters, encoding="utf-8")
    return counting.names()


def check_branches(place: Path) -> Dict[str, object]:
    """Run the program's own test on the counting copy, and list the branches that it never takes."""
    check_counting()
    names = counting_program(place)
    executable = place / "counting"
    words = ["--edition", "2024", "-O", "-A", "warnings", "-o", str(executable), str(place / "rust" / "main.rs")]
    built = both.run(["rustc", *words], 120)
    if built.status != 0:
        raise cv.Refused(f"the copy with counters doesn't build:\n{built.output[-2000:]}")
    test = [sys.executable, "-I", str(PROGRAM / "test_program.py"), str(executable)]
    done = subprocess.run(test, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    reports = done.stderr
    if done.returncode != 0 or not reports or len(reports) % len(names) or set(reports) - set("0123"):
        raise cv.Refused(f"the program's test fails with the copy that counts:\n{reports[-500:]}")
    seen = [0] * len(names)
    for at, it in enumerate(reports):
        seen[at % len(names)] |= int(it)
    never = [name for it, outcomes in zip(seen, names) for bit, name in outcomes.items() if not it & bit]
    return {
        "runs": len(reports) // len(names),
        "branches": sum(len(it) for it in names),
        "never taken": never,
        "never taken, but nothing says why": [it for it in never if it not in NEVER_TAKEN],
        "said to be never taken, but taken or gone": [it for it in NEVER_TAKEN if it not in never],
    }


# ---- 1. Damaged text ----

JUNK = [
    b"{", b"}", b"(", b"))", b"[[", b";", b"=>", b"->", b"::", b"&mut", b"*", b"!", b"?", b"..", b"..=", b"'a", b"b'", b'"',
    b"/*", b"*/", b"//", b"#!", b"#[", b"$x", b"\\", b"\xff\xfe", b"\x00", b"\xe2\x89", "≡".encode(), "λ".encode(), b"0x",
    b"1u65", b"99999999999999999999999999999999999999999", b"b'\\x80'", b"fn", b"let", b"match", b"else", b"loop", b"unsafe",
    b"self", b"Some", b"u8", b"as", b"where", b"impl", b"ensures {", b"requires", b"always io {", b"ghost", b"builtin # x",
    b"(" * 300, b"{" * 300, b"!" * 2000, b"if true {" * 200, b"&" * 500, b"a::" * 500 + b"b",
]  # fmt: skip


def damaged(rng: random.Random, text: bytes, spans: List[Tuple[int, int]]) -> bytes:
    """The text with one to three mistakes, in one of the places."""
    first, last = rng.choice(spans)
    part = text[first:last]
    for _ in range(rng.choice([1, 1, 2, 3])):
        words = [(it.start(), it.end()) for it in re.finditer(rb"\w+|[^\w\s]+", part)] or [(0, len(part))]
        (one, end), (other, other_end) = rng.choice(words), rng.choice(words)
        kind = rng.choice(["drop", "repeat", "replace", "junk", "junk", "cut", "byte"])
        if kind == "drop":
            part = part[:one] + part[end:]
        elif kind == "repeat":
            part = part[:end] + b" " + part[other:other_end] + part[end:]
        elif kind == "replace":
            part = part[:one] + part[other:other_end] + part[end:]
        elif kind == "junk":
            part = part[:one] + rng.choice(JUNK) + part[rng.choice([one, end]) :]
        elif kind == "cut":
            part = part[: rng.choice([one, end])]
        elif part:
            at = rng.randrange(len(part))
            part = part[:at] + bytes([rng.randrange(256)]) + part[at + 1 :]
    return text[:first] + part + text[last:]


def contracts_of(text: str) -> List[Tuple[int, int]]:
    """Where a module's contracts are, in bytes."""
    found = []
    for it in both.CLAUSE.finditer(text):
        depth, end = 1, it.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        found.append((len(text[: it.start()].encode()), len(text[:end].encode())))
    return found


class FrontEnd:
    """Rattle's steps on a changed copy of the program, with their real exit statuses."""

    def __init__(self, prover: cv.Prover) -> None:
        self.prover = prover
        self.below = [str(it) for it in prover.interfaces(["core", cv.LIBRARY_BELOW_PROGRAMS])]
        self.env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": cv.MALLOC_TUNING}

    def step(self, step: str, program: Path) -> Tuple[int | None, str, str | None]:
        if step == "theorem":
            below = cv.LIBRARY_BELOW_PROGRAMS
            return run_theorem_for_program_dir(self.prover, program, NAME, program, self.env, cv.antt_files, below, 300)
        words = [*(["--baseline"] if step == "object" else []), *self.below, program / "src" / "main.rt"]
        compiler, output = self.prover.compiler, program / f"made.{step}"
        return run_rattle_step_checked(compiler, self.prover.rattle, step, NAME, output, words, self.env, 60)

    def steps(self, name: str, text: bytes, steps: List[str]) -> Tuple[str, str]:
        """What becomes of the program with this text of a module: "taken", "refused by" a step, or "CRASHED in" it."""
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / NAME
            shutil.copytree(PROGRAM, program)
            (program / "src" / name).write_bytes(text)
            for step in steps:
                status, output, crash = self.step(step, program)
                if crash is not None:
                    return f"CRASHED in `{step}`", f"{crash}\n{output[:2000]}"
                if status != 0:
                    return f"refused by `{step}`", output
        return "taken", ""

    def damage(self, seed: str, contracts: bool) -> Tuple[str, str]:
        rng = random.Random(seed)
        name = rng.choice([HEADER, HEADER, TABLE, MAIN])
        text = (PROGRAM / "src" / name).read_bytes()
        spans = contracts_of(text.decode()) if contracts else [(0, len(text))]
        bad = damaged(rng, text, spans)
        what, output = self.steps(name, bad, ["interface", "object", *(["theorem"] if contracts else [])])
        if what == "taken":
            before, after = (it.decode("utf-8", errors="replace").splitlines() for it in (text, bad))
            changes = list(difflib.unified_diff(before, after, name, name, lineterm="", n=0))
            return what, "\n".join(changes)
        return what, f"{seed}: {output}\n{bad!r}"


# ---- 3. The program itself ----

OTHER_INPUTS = [
    (2, "a pipe", "printf x | {}"),
    (2, "no input", "{} <&-"),
    (2, "a folder", "{} </"),
    (2, "a file for writing only", '{} 0>"$HERE"/empty'),
    (1, "/dev/null", "{} </dev/null"),
    (1, "/dev/zero", "{} </dev/zero"),
]


def check_runs(place: Path, proved: Path, seed: int, files: int) -> Tuple[Counter, List[str]]:
    """Compare the answers to each file, and to what isn't an ordinary one."""
    test, rng = both.test_of(NAME), random.Random(f"{seed} files")
    executables = {"proved": proved, "unproved": place / "by_rattle", "rustc": place / "by_rustc"}
    statuses: Counter[int] = Counter()
    different: List[str] = []

    def compare(what: str, statuses_now: Dict[str, int]) -> None:
        statuses[statuses_now["proved"]] += 1
        if len(set(statuses_now.values())) > 1:
            different.append(f"{what}: {statuses_now}")

    for _ in range(files):
        content = test.random_file(rng)
        now = {name: both.run([str(it)], 30, content=content).status for name, it in executables.items()}
        compare(repr(content), now | {"grammar": 0 if test.accepted(content) else 1})
    for expected, what, words in OTHER_INPUTS:
        env = {"PATH": os.environ["PATH"], "HERE": str(place)}
        now = {
            name: subprocess.run(["bash", "-c", words.replace("{}", f"'{it}'")], env=env, timeout=30).returncode
            for name, it in executables.items()
            if name != "rustc" or what != "no input"  # Rust's own runtime opens `/dev/null` then
        }
        compare(what, now | {"expected": expected})
    return statuses, different


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Check Rattle's front end with {NAME}, and what its test reaches.")
    parser.add_argument("--work", type=Path, required=True, help="the folder of check_verdicts.py")
    parser.add_argument("--compiler", type=Path, help="the bootstrapped compiler, if you have it already")
    parser.add_argument("--seed", type=int, default=20261230)
    parser.add_argument("--damaged", type=int, default=600, help="how many damaged texts (default 600)")
    parser.add_argument("--contracts", type=int, default=100, help="how many damaged contracts (default 100)")
    parser.add_argument("--files", type=int, default=5000, help="how many random files (default 5000)")
    parser.add_argument("--report", type=Path, help="write the results to this file, as JSON")
    args = parser.parse_args(argv)
    findings: List[str] = []
    try:
        version = both.run(["rustc", "--version"], 20)
        if version.status != 0:
            raise cv.Refused("this needs rustc")
        run_self_tests("rustc")  # A compiler that dies in silence isn't taken for one that refuses
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(os.cpu_count()) as pool:
            for name in ("branches", "clean", "library"):
                (Path(directory) / name).mkdir()
            branches = check_branches(Path(directory) / "branches")
            for what in ("never taken, but nothing says why", "said to be never taken, but taken or gone"):
                findings += [f"{what}: {it}" for it in branches[what]]
            print(f"[4] {json.dumps(branches, ensure_ascii=False, indent=2)}", flush=True)

            prover = cv.make_prover(ROOT, args.compiler, args.work.resolve(), True)
            front_end = FrontEnd(prover)
            compilers, clean = both.Compilers(prover.compiler, Path(directory) / "library"), Path(directory) / "clean"
            both.write_program(clean, both.without_contracts(NAME, MODULES))
            for name in MODULES:  # Rattle gets the program as it is
                shutil.copyfile(PROGRAM / "src" / f"{name}.rt", clean / "rattle" / f"{name}.rt")
            for built in compilers.build(clean):
                if built.status != 0:
                    raise cv.Refused(f"the program doesn't build without its proofs:\n{built.output[-2000:]}")
            proved = prover.prove_program(PROGRAM)
            statuses, different = check_runs(clean, proved, args.seed, args.files)
            findings += different[:5]
            if min(statuses[it] for it in (0, 1)) * 10 < args.files:
                findings.append(f"the files are no longer varied enough: {statuses}")
            print(f"[3] exit statuses {dict(sorted(statuses.items()))}, {len(different)} different", flush=True)

            damage: Dict[str, Counter] = {}
            for kind, count in (("code", args.damaged), ("contracts", args.contracts)):
                seeds = [f"{args.seed} {kind} {number}" for number in range(count)]
                done = list(pool.map(lambda it: front_end.damage(it, kind == "contracts"), seeds))  # noqa: B023
                damage[kind] = Counter(what for what, _ in done)
                findings += [f"{what}: {output}" for what, output in done if what.startswith("CRASHED")]
                print(f"[1] damaged {kind}: {dict(damage[kind])}", flush=True)
            still_proved = [changes for what, changes in done if what == "taken"]  # Of the contracts, which come last
            print("\n".join(["[1] damaged contracts to look at, since they still have a proof:", *still_proved]), flush=True)

            wrong: Dict[str, str] = {}
            for what, name, right, bad in WRONG:
                text = (PROGRAM / "src" / name).read_text(encoding="utf-8")
                if text.count(right) != 1:
                    raise cv.Refused(f"{name} no longer has {right!r} just once")
                changed = text.replace(right, bad).encode()
                wrong[what] = front_end.steps(name, changed, ["interface", "object", "theorem"])[0]
                if wrong[what] != "refused by `theorem`":
                    findings.append(f"{what}: {wrong[what]}")
            print(f"[2] wrong versions: {dict(Counter(wrong.values()))}", flush=True)
    except (cv.Refused, OSError, ValueError, LookupError, AssertionError, subprocess.SubprocessError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1

    if args.report:
        result = {
            "seed": args.seed,
            "compiler_sha256": cv.sha256_of(prover.compiler),
            "rustc": version.output.strip(),
            "verdict_sha256": cv.sha256_of(proved),
            "damaged": {kind: dict(it) for kind, it in damage.items()},
            "damaged_contracts_with_a_proof": still_proved,
            "wrong_versions": wrong,
            "exit_statuses": dict(statuses),
            "branches": branches,
            "findings": findings,
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for finding in findings[:10]:
        print(f"[FAIL] {finding[:3000]}", file=sys.stderr)
    if findings:
        return 1
    print(
        f"[PASS] {NAME}: no crash on {args.damaged + args.contracts} damaged texts, no verdict for {len(WRONG)} wrong"
        f" versions, no difference on {args.files} files and {len(OTHER_INPUTS)} other inputs, and its test takes each"
        " branch that can be taken."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
