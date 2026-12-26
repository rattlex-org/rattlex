#!/usr/bin/env python3
"""
Targeted Rattle `.rt` Frontend Differential & Mutation Fuzz Harness for `verified_libs/slice_guard/`.

Implements the `v0.1` pre-release hardening gate from `BLUEPRINT.md` Section 3 (Issue #13 / U1-02):
  1A. Frontend Crash/ICE Fuzzing (160 deterministic mutations across lexer, parser, macro expansion,
      name resolution, typeck, borrowck, and MIR lowering via `interface` + `object --baseline`):
      asserts zero compiler crashes, signals, Rust panics, ICEs, or timeouts.
  1B. Contract & Ghost Elaborator Crash/ICE Fuzzing (20 deterministic mutations inside `ensures`,
      `requires`, and `ghost` blocks run through `rattle theorem` / `antt-facade`): asserts zero
      crashes, panics, ICEs, or timeouts in contract parsing and elaboration.
  2.  Deep Semantic, UB/Termination & `KD-007` Contract Soundness Mutation Matrix (26 surgical
      mutations of `slice_guard`): mechanically asserts EVERY mutation FIRST compiles cleanly with
      `rattle object --baseline` (exit 0, proving no accidental syntax/type typos), and is then
      cleanly refused by `rattle theorem` (with exact pattern-diagnostic matching on all 4 `KD-007`
      contract attacks).
  3.  Triple Differential Execution Check (proved `verdict` binary vs. unproved `rattle build`
      baseline binary vs. C `slice_guard.h` oracle across 2,600 fresh-seed numeric & malformed /
      non-UTF-8 raw-byte CLI cases covering all exit codes 0..7 with >= 50 cases each): asserts 0
      mismatches.

Usage:
  python3 -I scripts/fuzz_slice_guard_frontend.py \
      --work ~/.cache/rattlex-verdicts \
      --seed 20261226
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


def is_crash(returncode: int, output: str) -> str | None:
    if returncode < 0:
        return f"killed by signal {-returncode}"
    if returncode not in (0, 1):
        return f"unexpected exit status {returncode}"
    lower = output.lower()
    for marker in PANIC_PATTERNS:
        if marker.lower() in lower:
            return f"panic/ICE marker detected: {marker!r}"
    return None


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
    """26 mutations that MUST compile cleanly (`rattle object` exit 0) and be refused by `rattle theorem`.

    Each entry is (id, optional_expected_error_regex, ((file, old, new), ...)).
    """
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


def run_differential_check(
    repo_root: Path, compiler: Path, proved_exe: Path, seed: int, num_random: int
) -> Dict[str, object]:
    """Compare proved verdict binary, unproved baseline build binary, and C `slice_guard.h` oracle."""
    rng = random.Random(seed)
    limit = 1 << 64
    rattle_dir = repo_root / "rattle"
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        baseline_exe = tmp / "slice_guard_baseline"
        libs = (
            "core=library/core/src/lib.rt",
            "os=library/os/src/lib.rt,core",
            "access=library/access/src/lib.rt,core,os",
            "global=library/global/src/lib.rt,core",
            "heap=library/heap/src/lib.rt,core,os,access",
            "alloc=library/alloc/src/lib.rt,core,global",
            "std=library/std/src/lib.rt,core,os,access,global,heap,alloc",
        )
        built = subprocess.run(
            [
                str(compiler),
                "build",
                "--unproved",
                "--library-crates",
                "core,os,access,heap,global,alloc,std",
                "--crate-name",
                "slice_guard",
                "--output",
                str(baseline_exe),
                *libs,
                f"slice_guard={repo_root / 'verified_libs' / 'slice_guard' / 'src' / 'main.rt'},core,std",
            ],
            cwd=rattle_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        )
        if built.returncode != 0:
            raise RuntimeError(f"baseline build of slice_guard failed:\n{built.stdout}")

        c_src = tmp / "oracle.c"
        c_exe = tmp / "oracle"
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

        numeric_cases: List[List[int]] = []
        for _ in range(num_random):
            a = rand_slice(None)
            b = rand_slice((a[0], a[0] + a[1] * a[2]))
            numeric_cases.append(a + b if rng.random() < 0.5 else b + a)

        c_in = "".join(" ".join(map(str, c)) + "\n" for c in numeric_cases)
        c_answers = [
            int(line)
            for line in subprocess.run([str(c_exe)], input=c_in, stdout=subprocess.PIPE, encoding="ascii", check=True)
            .stdout.splitlines()
        ]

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

        status_counts: Counter[int] = Counter()
        mismatches: List[str] = []

        for idx, (case, c_ans) in enumerate(zip(numeric_cases, c_answers)):
            argv = [str(n) for n in case]
            p_rc = subprocess.run([str(proved_exe), *argv], timeout=10).returncode
            b_rc = subprocess.run([str(baseline_exe), *argv], timeout=10).returncode
            status_counts[p_rc] += 1
            if p_rc != b_rc or p_rc != c_ans:
                mismatches.append(f"numeric[{idx}] {case}: proved={p_rc}, baseline={b_rc}, c={c_ans}")
                if len(mismatches) >= 10:
                    break

        for idx, (raw_argv, expected_rc) in enumerate(cli_cases):
            p_rc = subprocess.run([os.fsencode(proved_exe), *raw_argv], timeout=10).returncode
            b_rc = subprocess.run([os.fsencode(baseline_exe), *raw_argv], timeout=10).returncode
            status_counts[p_rc] += 1
            if p_rc != b_rc or (expected_rc is not None and p_rc != expected_rc):
                mismatches.append(
                    f"cli[{idx}] {raw_argv!r}: proved={p_rc}, baseline={b_rc}, expected={expected_rc}"
                )

        if set(status_counts) != set(range(8)) or min(status_counts.values()) < 50:
            mismatches.append(f"insufficient status coverage across 0..7: {sorted(status_counts.items())}")

    return {
        "numeric_cases": len(numeric_cases),
        "cli_raw_byte_cases": len(cli_cases),
        "total_cases": len(numeric_cases) + len(cli_cases),
        "status_distribution": dict(sorted(status_counts.items())),
        "mismatches": mismatches,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RattleX v0.1 targeted .rt frontend differential & mutation fuzz suite.")
    parser.add_argument("--repo-root", type=Path, default=None, help="Path to rattlex repository root")
    parser.add_argument("--compiler", type=Path, default=None, help="Path to bootstrapped rattle compiler binary")
    parser.add_argument("--work", type=Path, required=True, help="Work directory for cached stdlib proofs")
    parser.add_argument("--seed", type=int, default=20261226, help="Deterministic PRNG seed")
    parser.add_argument("--diff-cases", type=int, default=2500, help="Number of random numeric differential cases")
    parser.add_argument("--report", type=Path, default=None, help="Optional path to write JSON report")
    parser.add_argument("--crash-dir", type=Path, default=None, help="Optional directory to save any crash MREs")
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve() if args.repo_root else SCRIPT_DIR.parent
    sys.path.insert(0, str(repo_root / "scripts"))
    import check_verdicts as cv  # noqa: E402

    t0 = time.monotonic()
    print(f"[INFO] Preparing Prover (seed={args.seed}, repo={repo_root})...", flush=True)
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
                cmd = [
                    str(prover.compiler),
                    step_name,
                    *extra,
                    "--crate-name",
                    "fuzz_sg",
                    "--output",
                    str(Path(d) / f"out.{step_name}"),
                    *iface_flags,
                    str(src_dir / "main.rt"),
                ]
                try:
                    done = subprocess.run(
                        cmd, cwd=prover.rattle, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15
                    )
                    out_txt = done.stdout.decode("utf-8", errors="replace")
                    crash = is_crash(done.returncode, out_txt)
                    if crash is not None:
                        return {
                            "id": case_id,
                            "category": cat,
                            "step": step_name,
                            "status": "CRASH",
                            "reason": crash,
                            "returncode": done.returncode,
                            "output": out_txt[:2000],
                            "target": target,
                            "raw_hex": raw_bytes.hex(),
                        }
                    if done.returncode == 1:
                        return {"id": case_id, "category": cat, "step": step_name, "status": "REFUSED", "returncode": 1}
                except subprocess.TimeoutExpired:
                    return {
                        "id": case_id,
                        "category": cat,
                        "step": step_name,
                        "status": "TIMEOUT",
                        "reason": "exceeded 15s timeout",
                        "target": target,
                        "raw_hex": raw_bytes.hex(),
                    }
            return {"id": case_id, "category": cat, "step": "object", "status": "ACCEPTED", "returncode": 0}

    workers = min(8, os.cpu_count() or 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        p1a_results = list(pool.map(run_fuzz_case, fuzz_cases))

    p1a_counts = Counter(r["status"] for r in p1a_results)
    p1a_by_cat = Counter((r["category"], r["status"]) for r in p1a_results)
    p1a_crashes = [r for r in p1a_results if r["status"] in ("CRASH", "TIMEOUT")]
    print(
        f"[PHASE 1A DONE] {len(fuzz_cases)} mutations in {time.monotonic() - t1:.1f}s: "
        f"{dict(p1a_counts)} (crashes/timeouts={len(p1a_crashes)})",
        flush=True,
    )

    # ---- Phase 1B: 20 contract-block & ghost frontend fuzz mutations via `rattle theorem` ----
    t1b = time.monotonic()
    contract_fuzz_cases = build_contract_fuzz_corpus(main_src, guard_src)
    print(f"[PHASE 1B] Running {len(contract_fuzz_cases)} contract/ghost elaborator fuzz mutations via `rattle theorem`...", flush=True)
    p1b_results: List[Dict[str, object]] = []
    for case_id, target, raw_bytes in contract_fuzz_cases:
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "mutated"
            shutil.copytree(program_dir, prog)
            (prog / "src" / target).write_bytes(raw_bytes)
            for p in prog.rglob("*.antt"):
                p.write_text(p.read_text(encoding="utf-8").replace("Rattle.slice_guard", "Rattle.mutated"), encoding="utf-8")
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    prover.prove_program(prog)
                p1b_results.append({"id": case_id, "status": "ACCEPTED"})
            except cv.Refused as err:
                msg = str(err)
                crash = is_crash(1, msg)
                if crash is not None:
                    p1b_results.append({"id": case_id, "status": "CRASH", "reason": crash, "output": msg[:2000]})
                else:
                    p1b_results.append({"id": case_id, "status": "REFUSED"})

    p1b_counts = Counter(r["status"] for r in p1b_results)
    p1b_crashes = [r for r in p1b_results if r["status"] == "CRASH"]
    print(
        f"[PHASE 1B DONE] {len(contract_fuzz_cases)} contract mutations in {time.monotonic() - t1b:.1f}s: "
        f"{dict(p1b_counts)} (crashes={len(p1b_crashes)})",
        flush=True,
    )

    all_crashes = p1a_crashes + p1b_crashes
    if all_crashes and args.crash_dir:
        args.crash_dir.mkdir(parents=True, exist_ok=True)
        for idx, c in enumerate(all_crashes):
            (args.crash_dir / f"crash_{idx:02d}_{c['id'].replace('/', '_')}.json").write_text(
                json.dumps(c, indent=2), encoding="utf-8"
            )

    # ---- Phase 2: 26 semantic/UB/KD-007 mutations (MUST compile with `object`, MUST fail `theorem`) ----
    t2 = time.monotonic()
    sem_cases = build_semantic_mutations()
    print(f"[PHASE 2] Running {len(sem_cases)} compilable semantic/UB/KD-007 mutations (`object`==0 then `theorem`==1)...", flush=True)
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
            # Mechanically prove the mutation is valid, compilable Rattle code (not a syntax/type typo!)
            obj_check = subprocess.run(
                [
                    str(prover.compiler),
                    "object",
                    "--baseline",
                    "--crate-name",
                    "mutated",
                    "--output",
                    str(Path(d) / "mutated.object"),
                    *iface_flags,
                    str(prog / "src" / "main.rt"),
                ],
                cwd=prover.rattle,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            if obj_check.returncode != 0:
                p2_results.append({
                    "id": name,
                    "status": "INVALID_MUTATION_OBJECT_FAILED",
                    "returncode": obj_check.returncode,
                    "output": obj_check.stdout[:1000],
                })
                continue
            for p in prog.rglob("*.antt"):
                p.write_text(p.read_text(encoding="utf-8").replace("Rattle.slice_guard", "Rattle.mutated"), encoding="utf-8")
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    prover.prove_program(prog)
                p2_results.append({"id": name, "status": "ESCAPED_SOUNDNESS"})
            except cv.Refused as err:
                msg = str(err)
                crash = is_crash(1, msg)
                if crash is not None:
                    p2_results.append({"id": name, "status": "CRASH", "reason": crash, "output": msg[:1000]})
                elif expected_re is not None and not re.search(expected_re, msg):
                    p2_results.append({
                        "id": name,
                        "status": "WRONG_DIAGNOSTIC",
                        "expected": expected_re,
                        "output": msg[:1000],
                    })
                else:
                    p2_results.append({"id": name, "status": "REFUSED"})

    p2_counts = Counter(r["status"] for r in p2_results)
    p2_failures = [r for r in p2_results if r["status"] != "REFUSED"]
    print(
        f"[PHASE 2 DONE] {len(sem_cases)} compilable mutations in {time.monotonic() - t2:.1f}s: "
        f"{dict(p2_counts)} (failures={len(p2_failures)})",
        flush=True,
    )

    # ---- Phase 3: Triple differential check (proved verdict vs unproved baseline vs C oracle) ----
    t3 = time.monotonic()
    print(f"[PHASE 3] Proving clean slice_guard and running {args.diff_cases}+100 triple-differential cases...", flush=True)
    with contextlib.redirect_stdout(io.StringIO()):
        proved_exe = prover.prove_program(program_dir)
    proved_sha = cv.sha256_of(proved_exe)
    p3_summary = run_differential_check(repo_root, prover.compiler, proved_exe, args.seed, args.diff_cases)
    print(
        f"[PHASE 3 DONE] {p3_summary['total_cases']} cases in {time.monotonic() - t3:.1f}s: "
        f"mismatches={len(p3_summary['mismatches'])}, distribution={p3_summary['status_distribution']}, "
        f"proved_sha={proved_sha}",
        flush=True,
    )

    report = {
        "seed": args.seed,
        "compiler_sha256": compiler_sha,
        "slice_guard_verdict_sha256": proved_sha,
        "elapsed_seconds": round(time.monotonic() - t0, 2),
        "phase1a_frontend_fuzz": {
            "total": len(fuzz_cases),
            "counts": dict(p1a_counts),
            "by_category": {f"{k[0]}:{k[1]}": v for k, v in sorted(p1a_by_cat.items())},
            "crashes": p1a_crashes,
        },
        "phase1b_contract_elaborator_fuzz": {
            "total": len(contract_fuzz_cases),
            "counts": dict(p1b_counts),
            "accepted_ids": [r["id"] for r in p1b_results if r["status"] == "ACCEPTED"],
            "crashes": p1b_crashes,
        },
        "phase2_semantic_mutations": {
            "total": len(sem_cases),
            "all_compiled_via_object_baseline": all(r["status"] != "INVALID_MUTATION_OBJECT_FAILED" for r in p2_results),
            "counts": dict(p2_counts),
            "failures": p2_failures,
        },
        "phase3_triple_differential": p3_summary,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    ok = not all_crashes and not p2_failures and not p3_summary["mismatches"]
    if ok:
        print(
            f"[PASS] slice_guard .rt frontend fuzz & mutation gate passed: "
            f"{len(fuzz_cases)}+{len(contract_fuzz_cases)} crash-free frontend/contract mutations, "
            f"{len(sem_cases)}/{len(sem_cases)} compilable semantic/UB/KD-007 mutations refused, "
            f"{p3_summary['total_cases']}/{p3_summary['total_cases']} triple-differential cases matched."
        )
        return 0
    print("[FAIL] Findings detected — see report / stdout above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
