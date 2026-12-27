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
import difflib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_verdicts import (
    LIBRARY_BELOW_PROGRAMS,
    MALLOC_TUNING,
    PROGRAMS,
    ROOT,
    Refused,
    antt_files,
    check_compiler,
    make_prover,
)

PROGRAM = ROOT / PROGRAMS / "slice_guard"
EVIDENCE = ROOT / "docs" / "audit_logs" / "evidence" / "2026-12-25-compiler-readings"
ERROR_TESTS = ROOT / "rattle" / "tests" / "errors"
LOW_CRATE = ROOT / "rattle" / "tests" / "language" / "linked" / "low" / "src" / "lib.rt"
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

    def test_only_the_bootstrapped_compiler_is_taken(self) -> None:
        with self.assertRaisesRegex(Refused, "isn't the bootstrapped compiler"):
            check_compiler(Path(__file__).resolve())

    def test_compiler_readings_reproducers(self) -> None:
        """All five KD-007 reproducers from the 2026-12-25 audit log pass with the RFC-0006 compiler."""
        below = [*self.prover.interfaces(["core", LIBRARY_BELOW_PROGRAMS]), *self.prover.contracts()]
        env = {"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": MALLOC_TUNING}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            for name, pattern in (
                ("limit", r"`LIMIT` would match anything in a pattern"),
                ("limit_imported", r"`LIMIT` would match anything in a pattern"),
                ("dollar", r"a `\$name` would match anything in a pattern"),
            ):
                case = EVIDENCE / name
                clauses = (
                    [w for rel, path in antt_files(case / "specs") for w in ("--spec", f"{rel}={path}")]
                    if (case / "specs").is_dir()
                    else []
                )
                proofs = [w for rel, path in antt_files(case / "proofs") for w in ("--antt", f"{rel}={path}")]
                with self.subTest(reproducer=name):
                    with self.assertRaisesRegex(Refused, pattern) as caught:
                        self.prover.step(
                            "theorem",
                            name,
                            out / f"{name}.theorem",
                            *self.prover.logic,
                            "--threads",
                            self.prover.threads,
                            *below,
                            *clauses,
                            *proofs,
                            "--untracked",
                            case / "src" / "main.rt",
                        )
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
