#!/usr/bin/env python3
"""
RattleX Guarded Unittest Runner (blocks CWD shadowing, early-exit test_aaa.py, and zero-test passes).

Invoke under isolated Python (`python3 -I`):
  python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 26 \
      test_check_assumptions.py test_check_theorem_signatures.py
"""

from __future__ import annotations

import argparse
import importlib
import sys
import unittest
from pathlib import Path
from typing import List


def run_guarded(root_dir: Path, test_files: List[str], min_tests: int) -> int:
    resolved_root = root_dir.resolve()
    if not resolved_root.is_dir():
        print(f"[FAIL] test root directory not found: {resolved_root}", file=sys.stderr)
        return 2

    if str(resolved_root) not in sys.path:
        sys.path.insert(0, str(resolved_root))

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    for rel_name in test_files:
        path = resolved_root / rel_name
        if not path.is_file():
            print(f"[FAIL] required test file missing: {path}", file=sys.stderr)
            return 1
        mod_name = path.stem
        try:
            mod = importlib.import_module(mod_name)
        except BaseException as exc:  # catches SystemExit(0) during import
            print(
                f"[FAIL] test module {mod_name!r} aborted during import ({type(exc).__name__}: {exc})",
                file=sys.stderr,
            )
            return 1
        suite.addTests(loader.loadTestsFromModule(mod))

    runner = unittest.TextTestRunner(verbosity=2)
    try:
        result = runner.run(suite)
    except BaseException as exc:  # catches SystemExit(0) raised inside a test
        print(
            f"[FAIL] test runner aborted prematurely ({type(exc).__name__}: {exc})",
            file=sys.stderr,
        )
        return 1

    if not result.wasSuccessful():
        return 1
    if result.skipped:
        print(
            f"[FAIL] skipped tests are forbidden in proof-gate suites ({len(result.skipped)} skipped)",
            file=sys.stderr,
        )
        return 1
    if result.expectedFailures:
        print(
            f"[FAIL] expectedFailures are forbidden in proof-gate suites ({len(result.expectedFailures)})",
            file=sys.stderr,
        )
        return 1
    if result.testsRun < min_tests:
        print(
            f"[FAIL] executed only {result.testsRun} test(s), below required minimum {min_tests}",
            file=sys.stderr,
        )
        return 1

    print(
        f"[PASS] Guarded unittest runner completed {result.testsRun} test(s) "
        f"(minimum required: {min_tests}, 0 skipped, 0 failures)."
    )
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run explicit unittest modules under python3 -I with minimum test-count enforcement."
    )
    parser.add_argument(
        "--root-dir",
        type=Path,
        required=True,
        help="Directory added to sys.path containing the explicit test files",
    )
    parser.add_argument(
        "--min-tests",
        type=int,
        required=True,
        help="Minimum number of tests that must actually execute and pass",
    )
    parser.add_argument(
        "test_files",
        nargs="+",
        help="Explicit list of test filenames inside --root-dir (no blind discovery)",
    )
    args = parser.parse_args(argv)
    return run_guarded(args.root_dir, args.test_files, args.min_tests)


if __name__ == "__main__":
    raise SystemExit(main())
