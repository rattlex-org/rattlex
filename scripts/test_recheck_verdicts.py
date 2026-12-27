#!/usr/bin/env python3
"""Unit tests for scripts/recheck_verdicts.py, with a recheck.sh that only notes how it was called."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from check_verdicts import ROOT, Prover, Refused, find_programs
from recheck_verdicts import BINARIES, RECHECK, caches_of, main

MAKES_IT = """env > "$(dirname "$0")/env"; echo "$@" > "$(dirname "$0")/words"; echo made > "$2"
"""


class TestRecheckVerdicts(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.caches = self.root / "caches"
        self.write("verified_libs/toy/src/main.rt", "fn main() {}\n")
        self.write("verified_libs/toy/test_program.py", "")
        self.write(f"{RECHECK}/claims/toy.antt", "")
        self.write(f"{RECHECK}/recheck.sh", MAKES_IT)
        for binary in ("antt", "antt-core"):
            self.write(f"{BINARIES}/{binary}", "").chmod(0o755)
        for name in ("with_core", "core.theorem.cache", "toy.verdict.cache"):
            (self.caches / name).mkdir(parents=True)
        self.write("caches/toy.order", "with_core\ncore.theorem.cache\ntoy.verdict.cache\n")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def recheck(self) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return main(["--caches", str(self.caches)], self.root), out.getvalue()

    def refuses(self, reason: str) -> None:
        status, out = self.recheck()
        self.assertEqual(status, 1, out)
        self.assertIn(reason, out)
        self.assertNotIn("without the compiler", out)

    def test_every_program_has_a_claim(self) -> None:
        programs = find_programs(ROOT)
        self.assertTrue(programs)
        for program in programs:
            for ending in ("antt", "crates", "same"):
                self.assertTrue((ROOT / RECHECK / "claims" / f"{program.name}.{ending}").is_file(), f"{program.name}.{ending}")

    def test_both_kernels_are_asked(self) -> None:
        # Each of these would change what recheck.sh checks
        with mock.patch.dict(os.environ, KERNEL="new", MAX_TYPE_DEPTH="9", MIR="/x", LISTING="/y", BASH_ENV="/z"):
            status, out = self.recheck()
        self.assertEqual(status, 0, out)
        self.assertIn("[PASS] Both kernels accept toy", out)
        given = (self.root / RECHECK / "env").read_text(encoding="utf-8").splitlines()
        self.assertIn("KERNEL=both", given)
        self.assertIn(f"ANTT_CORE={self.root}/{BINARIES}/antt-core", given)
        names = {line.partition("=")[0] for line in given}
        self.assertLessEqual(names, {"PATH", "ANTT", "ANTT_CORE", "KERNEL", "JOBS", "WORK", "PWD", "OLDPWD", "SHLVL", "_"})
        words = (self.root / RECHECK / "words").read_text(encoding="utf-8").split()
        self.assertEqual(words[0], "toy")
        self.assertEqual([Path(word).name for word in words[2:]], ["with_core", "core.theorem.cache", "toy.verdict.cache"])

    def test_a_refusal_is_no_pass(self) -> None:
        for script in ("exit 1\n", MAKES_IT + "exit 1\n", "exit 0\n"):
            with self.subTest(script):
                self.write(f"{RECHECK}/recheck.sh", script)
                self.refuses("the recheck of toy failed")
        self.write(f"{RECHECK}/recheck.sh", MAKES_IT)
        self.write("verified_libs/toy/test_program.py", "raise SystemExit(1)\n")
        self.refuses("test_program.py")

    def test_no_test_runs_before_the_last_recheck(self) -> None:
        self.write("verified_libs/zoo/src/main.rt", "fn main() {}\n")
        self.write("caches/zoo.order", "with_core\n")
        for name in ("toy", "zoo"):
            self.write(f"verified_libs/{name}/test_program.py", f"open({str(self.root / 'done')!r}, 'a').write('{name} ')\n")
        self.refuses("zoo has no claim")
        self.assertFalse((self.root / "done").exists())
        self.write(f"{RECHECK}/claims/zoo.antt", "")
        status, out = self.recheck()
        self.assertEqual((status, (self.root / "done").read_text(encoding="utf-8")), (0, "toy zoo "), out)

    def test_nothing_is_passed_over(self) -> None:
        (self.root / BINARIES / "antt-core").unlink()
        self.refuses("antt-core is missing")
        (self.root / RECHECK / "claims" / "toy.antt").unlink()
        self.refuses("toy has no claim")
        (self.caches / "toy.order").unlink()
        self.refuses("there are no proofs of toy")
        (self.root / "verified_libs/toy/src/main.rt").unlink()
        self.refuses("there is no program")

    def test_proofs_come_only_from_their_folder(self) -> None:
        (self.root / "elsewhere").mkdir()
        (self.caches / "link").symlink_to(self.root / "elsewhere")
        with self.assertRaisesRegex(Refused, "lists no proof folders"):
            self.write("caches/toy.order", "")
            caches_of("toy", self.caches)
        for name in ("../elsewhere", str(self.root / "elsewhere"), "link", "missing", "", ".", "-x"):
            with self.subTest(name), self.assertRaisesRegex(Refused, "isn't a folder beside it"):
                self.write("caches/toy.order", f"with_core\n{name}\n")
                caches_of("toy", self.caches)

    def test_the_proofs_are_listed_in_their_order(self) -> None:
        made = self.root / "made"
        prover = Prover(self.root, Path("rattle"), made, keep_caches=True)
        prover.crates = ["core", "std"]
        expected = ["with_core", "core.contracts.cache", "core.theorem.cache", "std.contracts.cache", "std.theorem.cache"]
        expected += ["toy.theorem.cache", "toy.verdict.cache"]
        for name in (*expected, "attacked.theorem.cache", "core.theorem"):
            self.write(f"made/{name}/file", name)
        new = self.root / "new"
        new.mkdir()
        prover.save_caches("toy", new)
        self.assertEqual([path.name for path in caches_of("toy", new)], expected)
        self.assertEqual(sorted(path.name for path in new.iterdir()), sorted([*expected, "toy.order"]))
        self.assertEqual((new / "std.theorem.cache" / "file").read_text(encoding="utf-8"), "std.theorem.cache")
        prover.crates.append("alloc")  # Without a part of the proofs there is nothing to hand on
        with self.assertRaises(FileNotFoundError):
            prover.save_caches("toy", self.root / "other")

    def test_kept_work_is_proved_again_if_its_proofs_are_missing(self) -> None:
        for keep_caches in (False, True):
            prover = Prover(self.root, Path("rattle"), self.root / "made", keep_caches)
            prover.step = mock.Mock()
            for name in ("core.interface", "core.theorem", "std.theorem"):
                self.write(f"made/{name}.finished", "")
            self.write("made/std.theorem.cache/file", "")
            for crate, step in (("core", "interface"), ("core", "theorem"), ("std", "theorem"), ("os", "theorem")):
                prover.step_once(step, crate, prover.out / f"{crate}.{step}")
            proved = [call.args[:2] for call in prover.step.call_args_list]
            again = [("theorem", "core")] if keep_caches else []
            self.assertEqual(proved, [*again, ("theorem", "os")])
            (self.root / "made" / "os.theorem.finished").unlink()
        # An interrupted re-run under --caches must not leave a stale `.finished` marker behind
        prover = Prover(self.root, Path("rattle"), self.root / "made", keep_caches=True)
        (self.root / "made" / "core.theorem.finished").write_text("", encoding="utf-8")
        def fail_with_partial_cache(step: str, crate: str, output: Path, *options: object) -> None:
            output.with_name(output.name + ".cache").mkdir(parents=True, exist_ok=True)
            raise Refused("interrupted")
        prover.step = fail_with_partial_cache  # type: ignore[method-assign]
        with self.assertRaisesRegex(Refused, "interrupted"):
            prover.step_once("theorem", "core", prover.out / "core.theorem")
        self.assertFalse((self.root / "made" / "core.theorem.finished").exists())
        # And `step()` itself removes any partial `.cache` if the compiler fails under keep_caches=True
        fake = self.write("fake_compiler.sh", '#!/bin/sh\nmkdir -p "$5.cache"\nexit 1\n')
        fake.chmod(0o755)
        (self.root / "rattle").mkdir(exist_ok=True)
        failing = Prover(self.root, fake, self.root / "fail_out", keep_caches=True)
        with self.assertRaisesRegex(Refused, "failed"):
            failing.step("theorem", "core", failing.out / "core.theorem")
        self.assertFalse((failing.out / "core.theorem.cache").exists())


if __name__ == "__main__":
    unittest.main()
