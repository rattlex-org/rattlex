#!/usr/bin/env python3
"""
End-to-end tests of scripts/check_verdicts.py with the real compiler.

Each attack is a change to `verified_libs/slice_guard` that has to cost the program its verdict. The
name doesn't start with `test_`, so that `unittest discover` in Gate 1, which has no compiler, leaves
it out. RATTLEX_VERDICTS names the folder that check_verdicts.py was given as `--work`, and
RATTLEX_COMPILER the compiler, if it was given one.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import copy
import difflib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_verdicts import (
    LIBRARY_BELOW_PROGRAMS,
    MALLOC_TUNING,
    PROGRAMS,
    ROOT,
    UNPROVED_MODULES,
    Refused,
    antt_files,
    check_compiler,
    make_prover,
)

PROGRAM = ROOT / PROGRAMS / "slice_guard"
EVIDENCE = ROOT / "docs" / "audit_logs" / "evidence" / "2026-12-25-compiler-readings"
OPEN_DEFECT = ROOT / "docs" / "audit_logs" / "evidence" / "2026-12-26-kd008-contract-patterns"
PUB_CONST_DEFECT = ROOT / "docs" / "audit_logs" / "evidence" / "2026-12-30-kd008-pub-const"
KD008_COMPILER_REFUSED = (
    ("let_enum_path", r"`Color::Red` would match anything in a pattern"),
    ("let_limit", r"`LIMIT` would match anything in a pattern"),
    ("let_literal_u8", r"`1u8` would match anything in a pattern"),
    ("let_rust_path", r"`u8::MAX` would match anything in a pattern"),
    ("result_typo_eror", r"this pattern binds a variable spelled like a constructor: `Eror`"),
    ("spec_literal_u8", r"`5u8` would match anything in a pattern"),
    ("spec_rust_const", r"`LIMIT` would match anything in a pattern"),
    ("typo_second_arm", r"this pattern binds a variable spelled like a constructor: `Non`"),
)
PUB_CONST_COMPILER_REFUSED = (
    ("pub_lower_const", r"`limit` would match anything in a pattern"),
    ("pub_single_cap", r"`N` would match anything in a pattern"),
)
KD008_COMPILER_STILL_OPEN = ("lower_const", "single_cap")
ERROR_TESTS = ROOT / "rattle" / "tests" / "errors"
LOW_CRATE = ROOT / "rattle" / "tests" / "language" / "linked" / "low" / "src" / "lib.rt"
MAIN, GUARD, SPEC = "src/main.rt", "src/guard.rt", "specs/Lib.antt"
LIB, ARGUMENTS, GUARANTEE = "proofs/Lib.antt", "proofs/Arguments.antt", "proofs/Guarantee.antt"
CLAIM = "\n    ensures { result ≡ specs.status this-call.inputs.arguments }"

# A crate of the library whose module `hidden::unproved` is in a file of its own, and a false claim to put in its place
DESCRIBED = ROOT / "rattle/compiler/proving/proof-terms/tests/examples/constants/described"  # It has a static
WITH_UNPROVED = {
    "src/lib.rt": "pub mod hidden;\n",
    "src/hidden.rt": "pub mod unproved;\n",
    "src/hidden/unproved.rt": "#[total]\npub fn truth() -> u8 { 2 }\n",
}
FALSE = "pub mod unproved {\n    #[total]\n    pub fn truth() -> u8\n        ensures { result ≡ 1 }\n    { 2 }\n}\n"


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

    def prove_evidence(self, case: Path) -> None:
        """Check the theorem of a small program that an audit record holds."""
        below = [*self.prover.interfaces(["core", LIBRARY_BELOW_PROGRAMS]), *self.prover.contracts()]
        clauses = [word for name, path in antt_files(case / "specs") for word in ("--spec", f"{name}={path}")]
        proofs = [word for name, path in antt_files(case / "proofs") for word in ("--antt", f"{name}={path}")]
        options = [*self.prover.logic, "--threads", self.prover.threads, *below, *clauses, *proofs, "--untracked"]
        with tempfile.TemporaryDirectory() as directory:
            self.prover.step("theorem", case.name, Path(directory) / "theorem", *options, case / "src" / "main.rt")

    def prove_crate(self, files: dict[str, str], unproved: dict[str, str]) -> None:
        """Prove a crate `toy` as one of the library's, right above `core`."""
        with tempfile.TemporaryDirectory() as directory:
            prover = copy.copy(self.prover)
            prover.rattle, prover.out, prover.crates = Path(directory) / "rattle", Path(directory) / "out", ["core"]
            (prover.rattle / "library").mkdir(parents=True)
            prover.out.mkdir()
            real = self.prover.rattle
            for path in (*real.iterdir(), *(real / "library").iterdir()):
                if path != real / "library":
                    (prover.rattle / path.relative_to(real)).symlink_to(path)
            for path in self.prover.out.glob("core.*"):
                (prover.out / path.name).symlink_to(path)
            listed = ", ".join(f'"{module}"' for module in unproved)
            rule = f'rattle_library(\n    name = "toy",\n    unproved = [{listed}],\n    sliced = True,\n)\n'
            for name, text in {"BUILD.bazel": rule, **files}.items():
                path = prover.rattle / "library" / "toy" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            with mock.patch.dict(UNPROVED_MODULES, toy=unproved), contextlib.redirect_stdout(io.StringIO()):
                prover.prove_library("toy")

    def assert_refused(self, reason: str, *changes) -> None:
        with self.subTest(changes[0][2]):
            with self.assertRaisesRegex(Refused, reason) as caught:
                self.prove_with(*changes)
            self.assertNotRegex(str(caught.exception), "failed with status")  # A crash is no refusal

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

    def test_a_false_description_of_a_static_is_refused(self) -> None:
        paths = (path for path in DESCRIBED.rglob("*") if path.suffix in (".antt", ".rt"))
        files = {path.relative_to(DESCRIBED).as_posix(): path.read_text(encoding="utf-8") for path in paths}
        files = {name: text.replace("Rattle.described", "Rattle.toy") for name, text in files.items()}
        self.prove_crate(files, {})
        invariants = files["proofs/Invariants.antt"]
        self.assertEqual(invariants.count("pos 0"), 1)
        files["proofs/Invariants.antt"] = invariants.replace("pos 0", "pos 99")  # Its theorem alone still passes
        with self.assertRaisesRegex(Refused, "the `typing` step(.|\n)*doesn't compute to its type and first value"):
            self.prove_crate(files, {})

    def test_unproved_code_is_only_in_the_locked_files(self) -> None:
        unproved = {"hidden-unproved": "hidden/unproved.rt"}
        self.prove_crate(WITH_UNPROVED, unproved)
        text = 'pub const TEXT: &str = include_str!("hidden/unproved.rt");\n'
        for changes in (  # The locked file is still there in each, but the module isn't in it
            {"src/hidden.rt": FALSE},
            {"src/lib.rt": f"pub mod hidden {{\n{FALSE}}}\n"},
            {"src/hidden.rt": text + FALSE},
            {"src/hidden.rt": "#[cfg(test)]\nmod unproved;\n" + FALSE},
        ):
            with self.subTest(changes):
                with self.assertRaisesRegex(Refused, "doesn't take `hidden-unproved` of `toy` from src/hidden/unproved.rt"):
                    self.prove_crate({**WITH_UNPROVED, **changes}, unproved)

    def test_only_the_bootstrapped_compiler_is_taken(self) -> None:
        with self.assertRaisesRegex(Refused, "isn't the bootstrapped compiler"):
            check_compiler(Path(__file__).resolve())

    def test_compiler_readings_reproducers(self) -> None:
        """All five KD-007 reproducers from the 2026-12-25 audit log pass with the bootstrapped compiler (RFC-0006/0008)."""
        env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": MALLOC_TUNING}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for name, pattern in (
                ("limit", r"`LIMIT` would match anything in a pattern"),
                ("limit_imported", r"`LIMIT` would match anything in a pattern"),
                ("dollar", r"a `\$name` would match anything in a pattern"),
            ):
                with self.subTest(reproducer=name):
                    with self.assertRaisesRegex(Refused, pattern) as caught:
                        self.prove_evidence(EVIDENCE / name)
                    self.assertNotRegex(str(caught.exception), "failed with status")  # A crash is no refusal

            iface_below = self.prover.interfaces(["core", LIBRARY_BELOW_PROGRAMS])
            for filename, pattern in (
                ("macro_tail.rt", r"these rules are malformed, or have an unsupported fragment"),
                ("deref_dyn.rt", r"only `core`, `alloc`, `os` and `std` can declare this"),
            ):
                case = EVIDENCE / filename
                with self.subTest(reproducer=filename):
                    with self.assertRaisesRegex(Refused, pattern) as caught:
                        self.prover.step("object", case.stem, out / f"{case.stem}.object", "--baseline", *iface_below, case)
                    self.assertNotRegex(str(caught.exception), "failed with status")  # A crash is no refusal

            exe = out / "tuple_default"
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
                    str(self.prover.compiler),
                    "build",
                    "--unproved",
                    "--library-crates",
                    "core,os,access,heap,global,alloc,std",
                    "--crate-name",
                    "program",
                    "--output",
                    str(exe),
                    *libs,
                    f"program={EVIDENCE / 'tuple_default.rt'},core,std",
                ],
                cwd=self.prover.rattle,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(built.returncode, 0, f"tuple_default.rt failed to build:\n{built.stdout}")
            ran = subprocess.run([str(exe)], env={"LC_ALL": "C"}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(ran.returncode, 2, f"tuple_default.rt exited {ran.returncode}, expected 2 (matching Rust)")

    def test_kd_008_compiler_refuses_eight_and_pub_const(self) -> None:
        """The RFC-0008 compiler directly refuses 8 of 10 KD-008 cases and both crate-root pub const cases."""
        cases = sorted(main.parents[1] for main in OPEN_DEFECT.glob("*/src/main.rt"))
        self.assertEqual(len(cases), 10)
        self.assertEqual(
            {case.name for case in cases},
            {name for name, _ in KD008_COMPILER_REFUSED} | set(KD008_COMPILER_STILL_OPEN),
        )
        for name, pattern in KD008_COMPILER_REFUSED:
            with self.subTest(reproducer=name):
                with self.assertRaisesRegex(Refused, pattern) as caught:
                    self.prove_evidence(OPEN_DEFECT / name)
                self.assertNotRegex(str(caught.exception), "failed with status")  # A crash is no refusal

        pub_cases = sorted(main.parents[1] for main in PUB_CONST_DEFECT.glob("*/src/main.rt"))
        self.assertEqual([case.name for case in pub_cases], [name for name, _ in PUB_CONST_COMPILER_REFUSED])
        for name, pattern in PUB_CONST_COMPILER_REFUSED:
            with self.subTest(reproducer=name):
                with self.assertRaisesRegex(Refused, pattern) as caught:
                    self.prove_evidence(PUB_CONST_DEFECT / name)
                self.assertNotRegex(str(caught.exception), "failed with status")  # A crash is no refusal
                self.assertNotRegex(str(caught.exception), "goals that proofs/ doesn't answer")

    def test_kd_008_remaining_two_are_still_open(self) -> None:
        """The two unreferenced private-constant KD-008 cases remain open in the compiler (guarded by Gate 1/4)."""
        for name in KD008_COMPILER_STILL_OPEN:
            case = OPEN_DEFECT / name
            with self.subTest(case.name):
                try:
                    self.prove_evidence(case)
                except Refused as refusal:
                    self.fail(f"the compiler refuses this now, so KD-008 in TRUST_LEDGER.md is out of date: {refusal}")

    def test_kd_008_gate_refuses_all_ten_reproducers(self) -> None:
        """Gate 4's contract-pattern check refuses all 10 KD-008 reproducers, both pub const cases, and injected patterns."""
        from check_contract_patterns import check_program as check_program_patterns

        cases = sorted(main.parents[1] for main in OPEN_DEFECT.glob("*/src/main.rt"))
        self.assertEqual(len(cases), 10)
        pub_cases = sorted(main.parents[1] for main in PUB_CONST_DEFECT.glob("*/src/main.rt"))
        self.assertEqual(len(pub_cases), 2)
        for case in (*cases, *pub_cases):
            with self.subTest(reproducer=case.name):
                self.assertTrue(
                    check_program_patterns(case, ROOT),
                    f"Gate 4 pattern check missed KD-008 case {case.name}",
                )
        for name, old, new in (
            (
                MAIN,
                CLAIM,
                "\n    ensures { let (LIMIT, _) = (result, 0) in LIMIT ≡ specs.status this-call.inputs.arguments }",
            ),
            (
                SPEC,
                "status arguments = elim (take_both (drop 1 arguments)) [ Some it ↦ decide it.0 it.1 | None ↦ 7 ]",
                "status arguments = elim (take_both (drop 1 arguments)) [ Some LIMIT ↦ decide LIMIT.0 LIMIT.1 | Non ↦ 7 ]",
            ),
            (
                GUARANTEE,
                "  ensures = λ status _. status ≡ specs.status arguments;",
                "  ensures = λ LIMIT _. LIMIT ≡ specs.status arguments;",
            ),
        ):
            self.assert_refused("misleading KD-008 pattern binder", (name, old, new))

    def test_rattle_error_suite(self) -> None:
        """All 289 negative compiler tests in rattle/tests/errors/ fail with their exact expected stderr."""
        cases = sorted(p for p in ERROR_TESTS.rglob("*") if p.suffix in (".rs", ".rt"))
        self.assertGreaterEqual(len(cases), 289, f"expected at least 289 error tests, found {len(cases)}")
        env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": MALLOC_TUNING}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            core_below = self.prover.interfaces(["core"])
            low_iface = out / "low.interface"
            low_codegen = out / "low.codegen-interface"
            self.prover.step("interface", "low", low_iface, *core_below, LOW_CRATE)
            self.prover.step("codegen-interface", "low", low_codegen, *core_below, LOW_CRATE)

            cmd_prefix = [
                str(self.prover.compiler),
                "object",
                "--baseline",
                "--crate-name",
                "app",
                "--output",
                "/dev/null",
                "--interface",
                str(self.prover.out / "core.interface"),
                "--interface",
                str(self.prover.out / "std.interface"),
                "--interface",
                str(low_iface),
                "--codegen-interface",
                str(self.prover.out / "core.codegen-interface"),
                "--codegen-interface",
                str(self.prover.out / "std.codegen-interface"),
                "--codegen-interface",
                str(low_codegen),
            ]

            def run_case(src: Path) -> str | None:
                expected_path = src.with_suffix(".stderr")
                if not expected_path.is_file():
                    return f"{src.relative_to(ERROR_TESTS)}: missing {expected_path.name}"
                expected = expected_path.read_text(encoding="utf-8")
                done = subprocess.run(
                    [*cmd_prefix, src.name],
                    cwd=src.parent,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    encoding="utf-8",
                    errors="replace",
                )
                rel = src.relative_to(ERROR_TESTS).as_posix()
                if done.returncode != 1:
                    return f"{rel}: exited with {done.returncode} (expected 1)\n{done.stderr}"
                if done.stderr != expected:
                    diff = "".join(
                        difflib.unified_diff(
                            expected.splitlines(keepends=True),
                            done.stderr.splitlines(keepends=True),
                            fromfile=f"{rel}.stderr (expected)",
                            tofile=f"{rel}.stderr (actual)",
                        )
                    )
                    return f"{rel}: stderr mismatch:\n{diff}"
                return None

            workers = min(8, os.cpu_count() or 2)
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                failures = [err for err in pool.map(run_case, cases) if err is not None]
            self.assertEqual(failures, [], f"{len(failures)}/{len(cases)} error test(s) failed:\n" + "\n".join(failures[:5]))


if __name__ == "__main__":
    unittest.main()
