#!/usr/bin/env python3
"""Unit tests for scripts/check_proofs.py. Those that need the real `antt` are in gate2_end_to_end.py."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from check_proofs import Refused, find_goals, main, read_goals_lock

DIGEST = "0" * 64


class TestCheckProofs(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_without_antt_it_fails(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = main([], self.root)
        self.assertEqual(status, 1)
        self.assertIn("antt/target/debug/antt isn't built, so nothing was checked", out.getvalue())
        self.assertNotIn("[PASS]", out.getvalue())

    def test_goals_lock_is_read_strictly(self) -> None:
        lock = self.root / "GOALS.lock"
        with self.assertRaises(Refused):
            read_goals_lock(lock)
        lock.write_text(f"# comment\n\n{DIGEST}  p1_01c\n", encoding="utf-8")
        self.assertEqual(read_goals_lock(lock), {"p1_01c": DIGEST})
        for text in (f"{DIGEST} p1_01c\n", f"{DIGEST[1:]}  p1_01c\n", f"{DIGEST}  a\n{DIGEST}  a\n", "p1_01c\n"):
            with self.subTest(text):
                lock.write_text(text, encoding="utf-8")
                with self.assertRaises(Refused):
                    read_goals_lock(lock)

    def test_two_goals_cannot_share_a_name(self) -> None:
        for number, task in enumerate(("P0-00a", "P0-00b")):
            goal = self.root / "tasks" / "P0-00" / task / "goal"
            goal.mkdir(parents=True)
            (goal / "antt-project.json").write_text(f'{{"name": "toy{number}"}}', encoding="utf-8")
        self.assertEqual(sorted(find_goals(self.root)), ["toy0", "toy1"])
        (goal / "antt-project.json").write_text('{"name": "toy0"}', encoding="utf-8")
        with self.assertRaises(Refused):
            find_goals(self.root)


if __name__ == "__main__":
    unittest.main()
