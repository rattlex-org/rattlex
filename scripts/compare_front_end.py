#!/usr/bin/env python3
"""
Compare Rattle's front end with rustc: the same text to both compilers, and the same inputs to what they make.

`fuzz_slice_guard_frontend.py` finds a front end that crashes or admits wrong code under a proof. This finds one
that misreads a program, which no proof can catch: a theorem is about the MIR that the front end made. rustc shares
no code with it.

  1. Mutations of `slice_guard` and of `safetensors_check` in `verified_libs/`, without their contracts, since rustc
     has none (accept/refuse + runtime). The first gets its arguments, and the second a file as its input.
  2. Random functions in expression/control-flow constructs: unparenthesized operator precedence, casts, shadowing,
     labeled loops with `break`/`continue`, `match` with ranges, guards and `@`-bindings, `matches!`, nested functions,
     and 5 kinds of `macro_rules!` (hygiene, token-trees, variadic recursion).
  3. Variants of a structured-type template (one parameterized template with 3 structural shapes): `struct`, `enum`,
     `Option`, `Result`, `&[u8]` slices, `checked_*`/`saturating_*`/`wrapping_*`, signed `i64` arithmetic/shifts,
     bit intrinsics (`rotate_left`, `rotate_right`, `count_ones`, `leading_zeros`), and tuples, comparing full stdout
     and exit status.
  4. Controls, in which Rattle alone gets a changed text, as if it had misread it. One `^` is changed to `|` in some
     Category 2 functions: rustc gets the changed text too, to tell where it makes a difference, and the comparison must
     detect all of those. In each of the four arms of a `match` in Category 3, and in one operator or literal of
     `safetensors_check`, it must detect at least a quarter.

What counts as a finding is a different exit status or stdout at some input, a crash of the compiler, or a program
that Rattle refuses and rustc takes. Programs that only rustc refuses are just counted, since Rattle allows a few
things more.

Plain Rattle checks no overflow, division by zero, shift or index at run time, and asks for a proof instead. So an
input at which rustc's executable panics (via `-C overflow-checks=on` + abort hook) is left out, as is one at which
it doesn't end in time.

CI doesn't run this. It is run by hand before a release, and needs `rustc` 1.85 or later:

  python3 -I scripts/compare_front_end.py --work ~/.cache/rattlex-verdicts
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_verdicts import Refused, check_compiler, download_compiler, sha256_of  # noqa: E402

PROGRAMS = ROOT / "verified_libs"
# Each crate of the library, after those that it needs
LIBRARY: Dict[str, List[str]] = {
    "core": [],
    "os": ["core"],
    "access": ["core", "os"],
    "global": ["core"],
    "heap": ["core", "os", "access"],
    "alloc": ["core", "global"],
    "std": ["core", "os", "access", "global", "heap", "alloc"],
}
WORD = 1 << 64
FUNCTIONS_IN_A_PROGRAM = 15
STRUCTURED_VECTORS_PER_PROG = 30
PROGRAMS_FOR_AN_ARM = 20  # Of the structured template, with a misreading of one arm
MOST_ENDLESS_RUNS = 2  # Of one program. Then its other inputs are left out too
PANICKED = -6  # SIGABRT, from the hook below, so that no exit status of a program can be taken for it
ARMS_OF_TEMPLATE = {  # What a misreading of each arm of `structured_program`'s last `match` would change
    "Ok(Tag::Zero)": ("=> 11u64", "=> 12u64"),
    "Ok(Tag::One(_))": ("v.wrapping_add(23u64)", "v.wrapping_add(24u64)"),
    "Ok(Tag::Pair(_, _))": ("(m as u64) << 16", "(m as u64) << 17"),
    "Err(_)": ("wrapping_mul(257u64)", "wrapping_mul(256u64)"),
}
SHIM = """\
//! What the programs use of Rattle's `std`, for rustc.
pub struct Args(Vec<Vec<u8>>, usize);
pub fn args() -> Args {
    use std::os::unix::ffi::OsStringExt;
    Args(std::env::args_os().map(|it| it.into_vec()).collect(), 0)
}
impl Args {
    pub fn next_bytes(&mut self) -> Option<&[u8]> {
        self.1 += 1;
        self.0.get(self.1 - 1).map(|it| &it[..])
    }
}

#[derive(Clone, Copy)]
pub struct Errno(pub u16);
fn error() -> u16 {
    std::io::Error::last_os_error().raw_os_error().unwrap() as u16
}
mod c {
    unsafe extern "C" {
        pub fn lseek(file: i32, to: i64, whence: i32) -> i64;
        pub fn read(file: i32, buffer: *mut u8, size: usize) -> isize;
    }
}
pub fn read(file: u32, buffer: &mut [u8]) -> Result<usize, Errno> {
    let count = unsafe { c::read(file as i32, buffer.as_mut_ptr(), buffer.len()) };
    if count < 0 { Err(Errno(error())) } else { Ok(count as usize) }
}
pub mod linux {
    pub fn lseek(file: u32, to: usize, whence: u32) -> isize {
        let at = unsafe { super::c::lseek(file as i32, to as i64, whence as i32) };
        if at < 0 { -(super::error() as isize) } else { at as isize }
    }
}
"""
RUST_MAIN = """
fn main() {
    std::panic::set_hook(Box::new(|_| std::process::abort()));
    std::process::exit(rattle_main() as i32)
}
"""


class Ran(NamedTuple):
    status: int | None  # None if it didn't end in time
    output: str


class Input(NamedTuple):
    arguments: List[str]
    content: bytes | None = None  # Of the file that is its standard input, if it reads one

    def __str__(self) -> str:
        return str(self.arguments if self.content is None else self.content)


def run(command: List[str], seconds: int, folder: Path = ROOT, content: bytes | None = None) -> Ran:
    env = {name: os.environ[name] for name in ("PATH", "HOME", "RUSTUP_HOME", "CARGO_HOME") if name in os.environ}
    with tempfile.TemporaryFile() if content is not None else open(os.devnull, "rb") as stdin:
        if content is not None:
            stdin.write(content)
            stdin.seek(0)
        try:
            done = subprocess.run(
                command, cwd=folder, env=env | {"LC_ALL": "C"}, timeout=seconds,
                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return Ran(None, "it didn't end in time")
    return Ran(done.returncode, done.stdout.decode("utf-8", errors="replace"))


def run_split_io(command: List[str], seconds: int) -> Tuple[int | None, bytes]:
    env = {name: os.environ[name] for name in ("PATH", "HOME", "RUSTUP_HOME", "CARGO_HOME") if name in os.environ}
    try:
        done = subprocess.run(
            command, env=env | {"LC_ALL": "C"}, timeout=seconds,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return None, b""
    return done.returncode, done.stdout


def for_rustc(text: str) -> str:
    """The root module's text, with a `main`, `Args` and system calls for rustc. The rest stays as it is."""
    for old, new in (
        ("#![total]\n", ""),
        ("#![never_panics]\n", ""),
        ("use std::env::{self, Args};", "mod shim;\nuse shim::{self as env, Args};"),
        ("use std::io::{self, Errno};\nuse std::os::linux;", "mod shim;\nuse shim::{self as io, Errno, linux};"),
        # Only here. rustc has to refuse one that a mutation has put where no attribute may stand
        ("#[never_panics]\nfn main() -> u8", "fn main() -> u8"),
        ("fn main() -> u8", "fn rattle_main() -> u8"),
    ):
        text = text.replace(old, new)
    return text + RUST_MAIN


class Compilers:
    def __init__(self, rattle: Path, folder: Path) -> None:
        self.rattle, self.folder = str(rattle), folder
        self.stdlib_objects: List[str] = []
        # Precompile core..std interfaces and baseline objects once so each program link takes ~0.12s.
        for crate, needed in LIBRARY.items():
            words = ["--library-crates", crate, "--crate-name", crate, *self.interfaces_of(needed)]
            for step, extra in (("interface", []), ("codegen-interface", []), ("object", ["--baseline"])):
                output = folder / f"{crate}.{step}"
                made = self.run_rattle(step, *extra, *words, "--output", str(output), f"library/{crate}/src/lib.rt")
                if made.status != 0:
                    raise Refused(f"the `{step}` step of `{crate}` ended with {made.status}:\n{made.output}")
            self.stdlib_objects.append(str(folder / f"{crate}.object"))

    def interfaces_of(self, crates: List[str]) -> List[str]:
        steps = ("interface", "codegen-interface")
        return [word for it in crates for step in steps for word in (f"--{step}", str(self.folder / f"{it}.{step}"))]

    def run_rattle(self, *words: str) -> Ran:
        return run([self.rattle, *words], 60, ROOT / "rattle")

    def check(self, place: Path) -> Tuple[Ran, Ran]:
        """Whether each compiler takes the program: 0 if so, and 1 if it refuses."""
        used = self.interfaces_of(["core", "std"])
        words = ["--crate-name", "program", "--output", str(place / "object"), *used, str(place / "rattle" / "main.rt")]
        by_rattle, by_rustc = self.run_rattle("object", "--baseline", *words), self.run_rustc(place, "metadata", "checked")
        # rustc refuses some programs only once it makes their code, as one with an array of 2^64 - 1 bytes
        if by_rattle.status == 1 and by_rustc.status == 0:
            by_rustc = self.run_rustc(place, "link", "checked")
        return by_rattle, by_rustc

    def run_rustc(self, place: Path, emit: str, output: str) -> Ran:
        words = ["--edition", "2024", "--emit", emit, "-C", "overflow-checks=on", "-C", "opt-level=1", "-A", "warnings"]
        # These would refuse a program for what it does at run time, where an input is left out instead
        for lint in ("arithmetic_overflow", "unconditional_panic"):
            words += ["-A", lint]
        return run(["rustc", *words, "-o", str(place / output), str(place / "rust" / "main.rs")], 60)

    def build_rattle_exe(self, place: Path) -> Ran:
        obj = place / "program.object"
        exe = place / "by_rattle"
        used = self.interfaces_of(["core", "std"])
        comp = self.run_rattle(
            "object", "--baseline", "--crate-name", "program", "--output", str(obj), *used, str(place / "rattle" / "main.rt")
        )
        if comp.status != 0:
            return comp
        linked = self.run_rattle(
            "link", "--unproved", "--library-crates", ",".join(LIBRARY), "--crate-name", "program",
            "--output", str(exe), *self.stdlib_objects, str(obj),
        )  # fmt: skip
        if linked.status == 0 and exe.is_file():
            exe.chmod(0o755)
        return linked

    def build(self, place: Path) -> Tuple[Ran, Ran]:
        return self.build_rattle_exe(place), self.run_rustc(place, "link", "by_rustc")


def write_program(
    place: Path, modules: Dict[str, str], for_rattle: Dict[str, str] | None = None, wrap_main: bool = True
) -> None:
    """Write a program for both compilers. `for_rattle` is a control's text, which only Rattle gets."""
    for folder in ("rattle", "rust"):
        (place / folder).mkdir()
    for name, text in modules.items():
        (place / "rattle" / f"{name}.rt").write_text((for_rattle or modules)[name], encoding="utf-8")
        rust_text = for_rustc(text) if (wrap_main and name == "main") else text
        (place / "rust" / f"{name}.rs").write_text(rust_text, encoding="utf-8")
    if wrap_main:
        (place / "rust" / "shim.rs").write_text(SHIM, encoding="utf-8")


class Compared(NamedTuple):
    runs: int
    left_out: int
    differences: List[str]


def compare_runs(place: Path, inputs: List[Input], most: int = 1 << 30) -> Compared:
    runs, endless, differences = 0, 0, []
    for it in inputs:
        if endless == MOST_ENDLESS_RUNS or len(differences) == most:
            break
        rust = run([str(place / "by_rustc"), *it.arguments], 1, content=it.content).status
        endless += rust is None
        if rust in (None, PANICKED):
            continue
        rattle = run([str(place / "by_rattle"), *it.arguments], 10, content=it.content).status
        runs += 1
        if rattle != rust:
            differences.append(f"{it}: {rust} by rustc, and {rattle} by Rattle")
    return Compared(runs, len(inputs) - runs, differences)


# ---- 1. Mutations of RattleX's programs ----

OPERATORS = "== != <= < >= > + - * / % && || & | ^ << >>".split()
LITERALS = [
    "0", "1", "2", "7", "10", "64", "255", "0x1F", "0b101", "1_0", "u64::MAX", "b'0'", "b'9'", "(1 << 3)", "!0",
    "0u64", "3 ^ 1 | 4 & 6",
]  # fmt: skip
OPERATOR = r"(?<= )(==|!=|<=|>=|<|>|\+|-|\*|%|&&|\|\|)(?= )"
LITERAL = r"\b[0-9]+(u64)?\b|b'.'"
CLAUSE = re.compile(r"^ *(?:requires|ensures|always)\b[^\n{]*\{", re.MULTILINE)


class Subject(NamedTuple):
    """A program of `verified_libs/`. Its modules' names come as often as they should be mutated."""

    name: str
    modules: List[str]
    values: Dict[str, List[str]]
    inputs: Callable[[random.Random], List[Input]]


def without_contracts(program: str, modules: List[str]) -> Dict[str, str]:
    found = {}
    for name in sorted(set(modules)):
        text = original = (PROGRAMS / program / "src" / f"{name}.rt").read_text(encoding="utf-8")
        while it := CLAUSE.search(text):
            depth, end = 1, it.end()
            while depth:
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                end += 1
            text = text[: it.start()] + text[end:].removeprefix("\n")
        if text == original:
            raise Refused(f"{program}'s {name}.rt has no contract that this can find")
        found[name] = text
    return found


def replace_one(rng: random.Random, text: str, pattern: str, new) -> str:
    """Replace a random match of the pattern, from the first function on."""
    found = [it for it in re.finditer(pattern, text) if it.start() > text.index("fn ")]
    if not found:
        return text
    it = rng.choice(found)
    return text[: it.start()] + new(it[0]) + text[it.end() :]


def other_value(rng: random.Random, values: List[str], old: str) -> str:
    last = old.split(".")[0]
    return rng.choice([
        rng.choice(values), f"!{old}", f"{old} ^ 1", f"{old} & 7 | 8", f"{old}.wrapping_add(1)", f"({old} >> 1)",
        f"{old} | {rng.choice(values)}", f"{{ let {last} = {old}; {last} }}",
    ])  # fmt: skip


def mutate(rng: random.Random, subject: Subject, modules: Dict[str, str]) -> Dict[str, str]:
    modules = dict(modules)
    for _ in range(rng.choice([1, 1, 2, 2, 3])):
        name = rng.choice(subject.modules)
        text = modules[name]
        kind = rng.choice("operator operator literal value value parenthesis drop repeat swap".split())
        if kind == "operator":
            text = replace_one(rng, text, OPERATOR, lambda _: rng.choice(OPERATORS))
        elif kind == "literal":
            text = replace_one(rng, text, LITERAL, lambda _: rng.choice(LITERALS))
        elif kind == "value":
            longest_first = sorted(subject.values[name], key=len, reverse=True)
            pattern = "|".join(rf"(?<![\w.]){re.escape(it)}(?![\w(.])" for it in longest_first)
            text = replace_one(rng, text, pattern, lambda old: other_value(rng, subject.values[name], old))
        elif kind == "parenthesis":
            text = replace_one(rng, text, r"[()]", lambda _: rng.choice(["", "((", "))"]))
        else:
            lines = text.splitlines(keepends=True)
            first = next(at for at, line in enumerate(lines) if "fn " in line)
            one, other = rng.randrange(first, len(lines)), rng.randrange(first, len(lines))
            if kind == "drop":
                del lines[one]
            elif kind == "repeat":
                lines.insert(other, lines[one])
            else:
                lines[one], lines[other] = lines[other], lines[one]
            text = "".join(lines)
        modules[name] = text
    return modules


def inputs_of_slice_guard(rng: random.Random) -> List[Input]:
    fixed = [
        "4096 16 8 8 8192 16 8 8", "4096 16 8 8 4200 16 8 8", "1 2", "x x x x x x x x", "0 0 1 1 0 0 1 1",
        "09 9 9 1 90 9 1 2", "8 8 8 8 8 8 8 8 8", "8 1 8 8 16 1 8 8", "16 1 8 8 8 1 8 8", "9 1 1 8 16 1 8 8",
        "0 1 1 1 16 1 8 8", "8 1 1 3 16 1 8 8", f"{WORD - 8} 2 8 8 16 1 8 8", f"8 {WORD // 2} 2 8 16 1 8 8",
        f"{WORD} 1 1 1 2 1 1 1", " 1 1 1 2 1 1 1",
    ]  # fmt: skip
    edges = [0, 1, 2, 3, 4, 7, 8, 9, 16, 32, 64, 100, 4096, WORD - 1, WORD - 16]
    number = lambda: str(rng.choice([*edges, rng.randrange(WORD), rng.randrange(300)]))  # noqa: E731
    return [Input(it.split(" ")) for it in fixed] + [Input([number() for _ in range(8)]) for _ in range(14)]


@lru_cache(maxsize=None)
def test_of(program: str):
    """The program's own test, which has good and bad inputs for it."""
    spec = importlib.util.spec_from_file_location(f"test_of_{program}", PROGRAMS / program / "test_program.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inputs_of_safetensors_check(rng: random.Random) -> List[Input]:
    test = test_of("safetensors_check")
    return [Input([], content) for _, _, content in test.EXAMPLES] + [Input([], test.random_file(rng)) for _ in range(20)]


SUBJECTS = [
    Subject(
        "slice_guard",
        ["main", "guard", "guard"],
        {
            "guard": [
                "slice.ptr", "slice.elem_count", "slice.elem_size", "slice.align", "source.ptr", "target.ptr",
                "source_len", "target_len", "byte_len", "source", "target",
            ],
            "main": [
                "value", "index", "byte", "ptr", "elem_count", "elem_size", "align", "source", "target", "text.len()",
            ],
        },
        inputs_of_slice_guard,
    ),
    Subject(
        "safetensors_check",
        ["header", "header", "header", "table", "table", "main"],
        {
            "header": [
                "state.at", "state.so_far", "state.digits", "state.size", "state.more", "state.low", "state.high",
                "state.value", "state.half", "state.meta", "reader.came", "reader.weight", "reader.header_len",
                "reader.left", "byte", "code", "digit", "it",
            ],
            "table": [
                "before.begin", "before.so_far", "before.size", "it.first", "it.after", "it.size", "end", "index", "here",
                "there", "header_len", "after", "before", "size", "names.len()", "spans.len()", "bytes.len()",
            ],
            "main": ["size", "back", "count", "after", "reader.header_len"],
        },
        inputs_of_safetensors_check,
    ),
]  # fmt: skip


# ---- 2. Random functions (precedence, shadowing, labeled loops, match, macros) ----


class Function:
    """A random function of two `u64`. `scope` lists the variables that an expression can use."""

    def __init__(self, seed: str, name: str) -> None:
        self.rng, self.names, self.macros = random.Random(seed), 0, []
        body = self.block(["a", "b"], 3)
        self.text = "".join(f"{it}\n" for it in self.macros) + f"fn {name}(a: u64, b: u64) -> u64 {{ {body} }}\n"

    def new(self, start: str) -> str:
        self.names += 1
        return f"{start}{self.names}"

    def variable(self, scope: List[str]) -> str:
        """A name for a new variable, which often shadows another."""
        return self.rng.choice(scope) if self.rng.random() < 0.45 else self.new("v")

    def bit_operator(self) -> str:
        return self.rng.choice(["^", "|", "&"])

    def comparison(self) -> str:
        return self.rng.choice(["==", "!=", "<", ">", "<=", ">="])

    def number(self, scope: List[str], depth: int) -> str:
        rng = self.rng
        below = lambda: self.number(scope, depth - 1)  # noqa: E731
        small = lambda: f"({below()} & 1023)"  # noqa: E731
        kind = rng.randrange(20 if depth > 0 else 3)
        if kind <= 1:
            return rng.choice(scope)
        if kind == 2:
            return rng.choice("0 1 2 3 5 7 0xFF 0b1011 1_000 255 0o17 9u64 u64::MAX 4096".split())
        if kind <= 6:  # With no parentheses, so that the precedence counts
            return f"{below()} {self.bit_operator()} {below()}"
        if kind == 7:
            return f"{below()} {rng.choice(['<<', '>>'])} ({below()} & 63)"
        if kind == 8:
            return f"{below()} >> {rng.randrange(1, 9)} {self.bit_operator()} {below()}"
        if kind == 9:
            return f"({below()}).{rng.choice(['wrapping_add', 'wrapping_mul', 'wrapping_sub'])}({below()})"
        if kind == 10:
            return f"{small()} {rng.choice('+*')} {small()} {rng.choice('+*^&|')} {small()}"
        if kind == 11:
            return f"({below()} | 1024) - {small()} {rng.choice('-/%*')} {rng.randrange(1, 4)}"
        if kind == 12:
            return f"({below()}) {rng.choice('%/')} ({below()} | 1)"
        if kind == 13:
            return f"!({below()})"
        if kind == 14:
            yes, no = self.block(scope, depth - 1), self.block(scope, depth - 1)
            return f"(if {self.condition(scope, depth - 1)} {{ {yes} }} else {{ {no} }})"
        if kind == 15:
            return f"({{ {self.block(scope, depth - 1)} }})"
        if kind == 16:
            return rng.choice(["({}) as u64", "u64::from({})"]).format(self.condition(scope, depth - 1))
        if kind == 17:
            part = f"({below()}, {below()}, {below()}).{rng.randrange(3)}"
            return rng.choice([f"(({below()}) & 255) as u8 as u64", part])
        return self.match(scope, depth - 1) if kind == 18 else self.macro(scope, depth - 1)

    def condition(self, scope: List[str], depth: int) -> str:
        below = lambda: self.condition(scope, depth - 1)  # noqa: E731
        kind = self.rng.randrange(9) if depth > 0 else 0
        if kind <= 3:
            sides = [self.number(scope, depth - 1) for _ in range(2)]
            one, other = (f"({it})" if it.endswith("as u64") else it for it in sides)  # `as u64 <` begins generics
            return f"{one} {self.comparison()} {other}"
        if kind <= 5:
            return f"{below()} {self.rng.choice(['&&', '||'])} {below()}"
        if kind == 6:
            return f"{below()} || {below()} && {below()}"
        return f"!({below()})" if kind == 7 else f"matches!({self.number(scope, 0)}, {self.pattern()})"

    def pattern(self) -> str:
        it = self.rng.randrange(9)
        return self.rng.choice([
            f"{it}", f"{it}..={it + 4}", f"{it} | {it + 2} | {it + 5}", f"{it}..={it + 1} | {it + 7}", f"{it}..",
            f"0..={it}", f"{it}..{it + 3}",
        ])  # fmt: skip

    def block(self, scope: List[str], depth: int) -> str:
        scope = list(scope)
        lines = [self.statement(scope, depth) for _ in range(self.rng.randrange(3))]
        return " ".join([*lines, self.number(scope, depth)])

    def statement(self, scope: List[str], depth: int) -> str:
        """A `let`, with what comes before it. It adds its variables to the scope."""
        rng, value, below = self.rng, self.number(scope, depth), depth - 1
        kind = rng.randrange(9)
        if kind <= 2:
            name = self.variable(scope)
            text = f"let {name}: u64 = {value};"
        elif kind == 3:
            name, change = self.new("m"), f"{self.bit_operator()}= {self.number(scope, below)}"
            text = f"let mut {name}: u64 = {value}; if {self.condition(scope, below)} {{ {name} {change}; }}"
        elif kind == 4:
            name, other = self.variable(scope), self.new("p")
            text = f"let ({name}, {other}): (u64, u64) = ({value}, {self.number(scope, below)});"
            scope.append(other)
        elif kind == 5:
            step, name = self.new("i"), self.new("t")
            inner = [*scope, step, name]
            leave = f"if {self.condition(inner, 0)} {{ {rng.choice(['continue', 'break'])}; }}"
            body = f"{name} = {name} {self.bit_operator()} ({self.number(inner, below)});"
            text = f"let (mut {step}, mut {name}): (u64, u64) = (0, {value});"
            text += f" while {step} < {rng.randrange(1, 6)} {{ {step} += 1; {leave} {body} }}"
        elif kind == 6:
            step, name, label = self.new("i"), self.new("t"), self.new("'l")
            inner = [*scope, step]
            leave = f"loop {{ if {self.condition(inner, 0)} {{ break {label} {self.number(inner, below)}; }} break; }}"
            last = f"if {step} > {rng.randrange(1, 5)} {{ break {step} ^ 3; }}"
            text = f"let {name}: u64 = {{ let mut {step}: u64 = 0; {label}: loop {{ {step} += 1; {leave} {last} }} }};"
        elif kind == 7:
            name, one, other = self.variable(scope), self.number(scope, 0), self.number(scope, 0)
            arms = f"Some(it) => it ^ ({self.number(scope, below)}), None => {value}"
            text = f"let {name}: u64 = match ({one}).checked_sub({other}) {{ {arms} }};"
        else:
            function, parameter, argument = self.new("g"), rng.choice([scope[0], "x"]), self.number(scope, 0)
            name = self.variable(scope)
            text = f"fn {function}({parameter}: u64) -> u64 {{ {self.number([parameter], below)} }}"
            text += f" let {name}: u64 = {function}({argument});"
        scope.append(name)
        return text

    def match(self, scope: List[str], depth: int) -> str:
        arms = []
        for _ in range(self.rng.randrange(1, 4)):
            kind, name = self.rng.randrange(4), self.new("n")
            inner = [*scope, name]
            if kind == 0:
                arms.append(f"{self.pattern()} => {self.number(scope, depth)}")
            elif kind == 1:
                arms.append(f"{name} @ ({self.pattern()}) => {self.number(inner, depth)}")
            elif kind == 2:
                arms.append(f"{name} if {self.condition(inner, 0)} => {self.number(inner, depth)}")
            else:
                arms.append(f"{self.pattern()} if {self.condition(scope, 0)} => {{ {self.block(scope, depth)} }}")
        return f"(match {self.rng.choice(scope)} % 13 {{ {', '.join(arms)}, _ => {self.number(scope, depth)} }})"

    def macro(self, scope: List[str], depth: int) -> str:
        """A macro and a call of it, where the grouping of its arguments or the hygiene of a name counts."""
        name, value, other = self.new("macro_"), self.number(scope, depth), self.number(scope, 0)
        one, two, seen = self.bit_operator(), self.bit_operator(), scope[0]
        rules, arguments = self.rng.choice([
            (f"($a:expr, $b:expr) => {{ $a {one} $b {two} 5 }};", f"{value}, {other}"),
            (f"($a:expr) => {{ {{ let {seen}: u64 = 77; {seen} {one} $a {two} {seen} }} }};", value),
            (f"($($a:tt)*) => {{ $($a)* {one} 6 }};", value),
            (f"() => {{ 9 }}; ($a:expr $(, $r:expr)*) => {{ $a {one} {name}!($($r),*) }};", f"{value}, {other}, 3"),
            (f"($i:ident, $a:expr) => {{ {{ let $i: u64 = $a; $i {one} 3 }} }};", f"{seen}, {value}"),
        ])  # fmt: skip
        self.macros.append(f"macro_rules! {name} {{ {rules} }}")
        return f"({name}!({arguments}))"


def program_of(functions: Dict[int, str], base: str) -> Dict[str, str]:
    """A program that calls one of the functions: its arguments are which, and two numbers."""
    reading = base[base.index("/// A decimal number") : base.index("fn next_slice")]
    arms = " ".join(f"{number} => f{number}(a, b)," for number in functions)
    folded = " ^ ".join(["r", *(f"r >> {shift}" for shift in range(8, 64, 8))])
    return {
        "main": f"""\
#![total]
use std::env::{{self, Args}};
{reading}
{"".join(functions.values())}
fn main() -> u8 {{
    let mut arguments = env::args();
    let _path = arguments.next_bytes();
    let Some(which) = next_number(&mut arguments) else {{ return 1; }};
    let Some(a) = next_number(&mut arguments) else {{ return 2; }};
    let Some(b) = next_number(&mut arguments) else {{ return 3; }};
    let r: u64 = match which {{ {arms} _ => 0 }};
    (({folded}) & 255) as u8
}}
"""
    }


def inputs_of_functions(rng: random.Random, functions: Dict[int, str]) -> List[Input]:
    pairs = [(0, 0), (1, 2), (5, 3), (WORD - 1, 1), (7, WORD - 1), (255, 256)]
    pairs += [(rng.randrange(WORD), rng.randrange(WORD)) for _ in range(5)]
    pairs += [(rng.randrange(40), rng.randrange(40)) for _ in range(9)]
    return [Input([str(number), str(a), str(b)]) for number in functions for a, b in pairs]


# ---- 3. Variants of a structured-type template (struct, enum, Option/Result, &[u8], i64, bit intrinsics) ----


def structured_program(seed: str, vectors: int = STRUCTURED_VECTORS_PER_PROG) -> str:
    rng = random.Random(seed)
    k1 = rng.randrange(1, 1 << 32)
    k2 = rng.randrange(1, 1 << 32)
    k3 = rng.randrange(1, 63)
    k4 = rng.randrange(1, 255)
    c_mod = rng.choice([3, 5, 7, 11, 13, 17, 31, 64, 127, 251])
    op_a = rng.choice(["wrapping_add", "wrapping_sub", "wrapping_mul", "saturating_add", "saturating_sub"])
    op_b = rng.choice(["wrapping_add", "wrapping_sub", "wrapping_mul", "saturating_add", "saturating_sub"])
    bit_op = rng.choice(["^", "&", "|"])
    cmp_op = rng.choice(["<", "<=", ">", ">=", "==", "!="])
    use_signed = rng.choice([True, False])

    edge_u64 = [0, 1, 2, 7, 63, 64, 255, 4096, (1 << 31) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, WORD - 2, WORD - 1]
    inputs = []
    for j in range(vectors):
        a = rng.choice(edge_u64) if j < 10 else rng.randrange(0, WORD)
        b = rng.choice(edge_u64) if j < 10 else rng.randrange(0, WORD)
        c = rng.choice([0, 1, 31, 32, 63, 64, 127, rng.randrange(0, 1 << 16)])
        d = rng.randrange(0, 256)
        inputs.append((a, b, c, d))

    signed_snippet = (
        f"let s1 = (a as i64).wrapping_sub(b as i64);\n"
        f"    let s2 = (s1.wrapping_mul({rng.choice([-7, -3, -1, 3, 5, 11])}i64)).wrapping_shr((c & 63) as u32);\n"
        f"    acc = acc.wrapping_add(s2 as u64);\n"
        if use_signed
        else f"let sh = a.rotate_left((c & 63) as u32) ^ b.rotate_right(((c + {k3}) & 63) as u32);\n"
             f"    acc = acc.wrapping_add(sh);\n"
    )
    vec_lines = "\n".join(f'    println!("{{}}", run_case({a}u64, {b}u64, {c}u32, {d}u8));' for a, b, c, d in inputs)
    return f"""\
#[derive(Clone, Copy)]
enum Tag {{
    Zero,
    One(u64),
    Pair(u64, u8),
}}

#[derive(Clone, Copy)]
struct State {{
    x: u64,
    y: u64,
    flag: bool,
}}

fn step(st: &mut State, k: u64) -> Option<u64> {{
    let v = st.x.{op_a}(k);
    st.x = v {bit_op} st.y.wrapping_add({k1}u64);
    st.y = st.y.{op_b}(v.wrapping_shr({k3 % 31 + 1}u32));
    st.flag = !st.flag ^ (st.x {cmp_op} st.y);
    if st.flag {{
        st.x.checked_add(st.y & 0xFFFF)
    }} else {{
        st.x.checked_mul((k & 0xFF) + 1)
    }}
}}

fn classify(a: u64, d: u8) -> Result<Tag, u8> {{
    if (d as u64) % {c_mod} == 0 {{
        Err(d.wrapping_add({k4}u8))
    }} else if a.is_power_of_two() {{
        Ok(Tag::Zero)
    }} else if (a & 1) == 0 {{
        Ok(Tag::One(a.wrapping_add({k2}u64)))
    }} else {{
        Ok(Tag::Pair(a ^ {k1}u64, d))
    }}
}}

fn slice_mix(bytes: &[u8]) -> u64 {{
    let mut h: u64 = 0x9e3779b97f4a7c15;
    let mut i = 0;
    while i < bytes.len() {{
        h = h.wrapping_mul(31).wrapping_add(bytes[i] as u64);
        i += 1;
    }}
    h
}}

fn run_case(a: u64, b: u64, c: u32, d: u8) -> u64 {{
    let mut st = State {{ x: a, y: b, flag: (d & 1) != 0 }};
    let mut acc: u64 = (a.count_ones() as u64) ^ ((b.leading_zeros() as u64) << 8);
    let mut n = (c & 7) + 1;
    while n > 0 {{
        match step(&mut st, (n as u64).wrapping_mul({k2}u64)) {{
            Some(v) => acc = acc.wrapping_add(v),
            None => acc = acc ^ st.x.wrapping_sub(st.y),
        }}
        n -= 1;
    }}
    {signed_snippet}
    // `acc` alone is hardly ever a power of 2, so that nothing would reach `Tag::Zero`
    let seen = if (d & 3) == 1 {{ 1u64 << (acc & 63) }} else {{ acc }};
    let tag_val = match classify(seen, d) {{
        Ok(Tag::Zero) => 11u64,
        Ok(Tag::One(v)) => v.wrapping_add(23u64),
        Ok(Tag::Pair(v, m)) => v ^ ((m as u64) << 16),
        Err(e) => (e as u64).wrapping_mul(257u64),
    }};
    let arr: [u8; 4] = [(a & 0xFF) as u8, (b & 0xFF) as u8, (c & 0xFF) as u8, d];
    let tup = (acc, tag_val, slice_mix(&arr), st.flag);
    if tup.3 {{
        tup.0.wrapping_add(tup.1) ^ tup.2
    }} else {{
        tup.0.wrapping_sub(tup.1).wrapping_add(tup.2)
    }}
}}

fn main() {{
{vec_lines}
}}
"""


# ---- The comparison ----


class Comparison:
    def __init__(self, compilers: Compilers, seed: int) -> None:
        self.compilers, self.seed = compilers, seed
        self.base = {it.name: without_contracts(it.name, it.modules) for it in SUBJECTS}
        self.reading = self.base["slice_guard"]["main"]  # Which reads numbers
        self.findings: List[str] = []

    def outcome(self, name: str, modules: Dict[str, str], rattle: Ran, rust: Ran) -> str:
        if rattle.status not in (0, 1):
            self.findings.append(f"{name}: Rattle ended with {rattle.status}\n{rattle.output[-800:]}\n{modules}")
            return "Rattle crashed"
        if rattle.status == 1 and rust.status == 0:
            self.findings.append(f"{name}: only Rattle refuses it\n{rattle.output[:800]}\n{modules}")
            return "only Rattle refuses"
        if rust.status != 0 and rattle.status == 0:
            return "only rustc refuses"
        return "both take" if rattle.status == 0 else "both refuse"

    def mutation(self, subject: Subject, number: int) -> Tuple[str, Compared]:
        what, nothing = f"{subject.name}, mutation {number}", Compared(0, 0, [])
        rng, base = random.Random(f"{self.seed} {what}"), self.base[subject.name]
        modules = mutate(rng, subject, base)
        if modules == base:
            return "unchanged", nothing
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            place = Path(directory)
            write_program(place, modules)
            taken = self.outcome(what, modules, *self.compilers.check(place))
            if taken != "both take":
                return taken, nothing
            for built in self.compilers.build(place):
                if built.status != 0:
                    self.findings.append(f"{what} didn't build:\n{built.output[-800:]}\n{modules}")
                    return "failed to build", nothing
            compared = compare_runs(place, subject.inputs(rng))
            self.findings += [f"{what} at {it}\n{modules}" for it in compared.differences[:3]]
            return taken, compared

    def misread_program(self, subject: Subject, number: int) -> bool | None:
        """Whether the inputs show that Rattle alone got a mutation. None if it changes nothing or isn't a program."""
        rng, base = random.Random(f"{self.seed} {subject.name}, misreading {number}"), self.base[subject.name]
        name = rng.choice(subject.modules)
        pattern, others = rng.choice([(OPERATOR, OPERATORS), (LITERAL, LITERALS)])
        changed = base | {name: replace_one(rng, base[name], pattern, lambda _: rng.choice(others))}
        if changed == base:
            return None
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            place = Path(directory)
            write_program(place, base, changed)
            by_rattle, by_rustc = self.compilers.build(place)
            if by_rustc.status != 0:
                raise Refused(f"rustc doesn't take {subject.name}:\n{by_rustc.output[-800:]}")
            return None if by_rattle.status != 0 else bool(compare_runs(place, subject.inputs(rng), 1).differences)

    def misread_arm(self, arm: str, number: int) -> bool:
        """Whether the inputs show that Rattle alone got another text of this arm of the template."""
        text = structured_program(f"{self.seed} structured {number}", STRUCTURED_VECTORS_PER_PROG)
        old, new = ARMS_OF_TEMPLATE[arm]
        if text.count(old) != 1:
            raise Refused(f"the template no longer has {old!r} just once")
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            place = Path(directory)
            write_program(place, {"main": text}, {"main": text.replace(old, new)}, wrap_main=False)
            for built in self.compilers.build(place):
                if built.status != 0:
                    raise Refused(f"structured {number} didn't build:\n{built.output[-800:]}")
            return run_split_io([str(place / "by_rustc")], 10) != run_split_io([str(place / "by_rattle")], 10)

    def function(self, number: int) -> Tuple[int, str, str]:
        text = Function(f"{self.seed} function {number}", f"f{number}").text
        modules = program_of({number: text}, self.reading)
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            write_program(Path(directory), modules)
            return number, text, self.outcome(f"function {number}", {"f": text}, *self.compilers.check(Path(directory)))

    def functions(self, functions: Dict[int, str], changed: Dict[int, str] | None = None) -> Compared:
        """Run some functions of one program. With `changed`, Rattle gets that text of them."""
        first = min(functions)
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            place = Path(directory)
            for_rattle = program_of(changed, self.reading) if changed else None
            write_program(place, program_of(functions, self.reading), for_rattle)
            for built in self.compilers.build(place):
                if built.status != 0:
                    raise Refused(f"the program of functions {list(functions)} didn't build:\n{built.output[-800:]}")
            return compare_runs(place, inputs_of_functions(random.Random(f"{self.seed} inputs {first}"), functions))

    def changed_by_misreading(self, functions: Dict[int, str]) -> Set[int]:
        """Which functions do something else once they are misread, going by rustc alone, at the inputs of `functions`."""
        first, changed, endless = min(functions), set(), 0
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            places = [Path(directory) / "right", Path(directory) / "misread"]
            for place, texts in zip(places, (functions, {number: misread(it) for number, it in functions.items()})):
                place.mkdir()
                write_program(place, program_of(texts, self.reading))
                if (built := self.compilers.run_rustc(place, "link", "by_rustc")).status != 0:
                    raise Refused(f"rustc doesn't take functions {list(functions)}, {place.name}:\n{built.output[-800:]}")
            for it in inputs_of_functions(random.Random(f"{self.seed} inputs {first}"), functions):
                if endless == MOST_ENDLESS_RUNS:  # As in `compare_runs`
                    break
                right, wrong = (run([str(place / "by_rustc"), *it.arguments], 1).status for place in places)
                endless += right is None
                # Where only the misread text panics, Rattle has no check, so its status there needn't be another
                if right != wrong and not {right, wrong} & {None, PANICKED}:
                    changed.add(int(it.arguments[0]))
            return changed

    def structured(self, number: int) -> Tuple[str, int]:
        src = structured_program(f"{self.seed} structured {number}", STRUCTURED_VECTORS_PER_PROG)
        with tempfile.TemporaryDirectory(dir=self.compilers.folder) as directory:
            place = Path(directory)
            write_program(place, {"main": src}, wrap_main=False)
            rt_built, rs_built = self.compilers.build(place)
            if rt_built.status != 0 or rs_built.status != 0:
                self.findings.append(
                    f"structured {number} build mismatch: rattle={rt_built.status} rustc={rs_built.status}\n"
                    f"rattle:\n{rt_built.output[-400:]}\nrustc:\n{rs_built.output[-400:]}"
                )
                return "failed to build", 0
            rs_rc, rs_out = run_split_io([str(place / "by_rustc")], 10)
            rt_rc, rt_out = run_split_io([str(place / "by_rattle")], 10)
            if rs_rc != 0 or rt_rc != 0 or rs_out != rt_out:
                self.findings.append(
                    f"structured {number} diverged: rustc=(rc={rs_rc}, out={rs_out[:120]!r}) "
                    f"!= rattle=(rc={rt_rc}, out={rt_out[:120]!r})"
                )
                return "diverged", STRUCTURED_VECTORS_PER_PROG
            return "matched", STRUCTURED_VECTORS_PER_PROG


def misread(text: str) -> str:
    """The function's text, as a front end would read it that takes its last `^` for a `|`."""
    at = text.rfind(" ^ ")
    return text if at < 0 else f"{text[:at]} | {text[at + 3 :]}"


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare what Rattle and rustc make of the same programs.")
    parser.add_argument("--work", type=Path, required=True, help="the folder of check_verdicts.py, for the compiler")
    parser.add_argument("--compiler", type=Path, help="the bootstrapped compiler, if you have it already")
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--mutations", type=int, default=1500, help="how many of each program (default 1500)")
    parser.add_argument("--functions", type=int, default=3000, help="how many random functions (default 3000)")
    parser.add_argument("--structured", type=int, default=300, help="how many variants of the structured-type template (default 300)")
    parser.add_argument("--report", type=Path, help="write the results to this file, as JSON")
    args = parser.parse_args(argv)
    args.work.mkdir(parents=True, exist_ok=True)
    try:
        rattle = check_compiler(args.compiler.resolve()) if args.compiler else download_compiler(args.work.resolve())
        version = run(["rustc", "--version"], 20)
        if version.status != 0:
            raise Refused("this needs rustc")
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(os.cpu_count()) as pool:
            both = Comparison(Compilers(rattle, Path(directory)), args.seed)
            mutations = {it.name: list(pool.map(partial(both.mutation, it), range(args.mutations))) for it in SUBJECTS}
            checked = list(pool.map(both.function, range(args.functions)))
            taken = [(number, text) for number, text, outcome in checked if outcome == "both take"]
            starts = range(0, len(taken), FUNCTIONS_IN_A_PROGRAM)
            programs = [dict(taken[at : at + FUNCTIONS_IN_A_PROGRAM]) for at in starts]
            functions = list(pool.map(both.functions, programs))
            for compared in functions:
                both.findings += [f"function {it}" for it in compared.differences[:3]]

            structured_res = list(pool.map(both.structured, range(args.structured)))

            controls = [{number: text for number, text in it.items() if misread(text) != text} for it in programs[:6]]
            controls = [it for it in controls if it]
            seen = pool.map(lambda it: both.functions(it, {n: misread(text) for n, text in it.items()}), controls)
            misreadings = sum(len(it) for it in controls)
            found = {int(it.split("'")[1]) for compared in seen for it in compared.differences}
            matter = set().union(*pool.map(both.changed_by_misreading, controls))
            some = range(PROGRAMS_FOR_AN_ARM)
            arms = {it: sum(pool.map(partial(both.misread_arm, it), some)) for it in ARMS_OF_TEMPLATE}
            subject = SUBJECTS[1]
            changed = [it for it in pool.map(partial(both.misread_program, subject), range(200)) if it is not None]
    except (Refused, OSError, ValueError, LookupError, subprocess.SubprocessError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1

    compared_mutations = [compared for it in mutations.values() for outcome, compared in it if outcome == "both take"]
    structured_counts = dict(Counter(outcome for outcome, _ in structured_res))
    structured_evals = sum(evals for outcome, evals in structured_res if outcome == "matched")
    result = {
        "seed": args.seed,
        "compiler_sha256": sha256_of(rattle),
        "rustc": version.output.strip(),
        "mutations": {name: dict(Counter(outcome for outcome, _ in it)) for name, it in mutations.items()},
        "runs_of_mutations": {name: sum(compared.runs for _, compared in it) for name, it in mutations.items()},
        "functions": dict(Counter(outcome for _, _, outcome in checked)),
        "runs_of_functions": sum(it.runs for it in functions),
        "structured_programs": structured_counts,
        "evals_of_structured": structured_evals,
        "runs_left_out": sum(it.left_out for it in [*compared_mutations, *functions]),
        "controls": {
            "misread functions": f"{len(matter & found)} of the {len(matter)} that matter, of {misreadings}",
            **{f"misread arm {arm}": f"{seen} of {PROGRAMS_FOR_AN_ARM}" for arm, seen in arms.items()},
            f"misread {subject.name}": f"{sum(changed)} of {len(changed)}",
        },
        "findings": both.findings,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "findings"}, indent=2))
    for finding in both.findings[:5]:
        print(f"[FAIL] {finding}", file=sys.stderr)
    if both.findings:
        advice = "Reduce each, and follow GOVERNANCE.md, principle 3."
        print(f"[FAIL] {len(both.findings)} finding(s). {advice}", file=sys.stderr)
        return 1
    # Some of the others change nothing, as in code that no input reaches
    planted = [(sum(changed), len(changed)), *((it, len(some)) for it in arms.values())]
    if not matter or matter - found or any(it * 4 < count or not it for it, count in planted):
        print("[FAIL] The comparison sees too few of the misreadings that were planted.", file=sys.stderr)
        return 1
    programs_compared = len(compared_mutations) + len(taken) + structured_counts.get("matched", 0)
    total_checks = sum(it.runs for it in compared_mutations) + result["runs_of_functions"] + structured_evals
    print(f"[PASS] Rattle and rustc agree on {programs_compared} programs, across {total_checks} runs/evaluations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
