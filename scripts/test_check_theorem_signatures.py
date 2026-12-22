#!/usr/bin/env python3
"""Unit tests for scripts/check_theorem_signatures.py (anti-hollowing guard)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from check_theorem_signatures import (
    LockFile,
    TheoremEntry,
    format_lock_file,
    parse_antt_core_stdout,
    parse_lock_file,
    verify_entries,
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
        )
        p_orig = parse_antt_core_stdout(make_stdout("/tmp/c1", ORIG_STMT), names, "both")
        with tempfile.TemporaryDirectory() as td:
            lock_path = Path(td) / "THEOREM_SIGNATURES.lock"
            lock_path.write_text(format_lock_file(seed, p_orig), encoding="utf-8")
            loaded = parse_lock_file(lock_path)

            # Exact match passes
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


if __name__ == "__main__":
    unittest.main()
