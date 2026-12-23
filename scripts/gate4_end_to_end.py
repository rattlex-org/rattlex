#!/usr/bin/env python3
"""
End-to-end tests of scripts/check_verdicts.py with the real compiler.

Each attack is a change to `verified_libs/slice_guard` that has to cost the program its verdict. The
name doesn't start with `test_`, so that `unittest discover` in Gate 1, which has no compiler, leaves
it out. RATTLEX_VERDICTS names the folder that check_verdicts.py was given as `--work`, and
RATTLEX_COMPILER the compiler, if it was given one.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from check_verdicts import PROGRAMS, ROOT, Refused, check_compiler, make_prover

PROGRAM = ROOT / PROGRAMS / "slice_guard"
MAIN, GUARD, SPEC = "src/main.rt", "src/guard.rt", "specs/Lib.antt"
LIB, ARGUMENTS, GUARANTEE = "proofs/Lib.antt", "proofs/Arguments.antt", "proofs/Guarantee.antt"
CLAIM = "\n    ensures { result ≡ specs.status this-call.inputs.arguments }"


class TestGate4EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        compiler = os.environ.get("RATTLEX_COMPILER")
        with contextlib.redirect_stdout(io.StringIO()):
            cls.prover = make_prover(ROOT, Path(compiler) if compiler else None, Path(os.environ["RATTLEX_VERDICTS"]), True)

    def prove_with(self, *changes) -> None:
        """Prove a copy of the program. Each change is a file, a text there and what takes its place, or a new file."""
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "attacked"
            shutil.copytree(PROGRAM, program)
            for name, old, new in changes:
                text = (program / name).read_text(encoding="utf-8") if old else ""
                self.assertEqual(text.count(old) if old else 1, 1, old)
                (program / name).write_text(text.replace(old, new) if old else new, encoding="utf-8")
            for path in program.rglob("*.antt"):  # The crate has its folder's name
                path.write_text(path.read_text(encoding="utf-8").replace("Rattle.slice_guard", "Rattle.attacked"), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.prover.prove_program(program)

    def assert_refused(self, reason: str, *changes) -> None:
        with self.subTest(changes[0][2]), self.assertRaisesRegex(Refused, reason):
            self.prove_with(*changes)

    def test_a_copy_and_a_comment_pass(self) -> None:
        self.prove_with((GUARD, "//! The checks", "//! All the checks"))

    def test_wrong_code_is_refused(self) -> None:
        for name, old, new in (
            (GUARD, "slice.elem_size == 0 || ", ""),
            (GUARD, " || !slice.align.is_power_of_two()", " || slice.align == 0"),
            (GUARD, "slice.ptr == 0", "false"),
            (GUARD, "slice.ptr.checked_add(byte_len).is_none()", "false"),
            (GUARD, "return Err(3);", "return Err(4);"),
            (GUARD, "source.ptr + source_len <= target.ptr", "source.ptr + source_len < target.ptr"),
            (GUARD, "        5\n", "        0\n"),
            (MAIN, "    guard::decide(source, target)", "    0"),
            (MAIN, "arguments.next_bytes().is_some()", "false"),
        ):
            self.assert_refused("the `theorem` step", (name, old, new))

    def test_a_weaker_claim_is_refused(self) -> None:
        anything = "\n    ensures { (status : ℕ) × (result ≡ status) }"
        for new in ("", anything):
            self.assert_refused("Guarantee.antt", (MAIN, CLAIM, new))
        self.assert_refused("Guarantee.antt", (MAIN, "fn main", "#[partial]\nfn main"))
        self.assert_refused("no `mod` line names this file", (LIB, "pub mod Guarantee\n", ""))

    def test_an_unfinished_or_assumed_proof_is_refused(self) -> None:
        measure = "loop-index-smaller = λ known. omega;"
        self.assert_refused("this hole needs", (ARGUMENTS, measure, measure.replace("omega", "?")))
        self.assert_refused("rests on the axiom", (GUARANTEE, "-- It always ends", "axiom wrong : ⊥\n\n-- It always ends"))
        self.assert_refused("no `mod` line names this file", ("proofs/Extra.antt", "", "from std.Path use ◌≡◌\n"))

    def test_code_that_nothing_checks_is_refused(self) -> None:
        self.assert_refused("nothing checks that file", ("src/extra.rt", "", "this is no Rattle"))
        start = "    let _path = arguments.next_bytes();\n"
        foreign = 'unsafe extern "C" {\n    #[total]\n    safe fn getppid() -> i32\n        ensures { ⊤ };\n}\n\nfn main'
        reason = "the `verdict` step(.|\n)*which is foreign or which its crate's theorem leaves out"
        self.assert_refused(reason, (MAIN, "fn main", foreign), (MAIN, start, start + "    let _parent = getppid();\n"))
        unproved = "    std::mem::forget(Box::<u8>::new_uninit());\n"
        self.assert_refused(reason, (MAIN, start, start + unproved))

    def test_only_the_bootstrapped_compiler_is_taken(self) -> None:
        with self.assertRaisesRegex(Refused, "isn't the bootstrapped compiler"):
            check_compiler(Path(__file__).resolve())


if __name__ == "__main__":
    unittest.main()
