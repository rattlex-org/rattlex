#!/usr/bin/env python3
"""
Targeted Rattle `.rt` Frontend Differential & Mutation Fuzz Harness for `verified_libs/slice_guard/`.

Manual per-release gate (NOT run on every PR in CI; CI enforces `scripts/gate4_end_to_end.py`
with the five `KD-007` reproducers and all 289 `rattle/tests/errors/`).

Implements the `v0.1` pre-release hardening gate from `BLUEPRINT.md` Section 3 (Issue #13 / U1-02):
  Self-Tests (run automatically before the main phases, or standalone via `--self-test`):
    - Fake segfaulting compiler (`SIGSEGV` / exit `139` with empty output): verifies theorem and
      object helpers report `CRASH` using the real subprocess exit code (never misclassified as `REFUSED`).
    - Planted frontend divergence (`rattle` vs. `rustc` disagreeing on output/exit): verifies the
      differential comparator immediately detects and reports the mismatch.
  Phase 1A — Code Frontend Crash/ICE Fuzzing (160 deterministic mutations):
    - Lexer/UTF-8/truncation (30), parser/macro (30), typeck/borrowck/MIR (40), seeded random (60)
      via `rattle interface` + `rattle object --baseline` with real exit-code checks.
  Phase 1B — Contract & Ghost Elaborator Crash/ICE Fuzzing (20 deterministic mutations):
    - `ensures`, `requires`, and `ghost` mutations run directly via `rattle theorem` with real
      subprocess exit codes preserved (no hardcoded exit code `1`).
  Phase 2 — Compilable Semantic, UB/Termination & `KD-007` Soundness Mutation Matrix (26 mutations):
    - Mechanically asserts EVERY mutation FIRST compiles with `rattle object --baseline` (exit 0),
      then asserts clean refusal by `rattle theorem` (real exit code `1`, zero crashes, exact
      `would match anything in a pattern` diagnostic on all 4 `KD-007` attacks).
  Phase 3 — Real Rattle-vs-`rustc` Frontend Differential Fuzzing (independent Rust compiler oracle):
    - 3A: 200 compilable mutations of `slice_guard` compiled by BOTH `rattle` and `rustc`, run on
      30 randomized/boundary inputs each (= 6,000 differential executions).
    - 3B: 500 seeded random pure-Rust/Rattle multi-function programs compiled by BOTH `rattle` and
      `rustc`, each evaluating 30 deterministic test vectors (= 15,000 differential evaluations).
    - 3C: Clean `slice_guard` 4-way differential on 2,000 fresh-seed valid 8-u64 slice pairs
      (proved verdict vs. `rattle build` baseline vs. `rustc` vs. C `slice_guard.h`, all statuses
      `0..6` >= 30 cases each) plus 3-way differential on 100 malformed/non-UTF-8 raw-byte CLI
      cases (proved verdict vs. `rattle build` baseline vs. `rustc`; explicitly NOT compared with
      C `slice_guard.h`, which takes parsed `u64` structs).

Usage:
  python3 -I scripts/fuzz_slice_guard_frontend.py --self-test
  python3 -I scripts/fuzz_slice_guard_frontend.py --work ~/.cache/rattlex-verdicts --seed 20261226
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import io
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent

PANIC_PATTERNS = (
    "panicked at",
    "internal compiler error",
    "RUST_BACKTRACE",
    "thread '",
    "fatal runtime error",
    "stack overflow",
    "out of memory",
    "SIGSEGV",
    "SIGABRT",
    "SIGBUS",
    "SIGILL",
    "Segmentation fault",
    "Aborted",
)

LIBRARY_ORDER = ("core", "os", "access", "global", "heap", "alloc", "std")
LIBRARY_DEPS = {
    "core": (),
    "os": ("core",),
    "access": ("core", "os"),
    "global": ("core",),
    "heap": ("core", "os", "access"),
    "alloc": ("core", "global"),
    "std": ("core", "os", "access", "global", "heap", "alloc"),
}

RUSTC_ARGS_SHIM = """\
mod __rustc_env {
    use std::os::unix::ffi::OsStrExt;
    pub struct Args(std::env::ArgsOs);
    impl Args {
        pub fn next_bytes(&mut self) -> Option<Vec<u8>> {
            self.0.next().map(|s| s.as_bytes().to_vec())
        }
    }
    pub fn args() -> Args { Args(std::env::args_os()) }
}
"""


def is_crash(returncode: int, output: str) -> str | None:
    """Detect signals, abnormal exit codes, or Rust/compiler panic markers."""
    if returncode < 0:
        return f"killed by signal {-returncode}"
    if returncode not in (0, 1):
        return f"unexpected exit status {returncode}"
    lower = output.lower()
    for marker in PANIC_PATTERNS:
        if marker.lower() in lower:
            return f"panic/ICE marker detected: {marker!r}"
    return None


def strip_rattle_contracts(source: str) -> str:
    """Strip `#![total]` and `ensures { ... }` / `requires { ... }` clauses for independent `rustc` builds."""
    out = re.sub(r"^\s*#!\[(?:total|never_panics)\]\s*\n", "", source, flags=re.MULTILINE)
    # Remove single-line `ensures { ... }` and `requires { ... }` clauses used in slice_guard
    out = re.sub(r"^\s*(?:ensures|requires)\s*\{[^\n]*\}\s*\n", "", out, flags=re.MULTILINE)
    return out


def adapt_slice_guard_main_for_rustc(main_src: str) -> str:
    """Keep `slice_guard/src/main.rt` logic identical while adapting Rattle's `Args::next_bytes` to std Rust."""
    stripped = strip_rattle_contracts(main_src)
    stripped = stripped.replace(
        "use std::env::{self, Args};",
        RUSTC_ARGS_SHIM + "use __rustc_env::{self as env, Args};",
    )
    stripped = stripped.replace(
        "number(arguments.next_bytes()?)",
        "number(&arguments.next_bytes()?)",
    )
    # Standard Rust `fn main()` must return `ExitCode` (or call `std::process::exit`), not bare `u8`.
    stripped = stripped.replace("fn main() -> u8\n", "fn __rattle_main() -> u8\n")
    stripped += "\nfn main() -> std::process::ExitCode { std::process::ExitCode::from(__rattle_main()) }\n"
    return stripped


def run_rattle_step_checked(
    compiler: Path,
    rattle_dir: Path,
    step: str,
    crate: str,
    output_path: Path,
    options: List[object],
    env: Dict[str, str],
    timeout_s: int = 60,
) -> Tuple[int | None, str, str | None]:
    """Run a Rattle compiler step directly and preserve its REAL return code (never hardcoding 1).

    Returns (returncode_or_None_on_timeout, combined_output, crash_reason_or_None).
    """
    cache = output_path.with_name(output_path.name + ".cache")
    shutil.rmtree(cache, ignore_errors=True)
    cmd = [str(compiler), step, "--crate-name", crate, "--output", str(output_path), *map(str, options)]
    try:
        done = subprocess.run(
            cmd,
            cwd=rattle_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else ""
        shutil.rmtree(cache, ignore_errors=True)
        return None, partial, f"exceeded {timeout_s}s timeout"
    finally:
        shutil.rmtree(cache, ignore_errors=True)
    text = done.stdout.decode("utf-8", errors="replace")
    return done.returncode, text, is_crash(done.returncode, text)


def run_theorem_for_program_dir(
    prover: object,
    program_dir: Path,
    crate: str,
    out_dir: Path,
    env: Dict[str, str],
    antt_files_fn: object,
    library_below: str,
    timeout_s: int = 60,
) -> Tuple[int | None, str, str | None]:
    """Run `rattle theorem` directly on `program_dir` while preserving the real exit code."""
    options = [*prover.with_core, "--threads", prover.threads]
    clauses = [w for name, path in antt_files_fn(program_dir / "specs") for w in ("--spec", f"{name}={path}")]
    proofs = [w for name, path in antt_files_fn(program_dir / "proofs") for w in ("--antt", f"{name}={path}")]
    below = [*prover.interfaces(["core", library_below]), *prover.contracts()]
    return run_rattle_step_checked(
        prover.compiler,
        prover.rattle,
        "theorem",
        crate,
        out_dir / f"{crate}.theorem",
        [*options, *below, *clauses, *proofs, "--untracked", program_dir / "src" / "main.rt"],
        env,
        timeout_s=timeout_s,
    )


def compare_two_binaries(
    bin_a: Path, bin_b: Path, argv_list: List[List[bytes]], timeout_s: int = 10
) -> List[str]:
    """Run two compiled binaries on each argv list and return any stdout/returncode mismatches."""
    mismatches: List[str] = []
    for idx, argv in enumerate(argv_list):
        ra = subprocess.run([os.fsencode(bin_a), *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_s)
        rb = subprocess.run([os.fsencode(bin_b), *argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_s)
        if ra.returncode != rb.returncode or ra.stdout != rb.stdout:
            mismatches.append(
                f"input[{idx}] {argv!r}: a=(rc={ra.returncode}, out={ra.stdout[:120]!r}) "
                f"!= b=(rc={rb.returncode}, out={rb.stdout[:120]!r})"
            )
            if len(mismatches) >= 5:
                break
    return mismatches


def run_self_tests(rustc_bin: str) -> Dict[str, object]:
    """Verify that the harness genuinely catches (1) silent segfaulting compilers and (2) planted divergences."""
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)

        # Self-test 1A: fake compiler killed by SIGSEGV with zero output (tested via run_theorem_for_program_dir)
        fake_sigsegv = tmp / "fake_sigsegv.sh"
        fake_sigsegv.write_text("#!/bin/sh\nkill -SEGV $$\n", encoding="utf-8")
        fake_sigsegv.chmod(fake_sigsegv.stat().st_mode | stat.S_IEXEC)

        class _MockProver:
            def __init__(self, comp: Path) -> None:
                self.compiler = comp
                self.rattle = tmp
                self.with_core: List[str] = []
                self.threads = "1"

            def interfaces(self, _names: List[str]) -> List[str]:
                return []

            def contracts(self) -> List[str]:
                return []

        prog_stub = tmp / "stub"
        (prog_stub / "src").mkdir(parents=True)
        (prog_stub / "src" / "main.rt").write_text("fn main() {}\n", encoding="utf-8")
        rc1, out1, crash1 = run_theorem_for_program_dir(
            _MockProver(fake_sigsegv), prog_stub, "t", tmp, env, lambda _p: [], "std", timeout_s=5
        )
        if crash1 is None:
            raise AssertionError(f"self-test failed: silent SIGSEGV compiler was NOT flagged as CRASH (rc={rc1}, out={out1!r})")

        # Self-test 1B: fake compiler exiting with status 139 with zero output (tested via run_theorem_for_program_dir)
        fake_139 = tmp / "fake_139.sh"
        fake_139.write_text("#!/bin/sh\nexit 139\n", encoding="utf-8")
        fake_139.chmod(fake_139.stat().st_mode | stat.S_IEXEC)
        rc2, out2, crash2 = run_theorem_for_program_dir(
            _MockProver(fake_139), prog_stub, "t", tmp, env, lambda _p: [], "std", timeout_s=5
        )
        if crash2 is None:
            raise AssertionError(f"self-test failed: exit-139 compiler was NOT flagged as CRASH (rc={rc2}, out={out2!r})")

        # Self-test 2: planted divergence between two compiled binaries MUST be caught
        src_a = tmp / "a.rs"
        src_b = tmp / "b.rs"
        exe_a = tmp / "a"
        exe_b = tmp / "b"
        src_a.write_text('fn main() { println!("v=1"); }\n', encoding="utf-8")
        src_b.write_text('fn main() { println!("v=2"); }\n', encoding="utf-8")
        subprocess.run([rustc_bin, "-A", "warnings", str(src_a), "-o", str(exe_a)], check=True)
        subprocess.run([rustc_bin, "-A", "warnings", str(src_b), "-o", str(exe_b)], check=True)
        planted = compare_two_binaries(exe_a, exe_b, [[]])
        if not planted:
            raise AssertionError("self-test failed: planted divergence between binaries was NOT detected")

    return {
        "silent_sigsegv_detected": crash1,
        "silent_exit_139_detected": crash2,
        "planted_divergence_detected": planted[0],
        "status": "PASS",
    }


def build_frontend_fuzz_corpus(
    main_src: str, guard_src: str, seed: int
) -> List[Tuple[str, str, str, bytes]]:
    """Return (case_id, category, target_file, raw_bytes) across 160 deterministic mutations."""
    rng = random.Random(seed)
    cases: List[Tuple[str, str, str, bytes]] = []

    def add(cat: str, name: str, target: str, content: str | bytes) -> None:
        raw = content.encode("utf-8") if isinstance(content, str) else content
        cases.append((f"{cat}/{name}", cat, target, raw))

    # --- 1A-i. Lexer / UTF-8 / token boundary mutations (30 cases) ---
    add("lexer", "unterminated_block_comment", "guard.rt", guard_src + "\n/* unterminated")
    add("lexer", "nested_unterminated_comment", "guard.rt", "/* a /* b */\n" + guard_src)
    add("lexer", "unterminated_string", "main.rt", main_src + '\nfn f() { let _ = "unterminated; }\n')
    add("lexer", "unterminated_byte_lit", "main.rt", main_src.replace("b'0'", "b'0"))
    add("lexer", "empty_byte_lit", "main.rt", main_src.replace("b'0'", "b''"))
    add("lexer", "multi_char_byte_lit", "main.rt", main_src.replace("b'0'", "b'01'"))
    add("lexer", "invalid_utf8_in_comment", "guard.rt", b"// \xff\xfe\xfd\n" + guard_src.encode("utf-8"))
    add("lexer", "invalid_utf8_in_code", "guard.rt", guard_src.encode("utf-8") + b"\nfn \x80\x81() {}\n")
    add("lexer", "nul_byte_in_source", "guard.rt", guard_src.encode("utf-8") + b"\x00\n")
    add("lexer", "bom_prefix", "guard.rt", b"\xef\xbb\xbf" + guard_src.encode("utf-8"))
    add("lexer", "huge_int_literal", "guard.rt", guard_src.replace("return Err(6);", "return Err(999999999999999999999999999999999999999);"))
    add("lexer", "huge_hex_literal", "guard.rt", guard_src.replace("Ok(0)", "Ok(0xFFFFFFFFFFFFFFFFFFFFFFFFFFFF)"))
    add("lexer", "bad_radix_literal", "guard.rt", guard_src.replace("Ok(0)", "Ok(0b102)"))
    add("lexer", "bad_int_suffix", "main.rt", main_src.replace("0u64", "0u999"))
    add("lexer", "unicode_ident_in_code", "guard.rt", guard_src.replace("byte_len", "b\u00ffte_len"))
    add("lexer", "zero_width_space_in_ident", "guard.rt", guard_src.replace("byte_len", "byte\u200blen"))
    add("lexer", "deep_parens_256", "guard.rt", guard_src.replace("Ok(0)", "Ok(" + "(" * 256 + "0" + ")" * 256 + ")"))
    add("lexer", "deep_braces_128", "guard.rt", guard_src.replace("Ok(0)", "{" * 128 + "Ok(0)" + "}" * 128))
    add("lexer", "deep_unclosed_parens", "guard.rt", guard_src.replace("Ok(0)", "Ok(" + "(" * 64 + "0"))
    add("lexer", "raw_ident_keyword", "guard.rt", guard_src.replace("slice", "r#match"))
    add("lexer", "double_dot_token", "guard.rt", guard_src.replace("slice.ptr", "slice..ptr"))
    add("lexer", "triple_colon", "main.rt", main_src.replace("guard::decide", "guard:::decide"))
    add("lexer", "crlf_line_endings", "guard.rt", guard_src.replace("\n", "\r\n"))
    add("lexer", "bare_cr_line_endings", "guard.rt", guard_src.replace("\n", "\r"))
    add("lexer", "long_ident_4096", "guard.rt", guard_src.replace("byte_len", "a" * 4096))
    for i in range(5):
        cut = rng.randrange(1, len(guard_src))
        add("lexer", f"truncated_guard_{i}", "guard.rt", guard_src[:cut])

    # --- 1A-ii. Parser / Grammar / Macro Expansion mutations (30 cases) ---
    add("parser", "duplicate_total_attr", "main.rt", "#![total]\n" + main_src)
    add("parser", "unknown_inner_attr", "main.rt", "#![nonexistent_attr(1, 2)]\n" + main_src)
    add("parser", "malformed_derive", "guard.rt", guard_src.replace("#[derive(Clone, Copy)]", "#[derive(Clone,, Copy())]"))
    add("parser", "missing_semicolon_let", "guard.rt", guard_src.replace("let Some(byte_len) = slice.elem_count.checked_mul(slice.elem_size) else {", "let Some(byte_len) = slice.elem_count.checked_mul(slice.elem_size)"))
    add("parser", "empty_match_arms", "guard.rt", guard_src.replace("Ok(byte_len) => byte_len,\n        Err(status) => return status,", ""))
    add("parser", "duplicate_match_arm", "guard.rt", guard_src.replace("Err(status) => return status,", "Err(status) => return status,\n        Err(status) => return status,"))
    add("parser", "missing_fn_return_type", "guard.rt", guard_src.replace("-> Result<u64, u8>", "->"))
    add("parser", "malformed_struct_field", "guard.rt", guard_src.replace("pub ptr: u64,", "pub ptr: ,"))
    add("parser", "unclosed_ensures_block", "guard.rt", guard_src.replace("ensures { result ≡ specs.checked (specs.raw slice) }", "ensures { result ≡ specs.checked (specs.raw slice)"))
    add("parser", "empty_ensures_block", "guard.rt", guard_src.replace("ensures { result ≡ specs.checked (specs.raw slice) }", "ensures { }"))
    add("parser", "nested_ensures_requires", "guard.rt", guard_src.replace("ensures { result ≡ specs.checked (specs.raw slice) }", "requires { ⊤ } ensures { ⊤ } requires { ⊥ }"))
    add("parser", "bad_ghost_block", "main.rt", "ghost { from Nonexistent use ??? };\n" + main_src)
    add("parser", "builtin_tail_macro", "main.rt", main_src + "\nmacro_rules! m { () => { builtin # line { let x = 1; x } }; }\nfn _z() { let _ = m!(); }\n")
    add("parser", "recursive_macro_bomb", "main.rt", main_src + "\nmacro_rules! rec { ($x:expr) => { rec!($x + 1) }; }\nfn _z() -> u64 { rec!(0) }\n")
    add("parser", "malformed_macro_fragment", "main.rt", main_src + "\nmacro_rules! bad { ($x:bogus) => { $x }; }\n")
    add("parser", "unmatched_macro_delim", "main.rt", main_src + "\nmacro_rules! bad { ($x:expr) => { ($x }; }\n")
    add("parser", "dollar_in_macro_pattern", "main.rt", main_src + "\nmacro_rules! dp { ($v:literal) => { fn _f() -> (u8, u8) ensures { let ($v, b) = result in $v ≡ b } { (1, 1) } }; }\ndp!(3);\n")
    add("parser", "extern_deref_move_dyn", "guard.rt", guard_src + "\nuse std::ops::{Deref, DerefMove};\ntrait T {}\nimpl<'a> Deref for &'a dyn T { type Target = u8; fn deref(&self) -> &u8 { &0 } }\nimpl<'a> DerefMove for &'a dyn T { fn deref_move(self) -> u8 { 0 } }\n")
    add("parser", "unsafe_block_in_guard", "guard.rt", guard_src.replace("Ok(byte_len)", "unsafe { Ok(byte_len) }"))
    add("parser", "inline_asm_junk", "guard.rt", guard_src + '\nfn _a() { core::arch::asm!("nop"); }\n')
    add("parser", "generic_arity_mismatch", "guard.rt", guard_src.replace("Result<u64, u8>", "Result<u64>"))
    add("parser", "extra_generic_arg", "guard.rt", guard_src.replace("Result<u64, u8>", "Result<u64, u8, u8>"))
    add("parser", "break_outside_loop", "guard.rt", guard_src.replace("return Err(6);", "break;"))
    add("parser", "continue_outside_loop", "guard.rt", guard_src.replace("return Err(6);", "continue;"))
    add("parser", "question_mark_in_u8_fn", "guard.rt", guard_src.replace("let source_len = match validate(source) {\n        Ok(byte_len) => byte_len,\n        Err(status) => return status,\n    };", "let source_len = validate(source)?;"))
    for i in range(5):
        cut = rng.randrange(1, len(main_src))
        add("parser", f"truncated_main_{i}", "main.rt", main_src[:cut])

    # --- 1A-iii. Name resolution / Typeck / Borrowck / MIR-lowering mutations (40 cases) ---
    add("typeck", "ptr_as_u32", "guard.rt", guard_src.replace("pub ptr: u64,", "pub ptr: u32,"))
    add("typeck", "ptr_as_i64", "guard.rt", guard_src.replace("pub ptr: u64,", "pub ptr: i64,"))
    add("typeck", "align_as_usize", "guard.rt", guard_src.replace("pub align: u64,", "pub align: usize,"))
    add("typeck", "decide_returns_u64", "guard.rt", guard_src.replace("pub fn decide(source: Slice, target: Slice) -> u8", "pub fn decide(source: Slice, target: Slice) -> u64"))
    add("typeck", "validate_returns_option", "guard.rt", guard_src.replace("-> Result<u64, u8>", "-> Option<u64>"))
    add("typeck", "drop_derive_copy", "guard.rt", guard_src.replace("#[derive(Clone, Copy)]", ""))
    add("typeck", "drop_mut_arguments", "main.rt", main_src.replace("let mut arguments = env::args();", "let arguments = env::args();"))
    add("typeck", "drop_mut_value", "main.rt", main_src.replace("let (mut value, mut index) = (0u64, 0);", "let (value, mut index) = (0u64, 0);"))
    add("typeck", "double_mut_borrow", "main.rt", main_src.replace("let Some(source) = next_slice(&mut arguments) else {", "let r1 = &mut arguments; let r2 = &mut arguments; let _ = (r1, r2); let Some(source) = next_slice(&mut arguments) else {"))
    add("typeck", "use_after_move_args", "main.rt", main_src.replace("let _path = arguments.next_bytes();", "let _moved = arguments; let _path = arguments.next_bytes();"))
    add("typeck", "return_ref_to_local", "main.rt", main_src + "\nfn _dangle() -> &u64 { let x = 0u64; &x }\n")
    add("typeck", "missing_field_in_struct_lit", "main.rt", main_src.replace("Some(Slice { ptr, elem_count, elem_size, align })", "Some(Slice { ptr, elem_count, elem_size })"))
    add("typeck", "extra_field_in_struct_lit", "main.rt", main_src.replace("Some(Slice { ptr, elem_count, elem_size, align })", "Some(Slice { ptr, elem_count, elem_size, align, extra: 0 })"))
    add("typeck", "duplicate_field_in_struct_lit", "main.rt", main_src.replace("Some(Slice { ptr, elem_count, elem_size, align })", "Some(Slice { ptr, ptr, elem_count, elem_size, align })"))
    add("typeck", "unknown_method_call", "guard.rt", guard_src.replace("is_power_of_two()", "is_power_of_three()"))
    add("typeck", "wrong_arg_count_decide", "main.rt", main_src.replace("guard::decide(source, target)", "guard::decide(source)"))
    add("typeck", "extra_arg_decide", "main.rt", main_src.replace("guard::decide(source, target)", "guard::decide(source, target, source)"))
    add("typeck", "private_mod_missing", "main.rt", main_src.replace("mod guard;", ""))
    add("typeck", "duplicate_mod_decl", "main.rt", main_src.replace("mod guard;", "mod guard;\nmod guard;"))
    add("typeck", "recursive_type_cycle", "guard.rt", guard_src + "\nstruct Cycle { next: Cycle }\n")
    add("typeck", "zero_sized_array_oob", "guard.rt", guard_src + "\nfn _z() -> u8 { let a: [u8; 0] = []; a[0] }\n")
    add("typeck", "const_div_by_zero", "guard.rt", guard_src + "\nconst BAD: u64 = 1 / 0;\n")
    add("typeck", "const_overflow_add", "guard.rt", guard_src + "\nconst BAD: u64 = u64::MAX + 1;\n")
    add("typeck", "shift_overflow_64", "guard.rt", guard_src.replace("Ok(0)", "Ok(1u64 << 64)"))
    add("typeck", "mod_by_zero", "guard.rt", guard_src.replace("slice.ptr % slice.align", "slice.ptr % 0"))
    add("typeck", "signed_negate_unsigned", "guard.rt", guard_src.replace("return Err(6);", "return Err(-6);"))
    add("typeck", "bool_in_arithmetic", "guard.rt", guard_src.replace("source.ptr + source_len", "source.ptr + true"))
    add("typeck", "tuple_13_default", "guard.rt", guard_src + "\nfn _t() { let _: (u8,u8,u8,u8,u8,u8,u8,u8,u8,u8,u8,u8,u8) = Default::default(); }\n")
    add("typeck", "shadow_some_constructor", "main.rt", main_src.replace("let (mut value, mut index) = (0u64, 0);", "let Some = 0u64; let (mut value, mut index) = (Some, 0);"))
    add("typeck", "infinite_while_in_total", "main.rt", main_src.replace("while index < text.len() {", "while true {"))
    add("typeck", "uninit_local_read", "main.rt", main_src.replace("let (mut value, mut index) = (0u64, 0);", "let value: u64; let mut index = 0;"))
    add("typeck", "index_with_u64", "main.rt", main_src.replace("let byte = text[index];", "let byte = text[value];"))
    add("typeck", "cast_slice_to_u64", "main.rt", main_src.replace("return None;", "return Some(text as u64);"))
    add("typeck", "unreachable_pattern_in_match", "guard.rt", guard_src.replace("Err(status) => return status,", "_ => return 0,\n        Err(status) => return status,"))
    add("typeck", "non_exhaustive_match", "guard.rt", guard_src.replace("Err(status) => return status,", ""))
    add("typeck", "wrong_mutability_ref_arg", "main.rt", main_src.replace("next_slice(&mut arguments)", "next_slice(&arguments)"))
    add("typeck", "mismatch_if_branch_types", "guard.rt", guard_src.replace("        5\n", "        true\n"))
    add("typeck", "duplicate_fn_name", "guard.rt", guard_src + "\npub fn decide(a: u8) -> u8 { a }\n")
    add("typeck", "invalid_trait_bound", "guard.rt", guard_src + "\nfn _g<T: DoesNotExist>(x: T) -> T { x }\n")
    add("typeck", "const_eval_infinite_loop", "guard.rt", guard_src + "\nconst C: u64 = { let mut i = 0; while i < 10 {} i };\n")

    # --- 1A-iv. Seeded random AST-line / token-level fuzzing across main.rt & guard.rt (60 cases) ---
    ops = ["==", "!=", "<=", "<", ">=", ">", "+", "-", "*", "/", "%", "&&", "||", "&", "|", "^", "<<", ">>"]
    edge_lits = ["0", "1", "2", "6", "7", "10", "64", "255", "u64::MAX", "usize::MAX", "0u8", "1u64"]
    main_lines = main_src.splitlines(keepends=True)
    guard_lines = guard_src.splitlines(keepends=True)

    for i in range(60):
        target = "guard.rt" if i % 2 == 0 else "main.rt"
        lines = list(guard_lines if target == "guard.rt" else main_lines)
        kind = i % 5
        if kind == 0:
            for _ in range(rng.randint(1, 3)):
                if len(lines) > 6:
                    del lines[rng.randrange(4, len(lines))]
        elif kind == 1:
            for _ in range(rng.randint(1, 2)):
                idx = rng.randrange(4, len(lines))
                lines.insert(idx, lines[idx])
        elif kind == 2:
            a, b = rng.sample(range(4, len(lines)), 2)
            lines[a], lines[b] = lines[b], lines[a]
        elif kind == 3:
            text = "".join(lines)
            matches = list(re.finditer(r"==|!=|<=|>=|&&|\|\||\b[0-9]+\b", text))
            if matches:
                m = rng.choice(matches)
                repl = rng.choice(edge_lits if m.group(0).isdigit() else ops)
                text = text[: m.start()] + repl + text[m.end() :]
            add("rand_fuzz", f"case_{i:02d}_token_mut", target, text)
            continue
        else:
            donor = main_lines if target == "guard.rt" else guard_lines
            snippet = donor[rng.randrange(4, len(donor))]
            lines.insert(rng.randrange(4, len(lines)), snippet)
        add("rand_fuzz", f"case_{i:02d}_line_mut_{kind}", target, "".join(lines))

    return cases


def build_contract_fuzz_corpus(
    main_src: str, guard_src: str
) -> List[Tuple[str, str, bytes]]:
    """20 deterministic mutations targeting `ensures`, `requires`, and `ghost` elaboration via `rattle theorem`."""
    g_clause = "ensures { result ≡ specs.checked (specs.raw slice) }"
    m_clause = "ensures { result ≡ specs.number text.now }"
    cases: List[Tuple[str, str, bytes]] = []

    def add(name: str, target: str, content: str | bytes) -> None:
        raw = content.encode("utf-8") if isinstance(content, str) else content
        cases.append((f"contract_fuzz/{name}", target, raw))

    add("empty_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { }"))
    add("nested_requires_ensures_requires", "guard.rt", guard_src.replace(g_clause, "requires { ⊤ } ensures { ⊤ } requires { ⊥ }"))
    add("unclosed_paren_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { ((result ≡ specs.checked (specs.raw slice) }"))
    add("unbalanced_bracket_in_elim", "guard.rt", guard_src.replace(g_clause, "ensures { elim result [ Ok x ↦ ⊤ }"))
    add("empty_elim_arms", "guard.rt", guard_src.replace(g_clause, "ensures { elim result [ ] }"))
    add("deep_parens_128_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { " + "(" * 128 + "result ≡ specs.checked (specs.raw slice)" + ")" * 128 + " }"))
    add("deep_lambda_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { " + " ".join(f"λ x{i}." for i in range(40)) + " ⊤ }"))
    add("invalid_utf8_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { __RAW__ }").encode("utf-8").replace(b"__RAW__", b"\xff\xfe\xfd"))
    add("unknown_unicode_op_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { result ⊕ specs.checked (specs.raw slice) }"))
    add("huge_numeral_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { result ≡ Ok " + "9" * 200 + " }"))
    add("hole_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { ?missing }"))
    add("axiom_keyword_in_ensures", "guard.rt", guard_src.replace(g_clause, "ensures { axiom bad : ⊥ }"))
    add("bad_ghost_glob_import", "main.rt", "ghost { from Nonexistent use * };\n" + main_src)
    add("bad_ghost_malformed_use", "main.rt", "ghost { from Nonexistent use ??? };\n" + main_src)
    add("ghost_empty_block", "main.rt", "ghost { };\n" + main_src)
    add("ill_typed_ensures_nat", "guard.rt", guard_src.replace(g_clause, "ensures { 0 }"))
    add("unbound_var_in_ensures", "main.rt", main_src.replace(m_clause, "ensures { result ≡ nonexistent_symbol_xyz }"))
    add("malformed_let_tuple_in_ensures", "main.rt", main_src.replace(m_clause, "ensures { let (a, b, c) = result in a ≡ b }"))
    add("guillemet_const_in_pattern", "main.rt", main_src.replace(m_clause, "ensures { elim result [ Some «LIMIT» ↦ ⊤ | _ ↦ ⊥ ] }"))
    add("neg_const_in_pattern", "main.rt", main_src.replace(m_clause, "ensures { elim result [ Some -1 ↦ ⊤ | _ ↦ ⊥ ] }"))
    return cases


def build_semantic_mutations() -> List[Tuple[str, str | None, Tuple[Tuple[str, str, str], ...]]]:
    """26 mutations that MUST compile cleanly (`rattle object` exit 0) and be refused by `rattle theorem`."""
    return [
        # --- guard.rt boundary mutations (9) ---
        ("guard/elem_size_gt1", None, (("src/guard.rt", "slice.elem_size == 0", "slice.elem_size > 1"),)),
        ("guard/elem_count_le1", None, (("src/guard.rt", "slice.elem_count == 0", "slice.elem_count <= 1"),)),
        ("guard/align_mod_eq0", None, (("src/guard.rt", "slice.ptr % slice.align != 0", "slice.ptr % slice.align == 0"),)),
        ("guard/mul_wrapping", None, (("src/guard.rt", "let Some(byte_len) = slice.elem_count.checked_mul(slice.elem_size) else {\n        return Err(3);\n    };", "let byte_len = slice.elem_count.wrapping_mul(slice.elem_size);"),)),
        ("guard/add_wrapping", None, (("src/guard.rt", "if slice.ptr.checked_add(byte_len).is_none() {\n        return Err(4);\n    }", "if slice.ptr.wrapping_add(byte_len) == 0 {\n        return Err(4);\n    }"),)),
        ("guard/drop_source_len_zero", None, (("src/guard.rt", "    if source_len == 0\n        || target_len == 0\n", "    if target_len == 0\n"),)),
        ("guard/drop_target_len_zero", None, (("src/guard.rt", "        || target_len == 0\n", ""),)),
        ("guard/target_touch_strict_lt", None, (("src/guard.rt", "target.ptr + target_len <= source.ptr", "target.ptr + target_len < source.ptr"),)),
        ("guard/wrong_err_code_2_to_1", None, (("src/guard.rt", "return Err(2);", "return Err(1);"),)),
        # --- main.rt digit parser & CLI boundary mutations (9) ---
        ("main/drop_empty_string_check", None, (("src/main.rt", "    if text.len() == 0 {\n        return None;\n    }\n", ""),)),
        ("main/reject_zero_digit", None, (("src/main.rt", "byte < b'0'", "byte <= b'0'"),)),
        ("main/reject_nine_digit", None, (("src/main.rt", "byte > b'9'", "byte >= b'9'"),)),
        ("main/wrong_radix_8", None, (("src/main.rt", "checked_mul(10)", "checked_mul(8)"),)),
        ("main/wrong_ascii_offset", None, (("src/main.rt", "byte - b'0'", "byte - b'1'"),)),
        ("main/step_index_by_2", None, (("src/main.rt", "index += 1;", "index += 2;"),)),
        ("main/swap_source_target", None, (("src/main.rt", "guard::decide(source, target)", "guard::decide(target, source)"),)),
        ("main/swap_count_size_fields", None, (("src/main.rt", "Some(Slice { ptr, elem_count, elem_size, align })", "Some(Slice { ptr, elem_count: elem_size, elem_size: elem_count, align })"),)),
        ("main/wrong_parse_err_6", None, (("src/main.rt", "    let Some(source) = next_slice(&mut arguments) else {\n        return 7;\n    };", "    let Some(source) = next_slice(&mut arguments) else {\n        return 6;\n    };"),)),
        # --- UB / overflow / bounds / non-termination mutations (4) ---
        ("ub/zero_sized_array_oob", None, (("src/guard.rt", "    Ok(byte_len)\n}", "    Ok(byte_len)\n}\n\nfn _oob() -> u8 { let a: [u8; 0] = []; a[0] }"),)),
        ("ub/shift_overflow_64", None, (("src/guard.rt", "return Ok(0);", "return Ok(1u64 << 64);"),)),
        ("ub/mod_by_zero", None, (("src/guard.rt", "slice.ptr % slice.align", "slice.ptr % 0"),)),
        ("ub/infinite_while_in_total", None, (("src/main.rt", "while index < text.len() {", "while true {"),)),
        # --- KD-007 adversarial misleading contract patterns injected into slice_guard (4) ---
        ("kd007/const_in_pattern", r"`SAFE` would match anything in a pattern", (
            ("src/guard.rt", "/// The slice's length in bytes, or the status that says why it is refused.\npub fn validate(slice: Slice) -> Result<u64, u8>\n    ensures { result ≡ specs.checked (specs.raw slice) }",
             "const SAFE: u64 = 0;\npub fn validate(slice: Slice) -> Result<u64, u8>\n    ensures { elim result [ Ok SAFE ↦ ⊤ | _ ↦ ⊥ ] }"),
        )),
        ("kd007/literal_in_pattern", r"`0u64` would match anything in a pattern", (
            ("src/main.rt", "fn number(text: &[u8]) -> Option<u64>\n    ensures { result ≡ specs.number text.now }",
             "fn number(text: &[u8]) -> Option<u64>\n    ensures { elim result [ Some 0u64 ↦ ⊤ | _ ↦ ⊥ ] }"),
        )),
        ("kd007/rust_path_in_pattern", r"`u64::MAX` would match anything in a pattern", (
            ("src/main.rt", "fn number(text: &[u8]) -> Option<u64>\n    ensures { result ≡ specs.number text.now }",
             "fn number(text: &[u8]) -> Option<u64>\n    ensures { elim result [ Some u64::MAX ↦ ⊤ | _ ↦ ⊥ ] }"),
        )),
        ("kd007/macro_dollar_in_pattern", r"a `\$v` would match anything in a pattern|a `\$name` would match anything in a pattern", (
            ("src/main.rt", "    guard::decide(source, target)\n}",
             "    guard::decide(source, target)\n}\n\nmacro_rules! dp { ($v:literal) => { fn _f() -> (u8, u8) ensures { let ($v, b) = result in $v ≡ b } { (8, 9) } }; }\ndp!(3);"),
        )),
    ]


def build_precompiled_rattle_stdlib(compiler: Path, rattle_dir: Path, out: Path, env: Dict[str, str]) -> List[Path]:
    """Compile `core..std` interfaces & baseline objects once so differential builds take ~0.12s each."""
    out.mkdir(parents=True, exist_ok=True)
    objects: List[Path] = []
    for crate in LIBRARY_ORDER:
        args: List[str] = ["--library-crates", crate]
        for dep in LIBRARY_DEPS[crate]:
            args += ["--interface", str(out / f"{dep}.interface"), "--codegen-interface", str(out / f"{dep}.codegen-interface")]
        src = f"library/{crate}/src/lib.rt"
        for step_name, extra in (("interface", []), ("codegen-interface", []), ("object", ["--baseline"])):
            target = out / f"{crate}.{step_name}"
            if not target.is_file():
                cmd = [str(compiler), step_name, *extra, "--crate-name", crate, "--output", str(target), *args, src]
                done = subprocess.run(cmd, cwd=rattle_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if done.returncode != 0:
                    raise RuntimeError(f"precompile {crate}.{step_name} failed:\n{done.stdout.decode(errors='replace')}")
        objects.append(out / f"{crate}.object")
    return objects


def compile_with_rattle_fast(
    compiler: Path,
    rattle_dir: Path,
    stdlib_dir: Path,
    stdlib_objs: List[Path],
    src_main: Path,
    out_exe: Path,
    env: Dict[str, str],
) -> Tuple[int, str]:
    obj = out_exe.with_suffix(".object")
    r1 = subprocess.run(
        [
            str(compiler),
            "object",
            "--baseline",
            "--crate-name",
            "diffapp",
            "--output",
            str(obj),
            "--interface",
            str(stdlib_dir / "core.interface"),
            "--codegen-interface",
            str(stdlib_dir / "core.codegen-interface"),
            "--interface",
            str(stdlib_dir / "std.interface"),
            "--codegen-interface",
            str(stdlib_dir / "std.codegen-interface"),
            str(src_main),
        ],
        cwd=rattle_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
    )
    if r1.returncode != 0:
        return r1.returncode, r1.stdout.decode("utf-8", errors="replace")
    r2 = subprocess.run(
        [
            str(compiler),
            "link",
            "--unproved",
            "--library-crates",
            ",".join(LIBRARY_ORDER),
            "--crate-name",
            "diffapp",
            "--output",
            str(out_exe),
            *(str(p) for p in stdlib_objs),
            str(obj),
        ],
        cwd=rattle_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
    )
    if r2.returncode == 0:
        out_exe.chmod(0o755)
    return r2.returncode, r2.stdout.decode("utf-8", errors="replace")


def generate_slice_guard_diff_mutations(
    main_src: str, guard_src: str, seed: int, count: int
) -> List[Tuple[str, str, str]]:
    """Generate `count` compilable (id, mutated_main, mutated_guard) pairs for Rattle-vs-rustc execution."""
    rng = random.Random(seed + 101)
    guard_edits = [
        ("slice.elem_size == 0", ["slice.elem_size == 0", "slice.elem_size <= 1", "slice.elem_size > 1024", "slice.elem_size == 3"]),
        ("!slice.align.is_power_of_two()", ["!slice.align.is_power_of_two()", "slice.align == 0", "slice.align < 2", "slice.align == 0 || (slice.align & 1) != 0"]),
        ("slice.elem_count == 0", ["slice.elem_count == 0", "slice.elem_count <= 1", "slice.elem_count == 2"]),
        ("slice.ptr == 0", ["slice.ptr == 0", "slice.ptr < 16", "slice.ptr <= 1"]),
        ("slice.ptr % slice.align != 0", ["slice.ptr % slice.align != 0", "slice.ptr % slice.align == 0", "(slice.ptr & 7) != 0"]),
        ("return Err(6);", ["return Err(6);", "return Err(16);", "return Err(60);"]),
        ("return Err(1);", ["return Err(1);", "return Err(11);"]),
        ("return Err(2);", ["return Err(2);", "return Err(12);"]),
        ("return Err(3);", ["return Err(3);", "return Err(13);"]),
        ("return Err(4);", ["return Err(4);", "return Err(14);"]),
        ("source.ptr + source_len <= target.ptr", [
            "source.ptr + source_len <= target.ptr",
            "source.ptr.wrapping_add(source_len) < target.ptr",
            "source.ptr.saturating_add(source_len) <= target.ptr",
        ]),
        ("target.ptr + target_len <= source.ptr", [
            "target.ptr + target_len <= source.ptr",
            "target.ptr.wrapping_add(target_len) < source.ptr",
            "target.ptr.saturating_add(target_len) <= source.ptr",
        ]),
        ("        5\n", ["        5\n", "        15\n", "        55\n"]),
    ]
    main_edits = [
        ("byte < b'0' || byte > b'9'", ["byte < b'0' || byte > b'9'", "byte <= b'0' || byte > b'9'", "byte < b'0' || byte >= b'9'"]),
        ("checked_mul(10)", ["checked_mul(10)", "checked_mul(8)", "checked_mul(16)", "checked_mul(9)"]),
        ("return 7;", ["return 7;", "return 17;", "return 27;"]),
        ("guard::decide(source, target)", ["guard::decide(source, target)", "guard::decide(target, source)"]),
        (
            "Some(Slice { ptr, elem_count, elem_size, align })",
            [
                "Some(Slice { ptr, elem_count, elem_size, align })",
                "Some(Slice { ptr, elem_count: elem_size, elem_size: elem_count, align })",
                "Some(Slice { ptr: ptr.wrapping_add(align), elem_count, elem_size, align })",
            ],
        ),
    ]
    seen = set()
    muts: List[Tuple[str, str, str]] = []
    attempts = 0
    while len(muts) < count and attempts < count * 20:
        attempts += 1
        g = guard_src
        m = main_src
        # Apply 1..3 guard edits and 0..2 main edits
        for old, choices in rng.sample(guard_edits, k=rng.randint(1, 3)):
            repl = rng.choice(choices)
            g = g.replace(old, repl, 1)
        for old, choices in rng.sample(main_edits, k=rng.randint(0, 2)):
            repl = rng.choice(choices)
            m = m.replace(old, repl, 1)
        key = (m, g)
        if key == (main_src, guard_src) or key in seen:
            continue
        seen.add(key)
        muts.append((f"sg_mut_{len(muts):03d}", m, g))
    return muts


def generate_random_diff_program(rng: random.Random, idx: int, vectors_per_prog: int = 30) -> str:
    """Generate a deterministic, panic-free pure-Rust/Rattle multi-function program for Rattle-vs-rustc diff."""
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

    # Build 30 diverse input tuples (u64, u64, u32, u8)
    edge_u64 = [0, 1, 2, 7, 63, 64, 255, 4096, (1 << 31) - 1, 1 << 32, (1 << 63) - 1, 1 << 63, (1 << 64) - 2, (1 << 64) - 1]
    inputs = []
    for j in range(vectors_per_prog):
        a = rng.choice(edge_u64) if j < 10 else rng.randrange(0, 1 << 64)
        b = rng.choice(edge_u64) if j < 10 else rng.randrange(0, 1 << 64)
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

    vec_lines = "\n".join(
        f'    println!("{{}}", run_case({a}u64, {b}u64, {c}u32, {d}u8));'
        for a, b, c, d in inputs
    )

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
    let tag_val = match classify(acc, d) {{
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


def run_phase3_differential(
    repo_root: Path,
    compiler: Path,
    rustc_bin: str,
    proved_exe: Path,
    seed: int,
    sg_mut_count: int,
    rand_prog_count: int,
    clean_numeric_count: int,
) -> Dict[str, object]:
    """Run real Rattle-vs-`rustc` differential fuzzing (3A + 3B) and clean `slice_guard` 4-way/3-way check (3C)."""
    rng = random.Random(seed)
    limit = 1 << 64
    rattle_dir = repo_root / "rattle"
    program_dir = repo_root / "verified_libs" / "slice_guard"
    main_src = (program_dir / "src" / "main.rt").read_text(encoding="utf-8")
    guard_src = (program_dir / "src" / "guard.rt").read_text(encoding="utf-8")
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
    workers = min(8, os.cpu_count() or 2)

    def rand_slice(near: Tuple[int, int] | None) -> List[int]:
        align = rng.choice([1, 1, 2, 4, 8, 8, 16, 4096, 1 << 63])
        size = rng.choice([1, 2, 4, 8, 8, 16, 4096, 1 << 32, 1 << 62, limit - 1, rng.randrange(1, limit)])
        most = (limit - 1) // size
        count = min(max(rng.choice([0, 1, 2, 4, rng.randrange(1, 200), most - 1, most, most + 1]), 0), limit - 1)
        length = count * size
        places = [0, 1, align, rng.randrange(limit), *(limit - length + d for d in (-align, -1, 0, 1))]
        if near is not None:
            s0, e0 = near
            places += [e0 - 1, e0, e0 + 1, s0 - length - 1, s0 - length, s0 - length + 1, s0, s0 + 1] * 4
        ptr = rng.choice(places)
        if rng.random() < 0.75:
            ptr -= ptr % align
        if rng.random() < 0.05:
            align = rng.choice([0, 3, 5, 12, limit - 1, (1 << 63) + 1])
        if rng.random() < 0.04:
            size = 0
        return [ptr % limit, count, size, align]

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        stdlib_dir = tmp / "stdlib"
        stdlib_objs = build_precompiled_rattle_stdlib(compiler, rattle_dir, stdlib_dir, env)

        # ---- 3A: 120 mutated slice_guard programs compiled by BOTH rattle and rustc ----
        t3a = time.monotonic()
        sg_muts = generate_slice_guard_diff_mutations(main_src, guard_src, seed, sg_mut_count)
        # 30 fixed+random inputs per mutated slice_guard program (including malformed & non-UTF-8 CLI)
        sg_test_inputs: List[List[bytes]] = [
            [b"4096", b"16", b"8", b"8", b"8192", b"16", b"8", b"8"],
            [b"4096", b"16", b"8", b"8", b"4224", b"16", b"8", b"8"],
            [b"4096", b"16", b"8", b"8", b"4223", b"1", b"1", b"1"],
            [b"0", b"16", b"8", b"8", b"0", b"0", b"1", b"1"],
            [b"4097", b"16", b"8", b"8", b"0", b"0", b"1", b"1"],
            [b"4096", str(2**61).encode(), b"8", b"8", b"0", b"0", b"1", b"1"],
            [str(limit - 8).encode(), b"1", b"8", b"8", b"0", b"0", b"1", b"1"],
            [b"4096", b"16", b"8", b"12", b"0", b"0", b"1", b"1"],
            [b"4096", b"16", b"0", b"8", b"0", b"0", b"1", b"1"],
            [b"00004096", b"00016", b"008", b"08", b"008192", b"016", b"08", b"08"],
            [b"\xff\xfe", b"0", b"1", b"1", b"0", b"0", b"1", b"1"],
            [],
        ]
        for _ in range(18):
            a = rand_slice(None)
            b = rand_slice((a[0], a[0] + a[1] * a[2]))
            sg_test_inputs.append([str(n).encode() for n in (a + b)])

        def run_sg_mut(item: Tuple[str, str, str]) -> Tuple[str, str, List[str]]:
            mid, m_src, g_src = item
            d = tmp / mid
            (d / "rt").mkdir(parents=True)
            (d / "rs").mkdir(parents=True)
            (d / "rt" / "main.rt").write_text(m_src, encoding="utf-8")
            (d / "rt" / "guard.rt").write_text(g_src, encoding="utf-8")
            (d / "rs" / "main.rs").write_text(adapt_slice_guard_main_for_rustc(m_src), encoding="utf-8")
            (d / "rs" / "guard.rs").write_text(strip_rattle_contracts(g_src), encoding="utf-8")

            rt_exe = d / "rt_bin"
            rs_exe = d / "rs_bin"
            rc_rt, out_rt = compile_with_rattle_fast(compiler, rattle_dir, stdlib_dir, stdlib_objs, d / "rt" / "main.rt", rt_exe, env)
            rs_build = subprocess.run(
                [rustc_bin, "-A", "warnings", "--edition=2024", "-O", str(d / "rs" / "main.rs"), "-o", str(rs_exe)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if rc_rt != 0 or rs_build.returncode != 0:
                return mid, "BUILD_MISMATCH", [f"rattle_rc={rc_rt} rustc_rc={rs_build.returncode}\nrt:{out_rt[:300]}\nrs:{rs_build.stdout[:300]}"]
            diffs = compare_two_binaries(rt_exe, rs_exe, sg_test_inputs)
            return mid, ("MISMATCH" if diffs else "OK"), diffs

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            sg_results = list(pool.map(run_sg_mut, sg_muts))
        sg_failures = [{"id": mid, "status": st, "diffs": diffs} for mid, st, diffs in sg_results if st != "OK"]
        sg_elapsed = time.monotonic() - t3a
        print(
            f"[PHASE 3A DONE] {len(sg_muts)} mutated slice_guard programs x {len(sg_test_inputs)} inputs "
            f"(= {len(sg_muts) * len(sg_test_inputs)} Rattle-vs-rustc runs) in {sg_elapsed:.1f}s: failures={len(sg_failures)}",
            flush=True,
        )

        # ---- 3B: 300 seeded random pure-Rust/Rattle multi-function programs ----
        t3b = time.monotonic()
        vectors_per_prog = 30
        rand_sources = [(f"rand_prog_{i:03d}", generate_random_diff_program(rng, i, vectors_per_prog)) for i in range(rand_prog_count)]

        def run_rand_prog(item: Tuple[str, str]) -> Tuple[str, str, List[str]]:
            pid, src = item
            d = tmp / pid
            d.mkdir(parents=True)
            rt_src = d / "prog.rt"
            rs_src = d / "prog.rs"
            rt_src.write_text(src, encoding="utf-8")
            rs_src.write_text(src, encoding="utf-8")
            rt_exe = d / "rt_bin"
            rs_exe = d / "rs_bin"
            rc_rt, out_rt = compile_with_rattle_fast(compiler, rattle_dir, stdlib_dir, stdlib_objs, rt_src, rt_exe, env)
            rs_build = subprocess.run(
                [rustc_bin, "-A", "warnings", "--edition=2024", "-O", str(rs_src), "-o", str(rs_exe)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if rc_rt != 0 or rs_build.returncode != 0:
                return pid, "BUILD_MISMATCH", [f"rattle_rc={rc_rt} rustc_rc={rs_build.returncode}\nrt:{out_rt[:300]}\nrs:{rs_build.stdout[:300]}"]
            diffs = compare_two_binaries(rt_exe, rs_exe, [[]])
            return pid, ("MISMATCH" if diffs else "OK"), diffs

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            rand_results = list(pool.map(run_rand_prog, rand_sources))
        rand_failures = [{"id": pid, "status": st, "diffs": diffs} for pid, st, diffs in rand_results if st != "OK"]
        rand_elapsed = time.monotonic() - t3b
        print(
            f"[PHASE 3B DONE] {len(rand_sources)} random programs x {vectors_per_prog} test vectors "
            f"(= {len(rand_sources) * vectors_per_prog} Rattle-vs-rustc evals) in {rand_elapsed:.1f}s: failures={len(rand_failures)}",
            flush=True,
        )

        # ---- 3C: Clean slice_guard 4-way (numeric vs C) + 3-way (raw-byte CLI, no C) ----
        t3c = time.monotonic()
        clean_dir = tmp / "clean_sg"
        (clean_dir / "rt").mkdir(parents=True)
        (clean_dir / "rs").mkdir(parents=True)
        (clean_dir / "rt" / "main.rt").write_text(main_src, encoding="utf-8")
        (clean_dir / "rt" / "guard.rt").write_text(guard_src, encoding="utf-8")
        (clean_dir / "rs" / "main.rs").write_text(adapt_slice_guard_main_for_rustc(main_src), encoding="utf-8")
        (clean_dir / "rs" / "guard.rs").write_text(strip_rattle_contracts(guard_src), encoding="utf-8")
        baseline_exe = clean_dir / "rt_baseline"
        rustc_sg_exe = clean_dir / "rs_sg"
        rc_b, out_b = compile_with_rattle_fast(compiler, rattle_dir, stdlib_dir, stdlib_objs, clean_dir / "rt" / "main.rt", baseline_exe, env)
        if rc_b != 0:
            raise RuntimeError(f"clean baseline slice_guard build failed:\n{out_b}")
        subprocess.run(
            [rustc_bin, "-A", "warnings", "--edition=2024", "-O", str(clean_dir / "rs" / "main.rs"), "-o", str(rustc_sg_exe)],
            check=True,
        )

        c_src = clean_dir / "oracle.c"
        c_exe = clean_dir / "oracle"
        c_src.write_text(
            '#include <inttypes.h>\n#include <stdio.h>\n#include "slice_guard.h"\n'
            'int main(void) {\n'
            '  rx_raw_tainted_slice_t s, d;\n'
            '  while (scanf("%" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64 " %" SCNu64,\n'
            '         &s.ptr, &s.elem_count, &s.elem_size, &s.align, &d.ptr, &d.elem_count, &d.elem_size, &d.align) == 8) {\n'
            '    rx_verified_slice_t vs, vd;\n'
            '    printf("%d\\n", (int)-rx_validate_disjoint_pair(s, d, &vs, &vd));\n'
            '  }\n  return 0;\n}\n',
            encoding="utf-8",
        )
        subprocess.run(
            ["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(repo_root / "runtime" / "ffi_guard"), str(c_src), "-o", str(c_exe)],
            check=True,
        )

        numeric_cases: List[List[int]] = []
        for _ in range(clean_numeric_count):
            a = rand_slice(None)
            b = rand_slice((a[0], a[0] + a[1] * a[2]))
            numeric_cases.append(a + b if rng.random() < 0.5 else b + a)

        c_in = "".join(" ".join(map(str, c)) + "\n" for c in numeric_cases)
        c_answers = [
            int(line)
            for line in subprocess.run([str(c_exe)], input=c_in, stdout=subprocess.PIPE, encoding="ascii", check=True)
            .stdout.splitlines()
        ]

        numeric_status: Counter[int] = Counter()
        numeric_mismatches: List[str] = []
        for idx, (case, c_ans) in enumerate(zip(numeric_cases, c_answers)):
            argv = [str(n) for n in case]
            p_rc = subprocess.run([str(proved_exe), *argv], timeout=10).returncode
            b_rc = subprocess.run([str(baseline_exe), *argv], timeout=10).returncode
            r_rc = subprocess.run([str(rustc_sg_exe), *argv], timeout=10).returncode
            numeric_status[p_rc] += 1
            if not (p_rc == b_rc == r_rc == c_ans):
                numeric_mismatches.append(f"numeric[{idx}] {case}: proved={p_rc}, baseline={b_rc}, rustc={r_rc}, c={c_ans}")
                if len(numeric_mismatches) >= 10:
                    break
        if set(numeric_status) != set(range(7)) or min(numeric_status.values()) < 30:
            numeric_mismatches.append(f"insufficient numeric status coverage across 0..6: {sorted(numeric_status.items())}")

        # 100 malformed / non-UTF-8 raw-byte CLI cases: 3-way (proved vs baseline vs rustc; NOT compared with C)
        cli_cases: List[Tuple[List[bytes], int | None]] = [
            ([], 7),
            ([b"0"], 7),
            ([b"0"] * 7, 7),
            ([b"0"] * 9, 7),
            ([b"00004096", b"00016", b"008", b"08", b"008192", b"016", b"08", b"08"], 0),
            ([b"18446744073709551615", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 0),
            ([b"18446744073709551616", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"-0", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"+0", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b" 4096", b"1", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"4096 ", b"1", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"0x1000", b"1", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"4_096", b"1", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"\xff\xfe", b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"4096\x80", b"1", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"9" * 64, b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 7),
            ([b"0" * 64, b"0", b"1", b"1", b"0", b"0", b"1", b"1"], 0),
        ]
        alphabet = [b"0", b"9", b"/", b":", b"-", b"+", b" ", b"a", b"\xff", b"\x80", b"\x01"]
        for _ in range(82):
            argc = rng.choice([0, 3, 7, 8, 8, 8, 9])
            args = [b"".join(rng.choices(alphabet, k=rng.randint(0, 24))) for _ in range(argc)]
            cli_cases.append((args, None))

        cli_status: Counter[int] = Counter()
        cli_mismatches: List[str] = []
        for idx, (raw_argv, expected_rc) in enumerate(cli_cases):
            p_rc = subprocess.run([os.fsencode(proved_exe), *raw_argv], timeout=10).returncode
            b_rc = subprocess.run([os.fsencode(baseline_exe), *raw_argv], timeout=10).returncode
            r_rc = subprocess.run([os.fsencode(rustc_sg_exe), *raw_argv], timeout=10).returncode
            cli_status[p_rc] += 1
            if not (p_rc == b_rc == r_rc) or (expected_rc is not None and p_rc != expected_rc):
                cli_mismatches.append(
                    f"cli[{idx}] {raw_argv!r}: proved={p_rc}, baseline={b_rc}, rustc={r_rc}, expected={expected_rc}"
                )

        print(
            f"[PHASE 3C DONE] clean slice_guard 4-way ({len(numeric_cases)} vs C/rustc, mismatches={len(numeric_mismatches)}, "
            f"dist={dict(sorted(numeric_status.items()))}) + 3-way CLI ({len(cli_cases)} vs rustc, "
            f"mismatches={len(cli_mismatches)}, dist={dict(sorted(cli_status.items()))}) in {time.monotonic() - t3c:.1f}s",
            flush=True,
        )

    return {
        "phase3a_mutated_slice_guard_vs_rustc": {
            "programs": len(sg_muts),
            "inputs_per_program": len(sg_test_inputs),
            "total_comparisons": len(sg_muts) * len(sg_test_inputs),
            "failures": sg_failures,
        },
        "phase3b_random_programs_vs_rustc": {
            "programs": len(rand_sources),
            "vectors_per_program": vectors_per_prog,
            "total_evaluations": len(rand_sources) * vectors_per_prog,
            "failures": rand_failures,
        },
        "phase3c_clean_slice_guard": {
            "four_way_numeric_vs_rustc_and_c": {
                "cases": len(numeric_cases),
                "status_distribution": dict(sorted(numeric_status.items())),
                "mismatches": numeric_mismatches,
            },
            "three_way_cli_raw_bytes_vs_rustc": {
                "cases": len(cli_cases),
                "note": "Compared across proved verdict, rattle build baseline, and rustc (not C slice_guard.h, which takes parsed u64 structs).",
                "status_distribution": dict(sorted(cli_status.items())),
                "mismatches": cli_mismatches,
            },
        },
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RattleX v0.1 targeted .rt frontend differential & mutation fuzz suite.")
    parser.add_argument("--repo-root", type=Path, default=None, help="Path to rattlex repository root")
    parser.add_argument("--compiler", type=Path, default=None, help="Path to bootstrapped rattle compiler binary")
    parser.add_argument("--work", type=Path, default=None, help="Work directory for cached stdlib proofs")
    parser.add_argument("--rustc", default="rustc", help="Independent rustc binary for differential oracle")
    parser.add_argument("--seed", type=int, default=20261226, help="Deterministic PRNG seed")
    parser.add_argument("--sg-muts", type=int, default=200, help="Number of mutated slice_guard programs vs rustc")
    parser.add_argument("--rand-progs", type=int, default=500, help="Number of random Rust/Rattle programs vs rustc")
    parser.add_argument("--clean-numeric", type=int, default=2000, help="Clean slice_guard 4-way numeric cases")
    parser.add_argument("--self-test", action="store_true", help="Run harness self-tests only and exit")
    parser.add_argument("--report", type=Path, default=None, help="Optional path to write JSON report")
    parser.add_argument("--crash-dir", type=Path, default=None, help="Optional directory to save any crash MREs")
    args = parser.parse_args(argv)

    rustc_ver = subprocess.run([args.rustc, "--version"], stdout=subprocess.PIPE, encoding="utf-8", check=True).stdout.strip()
    self_test_res = run_self_tests(args.rustc)
    print(f"[SELF-TEST PASS] {self_test_res} ({rustc_ver})", flush=True)
    if args.self_test:
        return 0

    if args.work is None:
        parser.error("--work is required unless --self-test is set")

    repo_root = args.repo_root.resolve() if args.repo_root else SCRIPT_DIR.parent
    sys.path.insert(0, str(repo_root / "scripts"))
    import check_verdicts as cv  # noqa: E402

    t0 = time.monotonic()
    print(f"[INFO] Preparing Prover (seed={args.seed}, repo={repo_root}, rustc={rustc_ver})...", flush=True)
    prover = cv.make_prover(repo_root, args.compiler, args.work.resolve(), keep=True)
    compiler_sha = cv.sha256_of(prover.compiler)
    print(f"[INFO] Compiler SHA-256: {compiler_sha}", flush=True)

    program_dir = repo_root / "verified_libs" / "slice_guard"
    main_src = (program_dir / "src" / "main.rt").read_text(encoding="utf-8")
    guard_src = (program_dir / "src" / "guard.rt").read_text(encoding="utf-8")
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": cv.MALLOC_TUNING}
    iface_flags = [str(w) for w in prover.interfaces(["core", cv.LIBRARY_BELOW_PROGRAMS])]

    # ---- Phase 1A: 160 deterministic frontend crash/ICE mutations (interface + object --baseline) ----
    t1 = time.monotonic()
    fuzz_cases = build_frontend_fuzz_corpus(main_src, guard_src, args.seed)
    print(f"[PHASE 1A] Running {len(fuzz_cases)} frontend crash/ICE mutations (interface + object --baseline)...", flush=True)

    def run_fuzz_case(item: Tuple[str, str, str, bytes]) -> Dict[str, object]:
        case_id, cat, target, raw_bytes = item
        with tempfile.TemporaryDirectory() as d:
            src_dir = Path(d) / "src"
            shutil.copytree(program_dir / "src", src_dir)
            (src_dir / target).write_bytes(raw_bytes)
            for step_name, extra in (("interface", []), ("object", ["--baseline"])):
                rc, out_txt, crash = run_rattle_step_checked(
                    prover.compiler,
                    prover.rattle,
                    step_name,
                    "fuzz_sg",
                    Path(d) / f"out.{step_name}",
                    [*extra, *iface_flags, src_dir / "main.rt"],
                    env,
                    timeout_s=15,
                )
                if crash is not None:
                    return {
                        "id": case_id,
                        "category": cat,
                        "step": step_name,
                        "status": "TIMEOUT" if rc is None else "CRASH",
                        "reason": crash,
                        "returncode": rc,
                        "output": out_txt[:2000],
                        "target": target,
                        "raw_hex": raw_bytes.hex(),
                    }
                if rc == 1:
                    return {"id": case_id, "category": cat, "step": step_name, "status": "REFUSED", "returncode": 1}
            return {"id": case_id, "category": cat, "step": "object", "status": "ACCEPTED", "returncode": 0}

    workers = min(8, os.cpu_count() or 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        p1a_results = list(pool.map(run_fuzz_case, fuzz_cases))

    p1a_counts = Counter(r["status"] for r in p1a_results)
    p1a_by_cat = Counter((r["category"], r["status"]) for r in p1a_results)
    p1a_crashes = [r for r in p1a_results if r["status"] in ("CRASH", "TIMEOUT")]
    must_refuse_1a = ("parser/builtin_tail_macro", "parser/extern_deref_move_dyn", "typeck/tuple_13_default")
    p1a_unexpected_accepts = [
        r for r in p1a_results if r["id"] in must_refuse_1a and r["status"] != "REFUSED"
    ]
    print(
        f"[PHASE 1A DONE] {len(fuzz_cases)} mutations in {time.monotonic() - t1:.1f}s: "
        f"{dict(p1a_counts)} (crashes/timeouts={len(p1a_crashes)}, must_refuse_escapes={len(p1a_unexpected_accepts)})",
        flush=True,
    )

    # ---- Phase 1B: 20 contract/ghost elaborator fuzz mutations via direct `rattle theorem` (real exit codes!) ----
    t1b = time.monotonic()
    contract_fuzz_cases = build_contract_fuzz_corpus(main_src, guard_src)
    print(f"[PHASE 1B] Running {len(contract_fuzz_cases)} contract/ghost elaborator fuzz mutations via direct `rattle theorem`...", flush=True)
    p1b_results: List[Dict[str, object]] = []
    for case_id, target, raw_bytes in contract_fuzz_cases:
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "mutated"
            shutil.copytree(program_dir, prog)
            (prog / "src" / target).write_bytes(raw_bytes)
            for p in prog.rglob("*.antt"):
                p.write_text(p.read_text(encoding="utf-8").replace("Rattle.slice_guard", "Rattle.mutated"), encoding="utf-8")
            rc, out_txt, crash = run_theorem_for_program_dir(
                prover, prog, "mutated", Path(d), env, cv.antt_files, cv.LIBRARY_BELOW_PROGRAMS, timeout_s=60
            )
            if crash is not None:
                p1b_results.append({
                    "id": case_id,
                    "status": "TIMEOUT" if rc is None else "CRASH",
                    "returncode": rc,
                    "reason": crash,
                    "output": out_txt[:2000],
                })
            elif rc == 0:
                p1b_results.append({"id": case_id, "status": "ACCEPTED", "returncode": 0})
            else:
                p1b_results.append({"id": case_id, "status": "REFUSED", "returncode": rc})

    p1b_counts = Counter(r["status"] for r in p1b_results)
    p1b_rcs = Counter(str(r["returncode"]) for r in p1b_results)
    p1b_crashes = [r for r in p1b_results if r["status"] in ("CRASH", "TIMEOUT")]
    print(
        f"[PHASE 1B DONE] {len(contract_fuzz_cases)} contract mutations in {time.monotonic() - t1b:.1f}s: "
        f"{dict(p1b_counts)} returncodes={dict(p1b_rcs)} (crashes/timeouts={len(p1b_crashes)})",
        flush=True,
    )

    all_crashes = p1a_crashes + p1b_crashes
    if all_crashes and args.crash_dir:
        args.crash_dir.mkdir(parents=True, exist_ok=True)
        for idx, c in enumerate(all_crashes):
            (args.crash_dir / f"crash_{idx:02d}_{c['id'].replace('/', '_')}.json").write_text(
                json.dumps(c, indent=2), encoding="utf-8"
            )

    # ---- Phase 2: 26 compilable semantic/UB/KD-007 mutations (`object`==0, direct `theorem` real rc==1) ----
    t2 = time.monotonic()
    sem_cases = build_semantic_mutations()
    print(f"[PHASE 2] Running {len(sem_cases)} compilable semantic/UB/KD-007 mutations (`object`==0 then direct `theorem`==1)...", flush=True)
    p2_results: List[Dict[str, object]] = []
    for name, expected_re, changes in sem_cases:
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "mutated"
            shutil.copytree(program_dir, prog)
            for rel, old, new in changes:
                txt = (prog / rel).read_text(encoding="utf-8")
                if txt.count(old) != 1:
                    raise RuntimeError(f"mutation {name}: pattern not unique in {rel}: {old!r}")
                (prog / rel).write_text(txt.replace(old, new), encoding="utf-8")
            obj_rc, obj_out, obj_crash = run_rattle_step_checked(
                prover.compiler,
                prover.rattle,
                "object",
                "mutated",
                Path(d) / "mutated.object",
                ["--baseline", *iface_flags, prog / "src" / "main.rt"],
                env,
                timeout_s=15,
            )
            if obj_crash is not None or obj_rc != 0:
                p2_results.append({
                    "id": name,
                    "status": "INVALID_MUTATION_OBJECT_FAILED",
                    "returncode": obj_rc,
                    "output": obj_out[:1000],
                })
                continue
            for p in prog.rglob("*.antt"):
                p.write_text(p.read_text(encoding="utf-8").replace("Rattle.slice_guard", "Rattle.mutated"), encoding="utf-8")
            thm_rc, thm_out, thm_crash = run_theorem_for_program_dir(
                prover, prog, "mutated", Path(d), env, cv.antt_files, cv.LIBRARY_BELOW_PROGRAMS, timeout_s=60
            )
            if thm_crash is not None:
                p2_results.append({
                    "id": name,
                    "status": "TIMEOUT" if thm_rc is None else "CRASH",
                    "returncode": thm_rc,
                    "reason": thm_crash,
                    "output": thm_out[:1000],
                })
            elif thm_rc == 0:
                p2_results.append({"id": name, "status": "ESCAPED_SOUNDNESS", "returncode": 0})
            elif expected_re is not None and not re.search(expected_re, thm_out):
                p2_results.append({
                    "id": name,
                    "status": "WRONG_DIAGNOSTIC",
                    "returncode": thm_rc,
                    "expected": expected_re,
                    "output": thm_out[:1000],
                })
            else:
                p2_results.append({"id": name, "status": "REFUSED", "returncode": thm_rc})

    p2_counts = Counter(r["status"] for r in p2_results)
    p2_rcs = Counter(str(r["returncode"]) for r in p2_results)
    p2_failures = [r for r in p2_results if r["status"] != "REFUSED"]
    print(
        f"[PHASE 2 DONE] {len(sem_cases)} compilable mutations in {time.monotonic() - t2:.1f}s: "
        f"{dict(p2_counts)} returncodes={dict(p2_rcs)} (failures={len(p2_failures)})",
        flush=True,
    )

    # ---- Phase 3: Real Rattle-vs-rustc differential fuzzing + clean slice_guard 4-way/3-way ----
    print("[PHASE 3] Proving clean slice_guard and running Rattle-vs-rustc differential fuzzing...", flush=True)
    with contextlib.redirect_stdout(io.StringIO()):
        proved_exe = prover.prove_program(program_dir)
    proved_sha = cv.sha256_of(proved_exe)
    p3_summary = run_phase3_differential(
        repo_root, prover.compiler, args.rustc, proved_exe, args.seed, args.sg_muts, args.rand_progs, args.clean_numeric
    )

    p3_ok = (
        not p3_summary["phase3a_mutated_slice_guard_vs_rustc"]["failures"]
        and not p3_summary["phase3b_random_programs_vs_rustc"]["failures"]
        and not p3_summary["phase3c_clean_slice_guard"]["four_way_numeric_vs_rustc_and_c"]["mismatches"]
        and not p3_summary["phase3c_clean_slice_guard"]["three_way_cli_raw_bytes_vs_rustc"]["mismatches"]
    )

    report = {
        "seed": args.seed,
        "compiler_sha256": compiler_sha,
        "rustc_version": rustc_ver,
        "slice_guard_verdict_sha256": proved_sha,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
        "self_tests": self_test_res,
        "phase1a_frontend_fuzz": {
            "total": len(fuzz_cases),
            "counts": dict(p1a_counts),
            "by_category": {f"{k[0]}:{k[1]}": v for k, v in sorted(p1a_by_cat.items())},
            "must_refuse_checked": list(must_refuse_1a),
            "must_refuse_escapes": p1a_unexpected_accepts,
            "crashes": p1a_crashes,
        },
        "phase1b_contract_elaborator_fuzz": {
            "total": len(contract_fuzz_cases),
            "counts": dict(p1b_counts),
            "theorem_returncodes": dict(p1b_rcs),
            "accepted_ids": [r["id"] for r in p1b_results if r["status"] == "ACCEPTED"],
            "crashes": p1b_crashes,
        },
        "phase2_semantic_mutations": {
            "total": len(sem_cases),
            "all_compiled_via_object_baseline": all(r["status"] != "INVALID_MUTATION_OBJECT_FAILED" for r in p2_results),
            "counts": dict(p2_counts),
            "theorem_returncodes": dict(p2_rcs),
            "failures": p2_failures,
        },
        "phase3_rattle_vs_rustc_differential": p3_summary,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not all_crashes and not p1a_unexpected_accepts and not p2_failures and p3_ok:
        total_diff = (
            p3_summary["phase3a_mutated_slice_guard_vs_rustc"]["total_comparisons"]
            + p3_summary["phase3b_random_programs_vs_rustc"]["total_evaluations"]
            + p3_summary["phase3c_clean_slice_guard"]["four_way_numeric_vs_rustc_and_c"]["cases"]
            + p3_summary["phase3c_clean_slice_guard"]["three_way_cli_raw_bytes_vs_rustc"]["cases"]
        )
        print(
            f"[PASS] v0.1 .rt frontend differential & mutation fuzz gate passed: "
            f"self-tests OK, {len(fuzz_cases)}+{len(contract_fuzz_cases)} crash-free frontend/contract mutations, "
            f"{len(sem_cases)}/{len(sem_cases)} compilable semantic/UB/KD-007 mutations refused (real rc=1), "
            f"{args.sg_muts + args.rand_progs + 1} programs / {total_diff} Rattle-vs-rustc differential checks matched (0 mismatches)."
        )
        return 0
    print("[FAIL] Findings detected — see report / stdout above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
