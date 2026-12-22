#!/usr/bin/env python3
"""Unit tests for scripts/check_assumptions.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from check_assumptions import (
    detect_protected_changes,
    iter_project_files,
    parse_active_assumptions,
    scan_file,
    verify_spec_lock,
    write_spec_lock,
)


SAMPLE_LEDGER = """# Test Ledger
| Assumption ID | 状态 | 适用范围 |
| :--- | :--- | :--- |
| `ASM-001` | `ACTIVE` | x86 |
| `ASM-004` | `ACTIVE` | ffi |
| `ASM-005` | `ACTIVE` | tier0 |
| `ASM-099` | `RETIRED` | old |
"""


class TestCheckAssumptions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ledger = self.root / "TRUST_LEDGER.md"
        self.ledger.write_text(SAMPLE_LEDGER, encoding="utf-8")
        self.active = parse_active_assumptions(self.ledger)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_parse_active_only(self) -> None:
        self.assertEqual(self.active, {"ASM-001", "ASM-004", "ASM-005"})

    def test_valid_annotated_assumption_passes(self) -> None:
        src = self.root / "ffi_guard.rt"
        src.write_text(
            "// ASSUME_ID(ASM-004)\nassume(external_buf_not_freed);\n",
            encoding="utf-8",
        )
        violations, debt = scan_file(src, self.root, self.active, strict_tier2=True)
        self.assertEqual(violations, [])
        self.assertEqual(debt, 0)

    def test_unannotated_axiom_fails(self) -> None:
        src = self.root / "bad.antt"
        src.write_text("axiom magic_bypass : False\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.active)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "UNANNOTATED_AXIOM")

    def test_retired_assumption_fails(self) -> None:
        src = self.root / "retired.rt"
        src.write_text("// ASSUME_ID(ASM-099)\nassume(old_rule);\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.active)
        codes = {v.code for v in violations}
        self.assertIn("UNREGISTERED_ASSUMPTION", codes)

    def test_sorry_placeholder_fails(self) -> None:
        src = self.root / "incomplete.antt"
        src.write_text("theorem foo : True := sorry\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.active)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "PROOF_PLACEHOLDER")

    def test_antt_hole_fails_but_get_elem_qmark_passes(self) -> None:
        bad = self.root / "hole.antt"
        bad.write_text("foo x = ?todo\n", encoding="utf-8")
        v_bad, _ = scan_file(bad, self.root, self.active)
        self.assertEqual([v.code for v in v_bad], ["PROOF_PLACEHOLDER"])

        good = self.root / "clean.antt"
        good.write_text(
            "-- comment with ?ignored_in_comment\n"
            "from native.List use get_elem?\n"
            "bar xs i = get_elem? xs i\n",
            encoding="utf-8",
        )
        v_good, _ = scan_file(good, self.root, self.active)
        self.assertEqual(v_good, [])

    def test_bazel_proved_false_fails(self) -> None:
        bzl = self.root / "BUILD.bazel"
        bzl.write_text("rattle_library(name = 'x', proved = False)\n", encoding="utf-8")
        violations, _ = scan_file(bzl, self.root, self.active)
        self.assertEqual([v.code for v in violations], ["UNPROVED_FLAG"])

    def test_asm005_allowed_in_tier0_blocked_in_strict_tier2(self) -> None:
        src = self.root / "arena.rt"
        src.write_text("// ASSUME_TODO(ASM-005)\nassume(vma_bound);\n", encoding="utf-8")
        v_tier0, debt0 = scan_file(src, self.root, self.active, strict_tier2=False)
        self.assertEqual(v_tier0, [])
        self.assertEqual(debt0, 1)

        v_tier2, debt2 = scan_file(src, self.root, self.active, strict_tier2=True)
        self.assertEqual(debt2, 1)
        self.assertTrue(any(v.code == "TIER2_DEBT_FORBIDDEN" for v in v_tier2))

    def test_unproved_flag_blocked_in_shell(self) -> None:
        sh = self.root / "build.sh"
        sh.write_text("rattlex build --unproved\n", encoding="utf-8")
        violations, _ = scan_file(sh, self.root, self.active)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "UNPROVED_FLAG")

    def test_protected_path_detection(self) -> None:
        hits = detect_protected_changes(
            [
                "runtime/arena_heap/pool.rt",
                "verified_libs/rattlex_core/src/Bitmap64.antt",
                "tasks/demo.spec",
                "TRUST_LEDGER.md",
                "SPEC_LOCK.sha256",
                "THEOREM_SIGNATURES.lock",
                "scripts/check_theorem_signatures.py",
                "tasks/P1-01/NorthStar.antt",
                "models/x86_64/vnni.antt",
                "antt/kernels/judge/src/lib.rs",
                "antt/kernels/proved/src/lib.rs",
                "antt/crates/antt-bytes/src/wire.rs",
                "rattle/logic/mir/Lib.antt",
                "x86-model/x86/Lib.antt",
            ]
        )
        self.assertEqual(
            hits,
            [
                "tasks/demo.spec",
                "TRUST_LEDGER.md",
                "SPEC_LOCK.sha256",
                "THEOREM_SIGNATURES.lock",
                "scripts/check_theorem_signatures.py",
                "tasks/P1-01/NorthStar.antt",
                "models/x86_64/vnni.antt",
                "antt/kernels/judge/src/lib.rs",
                "antt/kernels/proved/src/lib.rs",
                "antt/crates/antt-bytes/src/wire.rs",
                "rattle/logic/mir/Lib.antt",
                "x86-model/x86/Lib.antt",
            ],
        )

    def test_spec_lock_roundtrip_and_tamper_detection(self) -> None:
        spec = self.root / "tasks" / "demo.spec"
        spec.parent.mkdir(parents=True)
        spec.write_text("spec fn f(x: u64) -> u64 ensures result == x;\n", encoding="utf-8")
        lock_file = self.root / "SPEC_LOCK.sha256"

        locked = write_spec_lock(self.root, lock_file)
        self.assertEqual(locked, ["TRUST_LEDGER.md", "tasks/demo.spec"])
        self.assertEqual(verify_spec_lock(self.root, lock_file), [])

        # 1-byte tamper must be caught
        spec.write_text("spec fn f(x: u64) -> u64 ensures result != x;\n", encoding="utf-8")
        tamper_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_MISMATCH" for v in tamper_v))

        # Restore, then add an untracked .spec file
        spec.write_text("spec fn f(x: u64) -> u64 ensures result == x;\n", encoding="utf-8")
        extra = self.root / "tasks" / "untracked.spec"
        extra.write_text("spec fn g() -> bool;\n", encoding="utf-8")
        untracked_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_UNTRACKED" for v in untracked_v))

        # Remove untracked, delete locked file -> must report missing
        extra.unlink()
        spec.unlink()
        missing_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_MISSING" for v in missing_v))

    def test_upstream_dirs_skipped_by_default(self) -> None:
        upstream_fixture = self.root / "rattle" / "tests" / "fixture.rt"
        upstream_fixture.parent.mkdir(parents=True)
        upstream_fixture.write_text("theorem t := sorry\n", encoding="utf-8")

        rattlex_file = self.root / "runtime" / "ok.rt"
        rattlex_file.parent.mkdir(parents=True)
        rattlex_file.write_text("fn ok() -> u64 { 1 }\n", encoding="utf-8")

        default_files = [p.relative_to(self.root).as_posix() for p in iter_project_files(self.root)]
        self.assertEqual(default_files, ["runtime/ok.rt"])

        all_files = [
            p.relative_to(self.root).as_posix()
            for p in iter_project_files(self.root, include_upstream=True)
        ]
        self.assertEqual(all_files, ["rattle/tests/fixture.rt", "runtime/ok.rt"])


if __name__ == "__main__":
    unittest.main()
