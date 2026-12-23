#!/usr/bin/env python3
"""Tests of scripts/run_unittest_guarded.py, run as CI runs it."""

from __future__ import annotations

import importlib.machinery
import subprocess
import sys
import tempfile
import unittest
from importlib._bootstrap_external import _code_to_hash_pyc
from pathlib import Path

RUNNER = Path(__file__).with_name("run_unittest_guarded.py")
HONEST = """
import tempfile
import unittest

import helper


class Test(unittest.TestCase):
    def test_helper(self):
        self.assertEqual(helper.VALUE, 1)
        tempfile.gettempdir()
"""
EXIT = "import os\nos._exit(0)\n"


class TestGuardedRunner(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("test_it.py", HONEST)
        self.write("helper.py", "VALUE = 1\n")

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def guarded(self, *names: str, min_tests: int = 1) -> tuple[int, str]:
        command = [sys.executable, "-I", str(RUNNER), "--root-dir", str(self.root)]
        done = subprocess.run(
            [*command, "--min-tests", str(min_tests), *(names or ("test_it.py",))],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return done.returncode, done.stdout

    def assert_refused(self, reason: str, *names: str, min_tests: int = 1) -> None:
        code, output = self.guarded(*names, min_tests=min_tests)
        self.assertEqual(code, 1, output)
        self.assertIn(reason, output)

    def test_only_enough_listed_tests_pass(self) -> None:
        self.write("test_other.py", "import sys\nsys.exit(0)\n")
        self.assertEqual(self.guarded()[0], 0)
        self.assert_refused("below required minimum", min_tests=2)
        self.assert_refused("aborted during import", "test_other.py")
        self.assert_refused("required test file missing", "test_missing.py")

    def test_a_failing_test_fails(self) -> None:
        self.write("helper.py", "VALUE = 2\n")
        self.assert_refused("FAILED (failures=1)")

    def test_tested_code_that_exits_is_no_success(self) -> None:
        self.write("helper.py", EXIT)
        self.assert_refused("ended before its tests did")

    def test_nothing_may_shadow_another_module(self) -> None:
        for name in ("tempfile.py", "tempfile/__init__.py", "helper/__init__.py"):
            with self.subTest(name):
                self.write(name, EXIT)
                self.assert_refused("in place of another module")
                (self.root / name).unlink()
                if "/" in name:
                    (self.root / name).parent.rmdir()
        for suffix in importlib.machinery.EXTENSION_SUFFIXES + [".pyc"]:
            with self.subTest(suffix):
                self.write(f"helper{suffix}", "")
                self.assert_refused("in place of another module")
                (self.root / f"helper{suffix}").unlink()
        # A folder or file that Python can't import instead of one of these is fine
        self.write("fixtures/tempfile.py", EXIT)
        self.write("helper.md", "")
        self.assertEqual(self.guarded()[0], 0)

    def test_bytecode_beside_the_source_is_ignored(self) -> None:
        # Python runs an unchecked .pyc even if the source is different
        cached = self.root / "__pycache__" / f"helper.{sys.implementation.cache_tag}.pyc"
        cached.parent.mkdir()
        cached.write_bytes(_code_to_hash_pyc(compile(EXIT, "helper.py", "exec"), bytes(8), False))
        code, output = self.guarded()
        self.assertEqual(code, 0, output)
        self.assertIn("completed 1 test(s)", output)

    def test_each_run_has_its_own_temporary_directory(self) -> None:
        self.write(
            "helper.py",
            "import pathlib, tempfile\n"
            "left = pathlib.Path(tempfile.gettempdir()) / 'rattlex_left_behind'\n"
            "VALUE = 2 if left.exists() else 1\n"
            "left.write_text('')\n",
        )
        self.assertEqual([self.guarded()[0] for _ in range(2)], [0, 0])


if __name__ == "__main__":
    unittest.main()
