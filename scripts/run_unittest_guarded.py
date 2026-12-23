#!/usr/bin/env python3
"""
RattleX Guarded Unittest Runner (blocks module shadowing, early exits, and zero-test passes).

Invoke under isolated Python (`python3 -I`):
  python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 26 \
      test_check_assumptions.py test_check_theorem_signatures.py

The tests run in a child process, which reports that it got to the end. So a module that ends the
process can't pass for a success, whatever its exit code. This guards against shortcuts, and isn't a
sandbox: the tests and the code that they test share that process, so code written to forge the
report could do so. Review of such code is what stops it.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.machinery
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List

REPORT = b"all tests passed"


def find_shadowing(root_dir: Path) -> List[str]:
    """What Python could import from `root_dir` instead of a standard module or of a `.py` file there."""
    suffixes = importlib.machinery.all_suffixes()
    sources = {path.stem for path in root_dir.glob("*.py")}
    found: List[str] = []
    for entry in sorted(root_dir.iterdir()):
        name = entry.name.split(".")[0]
        if not entry.is_dir() and entry.name not in {name + suffix for suffix in suffixes}:
            continue
        if name in sys.stdlib_module_names or (name in sources and entry.name != f"{name}.py"):
            found.append(entry.name)
    return found


def run_guarded(root_dir: Path, test_files: List[str], min_tests: int) -> int:
    resolved_root = root_dir.resolve()
    if not resolved_root.is_dir():
        print(f"[FAIL] test root directory not found: {resolved_root}", file=sys.stderr)
        return 2

    shadowing = find_shadowing(resolved_root)
    if shadowing:
        print(
            f"[FAIL] {', '.join(shadowing)} in {resolved_root} would be imported in place of another module",
            file=sys.stderr,
        )
        return 1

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


def run_in_child(argv: List[str]) -> int:
    """Run the tests in a child process. It passes only if it exits with 0 and sends its report."""
    receiver, sender = os.pipe()
    with tempfile.TemporaryDirectory() as empty_dir:
        child = subprocess.Popen(
            [sys.executable, "-I", __file__, f"--report-to={sender}", f"--bytecode-dir={empty_dir}/bytecode", *argv],
            pass_fds=[sender],
            # So that no test uses what an earlier run built, as `rattlex_bridge.py` would
            env=os.environ | {"TMPDIR": empty_dir},
        )
        os.close(sender)
        with open(receiver, "rb") as pipe:
            report = pipe.read()
        code = child.wait()
    if code == 0 and report != REPORT:
        print("[FAIL] the test process ended before its tests did, with exit code 0", file=sys.stderr)
        return 1
    return code if code >= 0 else 1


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
    parser.add_argument("--report-to", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--bytecode-dir", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.report_to is None:
        return run_in_child(sys.argv[1:] if argv is None else argv)

    # Python prefers the bytecode in `__pycache__` to the source, and may not compare the two
    sys.pycache_prefix = args.bytecode_dir
    code = run_guarded(args.root_dir, args.test_files, args.min_tests)
    if code == 0:
        os.write(args.report_to, REPORT)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
