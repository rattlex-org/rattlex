#!/usr/bin/env python3
"""Unit & red-team regression tests for scripts/check_theorem_signatures.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from check_theorem_signatures import (
    LockFile,
    TheoremEntry,
    find_public_theorems_in_src,
    format_lock_file,
    parse_antt_core_stdout,
    parse_lock_file,
    verify_declaration_counts,
    verify_entries,
    verify_no_unlisted_public_theorems,
)


def make_stdout(
    cache_dir: str,
    stmt_line: str,
    def_line: str = "record SegmentLayout : Type 0 where\n  block_size : ℕ",
    rests: int = 120,
    axioms: str = "none",
    kernels: tuple[str, ...] = ("new", "proved"),
) -> str:
    hdr = []
    for k in kernels:
        hdr.append(f"kernel: {k}")
        hdr.append(
            f'"{cache_dir}": 31 modules checked; '
            "not checked: 0 files with statements alone, 0 second files with the same items; "
            f'not read: 1 other file, the folder "{cache_dir}/records"'
        )
    hdr.append("checked: 3681 items")
    hdr.append("native extensions enabled: nat; items that took an answer from native code: 1124")
    hdr.append("")
    body = [
        def_line,
        "",
        stmt_line,
        f"-- it rests on {rests} other items; items that took an answer from native code: 4; axioms: {axioms}",
        "passed",
    ]
    return "\n".join(hdr + body) + "\n"


ORIG_STMT = (
    '"rattlex_core.SegmentAddr.distinct_slots_disjoint" : (s : SegmentLayout) → (i j : ℕ) → '
    "i < 64 → j < 64 → i ≢ j → (slot_ptr s i + s.block_size ≤ slot_ptr s j) ⊎ "
    "(slot_ptr s j + s.block_size ≤ slot_ptr s i)"
)


class TestTheoremSignatureLock(unittest.TestCase):
    def test_deterministic_across_temp_dirs_and_proof_body_refactors(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out1 = make_stdout("/tmp/tmp.AAA111", ORIG_STMT, rests=120)
        out2 = make_stdout("/tmp/tmp.ZZZ999", ORIG_STMT, rests=999)
        p1 = parse_antt_core_stdout(out1, names, "both")
        p2 = parse_antt_core_stdout(out2, names, "both")
        self.assertEqual(p1, p2)

    def test_rejects_custom_axiom(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out = make_stdout("/tmp/c", ORIG_STMT, axioms="cheat_ax")
        with self.assertRaisesRegex(ValueError, "forbidden axioms"):
            parse_antt_core_stdout(out, names, "both")

    def test_rejects_single_kernel_when_both_required(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out = make_stdout("/tmp/c", ORIG_STMT, kernels=("new",))
        with self.assertRaisesRegex(ValueError, "expected both 'new' and 'proved'"):
            parse_antt_core_stdout(out, names, "both")

    def test_roundtrip_blocks_statement_hollowing_and_def_tampering(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        seed = LockFile(
            kernel="both",
            allow_native_ext="nat",
            axioms="none",
            entries=[
                TheoremEntry(
                    name=names[0],
                    kind="substantive",
                    block_sha256="",
                    statement="",
                )
            ],
            module_declarations={},
        )
        p_orig = parse_antt_core_stdout(make_stdout("/tmp/c1", ORIG_STMT), names, "both")
        with tempfile.TemporaryDirectory() as td:
            lock_path = Path(td) / "THEOREM_SIGNATURES.lock"
            lock_path.write_text(format_lock_file(seed, p_orig), encoding="utf-8")
            loaded = parse_lock_file(lock_path)

            self.assertEqual(verify_entries(loaded, p_orig), [])

            # Attack A: hollow theorem conclusion to `s.base_addr ≡ s.base_addr`
            hollowed_stmt = (
                '"rattlex_core.SegmentAddr.distinct_slots_disjoint" : '
                "(s : SegmentLayout) → (i j : ℕ) → i < 64 → j < 64 → i ≢ j → s.base_addr ≡ s.base_addr"
            )
            p_hollow = parse_antt_core_stdout(make_stdout("/tmp/c2", hollowed_stmt), names, "both")
            errs_a = verify_entries(loaded, p_hollow)
            self.assertEqual(len(errs_a), 1)
            self.assertIn("THEOREM STATEMENT CHANGED / HOLLOWED", errs_a[0])

            # Attack B: keep statement identical, secretly tamper referenced definition
            p_def_tamper = parse_antt_core_stdout(
                make_stdout(
                    "/tmp/c3",
                    ORIG_STMT,
                    def_line="record SegmentLayout : Type 0 where\n  block_size : Bool",
                ),
                names,
                "both",
            )
            errs_b = verify_entries(loaded, p_def_tamper)
            self.assertEqual(len(errs_b), 1)
            self.assertIn("REFERENCED DEFINITION CHANGED", errs_b[0])

    def test_rejects_unlisted_public_trivial_theorems_and_all_three_variants(self) -> None:
        lock = LockFile(
            kernel="both",
            allow_native_ext="nat",
            axioms="none",
            entries=[
                TheoremEntry(
                    name="rattlex_core.Demo.real_thm",
                    kind="substantive",
                    block_sha256="0" * 64,
                    statement="...",
                )
            ],
            module_declarations={"Demo.antt": 4, "Lib.antt": 0},
            total_admitted_declarations=4,
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            (src / "Lib.antt").write_text("pub mod Demo\n", encoding="utf-8")
            (src / "Demo.antt").write_text(
                "-- comment pub fake_comment : ℕ\n"
                "{- nested {- pub block_comment : ℕ -} -}\n"
                "pub record Foo : Type 0 where\n"
                "  pub field_a : ℕ\n"
                "abbrev pub helper_fn : ℕ → ℕ\n"
                "helper_fn x = x\n"
                "private_lemma : (x : ℕ) → x ≤ x\n"
                "private_lemma x = omega\n"
                "pub real_thm : (x : ℕ) → x ≡ x\n"
                "real_thm x = refl\n",
                encoding="utf-8",
            )
            # Clean source with only locked `real_thm` passes
            self.assertEqual(verify_no_unlisted_public_theorems(lock, src), [])

            # Variant 1: plain `pub impressive_name : (x : ℕ) → x ≤ x`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write("pub impressive_name : (x : ℕ) → x ≤ x\nimpressive_name x = omega\n")
            errs1 = verify_no_unlisted_public_theorems(lock, src)
            self.assertEqual(len(errs1), 1)
            self.assertIn("rattlex_core.Demo.impressive_name", errs1[0])

            # Variant 2: `unfoldable pub fake_unfoldable : (x : ℕ) → x ≤ x`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write("unfoldable pub fake_unfoldable : (x : ℕ) → x ≤ x\nfake_unfoldable x = omega\n")

            # Variant 3: alias-hidden `abbrev pub` (no `≤` or `≡` in signature line)
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write(
                    "abbrev HiddenProp : Type 0\nHiddenProp = (x : ℕ) → x ≤ x\n"
                    "abbrev pub fake_alias : HiddenProp\nfake_alias x = omega\n"
                )

            # Variant 4: nested `mod Sub where` indented `pub`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write(
                    "mod Sub where\n"
                    "  pub nested_fake : (x : ℕ) → x ≤ x\n"
                    "  nested_fake x = omega\n"
                )

            errs_all = verify_no_unlisted_public_theorems(lock, src)
            joined = "\n".join(errs_all)
            self.assertIn("rattlex_core.Demo.impressive_name", joined)
            self.assertIn("rattlex_core.Demo.fake_unfoldable", joined)
            self.assertIn("rattlex_core.Demo.fake_alias", joined)
            self.assertIn("rattlex_core.Demo.Sub.nested_fake", joined)

    def test_compiler_declaration_count_lock_catches_any_added_decl(self) -> None:
        lock = LockFile(
            kernel="both",
            allow_native_ext="nat",
            axioms="none",
            entries=[],
            module_declarations={"Lib.antt": 0, "SegmentAddr.antt": 6},
            total_admitted_declarations=6,
        )
        ok_log = (
            "src/Lib.antt: 0 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "src/SegmentAddr.antt: 6 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "antt-project.json: library `rattlex_core`: 2 module(s), 6 declaration(s) admitted, 0 not\n"
        )
        self.assertEqual(verify_declaration_counts(lock, ok_log), [])

        # Adding ANY declaration (6 -> 7) fails immediately at compiler level
        tampered_log = (
            "src/Lib.antt: 0 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "src/SegmentAddr.antt: 7 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "antt-project.json: library `rattlex_core`: 2 module(s), 7 declaration(s) admitted, 0 not\n"
        )
        errs = verify_declaration_counts(lock, tampered_log)
        self.assertTrue(any("TOTAL ADMITTED DECLARATION COUNT MISMATCH" in e for e in errs))
        self.assertTrue(any("DECLARATION COUNT CHANGED in SegmentAddr.antt" in e for e in errs))

    def test_live_repo_has_zero_unlisted_public_theorems(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        lock_path = repo_root / "THEOREM_SIGNATURES.lock"
        src_dir = repo_root / "verified_libs" / "rattlex_core" / "src"
        lock = parse_lock_file(lock_path)
        discovered, parse_errs = find_public_theorems_in_src(src_dir)
        self.assertEqual(parse_errs, [])
        self.assertEqual(discovered, {e.name for e in lock.entries})
        self.assertEqual(verify_no_unlisted_public_theorems(lock, src_dir), [])
        self.assertEqual(lock.total_admitted_declarations, 103)
        self.assertEqual(sum(lock.module_declarations.values()), 103)


if __name__ == "__main__":
    unittest.main()
