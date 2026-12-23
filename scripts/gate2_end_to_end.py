#!/usr/bin/env python3
"""
End-to-end tests of Gate 2 with the real `antt` and `antt-core`.

The unit tests feed `check_theorem_signatures.py` interfaces written by hand. These tests make sure
that it reads the interfaces that `antt check` really writes, and that each attack here compiles.
Build `antt` and `antt-core` first (docs/DEVELOPING.md). The name doesn't start with `test_`, so that
`unittest discover` in Gate 1, which has no `antt`, leaves it out.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_proofs
from check_theorem_signatures import main

ROOT = Path(__file__).resolve().parents[1]
BINARIES = ROOT / "antt" / "target" / "debug"
LIBRARY = Path("verified_libs") / "rattlex_core"
MODULE = "rattlex_core.QuantMath"

# Each public name here has a locked theorem about it, as Gate 2 requires
HONEST = """
abbrev pub helper : ℕ → ℕ
helper x = x

pub data Mode : Type 0 where
  Safe : Mode

mod _ where
  abbrev pub scaled : ℕ → ℕ
  scaled x = 2 * x

abbrev Arg : Type 0
Arg = ℕ
abbrev pub convert : Arg → ℕ
convert x = 0

abbrev pub MAX_LANES : ℕ
MAX_LANES = 64

pub about_helper : helper ≡ helper
about_helper = refl
pub about_mode : (m : Mode) → m ≡ m
about_mode m = refl
pub about_scaled : scaled ≡ scaled
about_scaled = refl
pub about_convert : convert ≡ convert
about_convert = refl
pub about_max_lanes : MAX_LANES ≡ MAX_LANES
about_max_lanes = refl
"""
THEOREMS = ("about_helper", "about_mode", "about_scaled", "about_convert", "about_max_lanes")

# A pending goal in small, laid out as RFC-0003 says
PROJECT = """{"name": "toy", "native-extensions": ["nat"],
  "mounts": {"std": "../../../../antt/lib", "native": "../../../../antt/lib/native"}}
"""
GOAL = """from Prim.Native.Nat use ℕ, ◌+◌
from std.Path use ◌≡◌

abbrev step : ℕ
step = 2

abbrev pub Goal : Type 0
Goal = (f : ℕ → ℕ) × ((x : ℕ) → f x ≡ x + step)

locked : Goal → Goal
locked goal = goal
"""
IMPORTS = """from Prim.Native.Nat use ℕ, ◌+◌, ◌≤◌
from std.Path use refl, ◌≡◌
from toy.Goal use Goal

"""
ANSWER = IMPORTS + "answer : Goal\nanswer = (λ x. x + 2, λ x. refl)\n"


class TestGate2EndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / LIBRARY, self.root / LIBRARY)
        (self.root / "antt").mkdir()
        (self.root / "antt" / "lib").symlink_to(ROOT / "antt" / "lib")
        self.lock = self.root / "THEOREM_SIGNATURES.lock"
        shutil.copy(ROOT / self.lock.name, self.lock)
        self.source = self.root / LIBRARY / "src" / "QuantMath.antt"
        self.original = self.source.read_text(encoding="utf-8")

    def gate(self, text: str, *flags: str, antt_status: int = 0) -> tuple[int, str]:
        """Run Gate 2 with `text` as QuantMath.antt. `antt` itself must accept it, unless told not to."""
        self.source.write_text(text, encoding="utf-8")
        cache = Path(tempfile.mkdtemp(dir=self.root))
        checked = subprocess.run(
            [str(BINARIES / "antt"), "check", "src"],
            cwd=self.root / LIBRARY,
            env=os.environ | {"ANTT_CACHE_DIR": str(cache)},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        self.assertEqual(checked.returncode, antt_status, checked.stdout)
        log = cache.with_suffix(".log")
        log.write_text(checked.stdout, encoding="utf-8")
        paths = {
            "--antt-core": BINARIES / "antt-core",
            "--cache-dir": cache,
            "--src-dir": self.source.parent,
            "--antt-check-log": log,
            "--lock": self.lock,
        }
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = main([str(word) for pair in paths.items() for word in pair] + list(flags))
        return status, out.getvalue()

    def accept(self, text: str, theorems: tuple[str, ...]) -> None:
        """Lock `text` with these theorems, as docs/DEVELOPING.md describes."""
        status, out = self.gate(text, "--update", *(f"--add={MODULE}.{name}" for name in theorems))
        self.assertEqual(status, 0, out)
        for name in theorems:
            self.assertIn(f'[REVIEW] NEW LOCKED THEOREM: "{MODULE}.{name}" : ', out)
        self.assertNotIn("CHANGED", out)
        status, out = self.gate(text)
        self.assertEqual(status, 0, out)

    def test_locked_names_cannot_change_their_meaning(self) -> None:
        honest = self.original + HONEST
        self.accept(honest, THEOREMS)
        changed = "REFERENCED DEFINITION CHANGED for rattlex_core.QuantMath.about_"
        cases = {
            "type goes on after a blank line": (
                "helper : ℕ → ℕ\nhelper x = x\n",
                "helper : ℕ → ℕ\n\n  → ℕ\nhelper x y = x\n",
                "THEOREM STATEMENT CHANGED / HOLLOWED: rattlex_core.QuantMath.about_helper",
            ),
            "constructor after a blank line": ("  Safe : Mode\n", "  Safe : Mode\n\n  Backdoor : Mode\n", changed + "mode"),
            "private helper": ("\nArg = ℕ\n", "\nArg = ℕ → ℕ\n", changed + "convert"),
            "value": ("MAX_LANES = 64\n", "MAX_LANES = 1\n", changed + "max_lanes"),
        }
        for label, (old, new, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(honest.count(old), 1)
                status, out = self.gate(honest.replace(old, new))
                self.assertEqual(status, 1, out)
                self.assertIn(expected, out)

    def test_a_hypothesis_on_the_enclosing_block_is_seen(self) -> None:
        self.accept(self.original + HONEST, THEOREMS)
        # Now `scaled` asks for a proof of 1 ≤ 0, so its theorem has to pass one on to compile
        text = (self.original + HONEST).replace("mod _ where", "mod _ (never : 1 ≤ 0) where")
        text = text.replace("scaled ≡ scaled", "(never : 1 ≤ 0) → scaled never ≡ scaled never")
        text = text.replace("about_scaled = refl", "about_scaled never = refl")
        status, out = self.gate(text)
        self.assertEqual(status, 1, out)
        self.assertIn("THEOREM STATEMENT CHANGED / HOLLOWED: rattlex_core.QuantMath.about_scaled", out)

    def test_every_re_exported_name_is_seen(self) -> None:
        line = "pub from native.Nat use add-zero\n\n  , mul-zero as mz\n"
        status, out = self.gate(self.original.replace("from Prim", line + "from Prim", 1))
        self.assertEqual(status, 1, out)
        for name in ("add-zero = native.Nat.add-zero", "mz = native.Nat.mul-zero"):
            self.assertIn(f"UNLISTED PUBLIC NAME in {MODULE}: `use {name}`", out)

    def test_public_names_without_a_locked_theorem_are_refused(self) -> None:
        text = self.original + HONEST.split("pub about_helper")[0]
        locked = self.lock.read_text(encoding="utf-8")
        # Listing an `abbrev` as if it were a theorem would lock its type alone
        for flags in ((), ("--update",), ("--update", f"--add={MODULE}.MAX_LANES")):
            with self.subTest(flags):
                status, out = self.gate(text, *flags)
                self.assertEqual(status, 1, out)
                for name in ("def helper", "data Mode", "def scaled", "def convert", "def MAX_LANES"):
                    self.assertIn(f"PUBLIC NAME WITH NO LOCKED MEANING: `{name}`", out)
                self.assertEqual(self.lock.read_text(encoding="utf-8"), locked)

    def test_a_new_module_is_seen(self) -> None:
        source = self.source.parent
        lib = source / "Lib.antt"
        lib.write_text(lib.read_text(encoding="utf-8") + "mod Hidden\n", encoding="utf-8")
        text = "from Prim.Native.Nat use ℕ, ◌≤◌\n{}safe : (x : ℕ) → x ≤ x\nsafe x = omega\n"
        (source / "Hidden.antt").write_text(text.format("pub "), encoding="utf-8")
        status, out = self.gate(self.original)
        self.assertEqual(status, 1, out)
        self.assertIn("UNLISTED PUBLIC NAME in rattlex_core.Hidden: `sealed safe`", out)
        (source / "Hidden.antt").write_text(text.format(""), encoding="utf-8")
        status, out = self.gate(self.original)
        self.assertEqual(status, 0, out)

    def test_private_work_passes_only_if_antt_accepts_it(self) -> None:
        old = "standard_ml_formats_exact = (refl, refl, refl, refl, refl, refl)\n"
        self.assertEqual(self.original.count(old), 1)
        text = self.original.replace(
            old,
            "-- keep pub signature unchanged\n" + old.replace("(refl", "(omega", 1)
            + "\nhelper_lemma : (x : ℕ) → x ≤ x\nhelper_lemma x = omega\n",
        )
        status, out = self.gate(text)
        self.assertEqual(status, 0, out)

        # Only the log shows these: no public name or locked theorem depends on them
        for broken in ("bad : 1 ≤ 0\nbad = omega\n", "bad : 1 ≤ 0\nbad = ?todo\n"):
            with self.subTest(broken):
                status, out = self.gate(f"{text}\n{broken}", antt_status=1)
                self.assertEqual(status, 1, out)
        source = self.source.parent
        lib = source / "Lib.antt"
        lib.write_text(lib.read_text(encoding="utf-8") + "mod Broken\n", encoding="utf-8")
        (source / "Broken.antt").write_text("from Prim.Native.Nat use ℕ\n)( oops\n", encoding="utf-8")
        status, out = self.gate(text, antt_status=1)
        self.assertEqual(status, 1, out)
        self.assertIn("antt check did not accept all of a file: src/Broken.antt", out)



class TestPendingGoals(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / LIBRARY, self.root / LIBRARY)
        shutil.copy(ROOT / "THEOREM_SIGNATURES.lock", self.root)
        (self.root / "antt" / "target").mkdir(parents=True)
        (self.root / "antt" / "lib").symlink_to(ROOT / "antt" / "lib")
        (self.root / "antt" / "target" / "debug").symlink_to(BINARIES)
        self.goal = self.root / "tasks" / "P0-00" / "P0-00a" / "goal"
        (self.goal / "src").mkdir(parents=True)
        (self.goal / "antt-project.json").write_text(PROJECT, encoding="utf-8")
        self.write("Lib", "pub mod Goal\nmod Proof\n")
        self.write("Goal", GOAL)
        self.write("Proof", "-- Nothing yet\n")
        self.refuses("GOALS.lock is missing")
        self.accepts("[UPDATED] GOALS.lock", "--update-goals")

    def write(self, module: str, text: str) -> None:
        (self.goal / "src" / f"{module}.antt").write_text(text, encoding="utf-8")

    def check(self, *flags: str, core: bool = False) -> tuple[int, str]:
        """Run the gate on the goal. It checks `rattlex_core` only if asked to, which takes seconds."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with contextlib.nullcontext() if core else mock.patch.object(check_proofs, "check_core"):
                status = check_proofs.main(list(flags), self.root)
        return status, out.getvalue()

    def accepts(self, expected: str, *flags: str) -> None:
        status, out = self.check(*flags)
        self.assertEqual(status, 0, out)
        self.assertIn(expected, out)

    def refuses(self, expected: str, *flags: str) -> None:
        status, out = self.check(*flags)
        self.assertEqual(status, 1, out)
        self.assertIn(expected, out)
        self.assertNotIn("[PASS] All", out)

    def test_a_goal_is_open_until_its_answer_is_proved(self) -> None:
        self.accepts("[OPEN] not proved yet: goal toy")
        self.refuses("goal toy has no `answer` yet", "--require", "toy")
        self.refuses("there is no pending goal other", "--require", "other")
        self.write("Proof", IMPORTS + "lemma : (x : ℕ) → x ≤ x + 2\nlemma x = omega\n")
        self.accepts("[OPEN] not proved yet: goal toy")
        self.write("Proof", ANSWER)
        self.accepts("[PASS] proved: goal toy", "--require", "toy")

    def test_only_a_proof_of_the_goal_itself_counts(self) -> None:
        cases = {
            "wrong value": (ANSWER.replace("x + 2", "x + 3"), "antt refused"),
            "hole": (ANSWER.replace("refl)", "?todo)"), "antt refused"),
            "broken lemma, no answer yet": (IMPORTS + "lemma : 1 ≤ 0\nlemma = omega\n", "antt refused"),
            "axiom": (IMPORTS + "axiom cheat : Goal\nanswer : Goal\nanswer = cheat\n", "AxiomNotAccepted"),
            "another type": (IMPORTS + "answer : ℕ\nanswer = 0\n", 'this must be `"toy.Proof.answer" : "toy.Goal.Goal"`'),
            "the goal under a premise": (
                IMPORTS + "answer : 1 ≤ 0 → Goal\nanswer never = absurd omega\n",
                'this must be `"toy.Proof.answer" : "toy.Goal.Goal"`',
            ),
            "a goal of its own": (
                "from Prim.Native.Nat use ℕ\n\nabbrev Goal : Type 0\nGoal = ℕ\nanswer : Goal\nanswer = 0\n",
                'this must be `"toy.Proof.answer" : "toy.Goal.Goal"`',
            ),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(label):
                self.write("Proof", text)
                self.refuses(expected)

    def test_the_goal_cannot_change_its_meaning(self) -> None:
        for old, new in (("step = 2", "step = 3"), ("f x ≡ x + step", "f x ≡ f x")):
            with self.subTest(new):
                self.write("Goal", GOAL.replace(old, new))
                self.refuses("the meaning of goal toy changed")
        self.write("Goal", GOAL.replace("locked : Goal → Goal", "locked : ℕ → ℕ"))
        self.refuses("this must be")
        self.write("Goal", GOAL)
        self.goal.rename(self.goal.with_name("gone"))
        self.refuses("GOALS.lock lists ['toy'], and tasks/ has []")

    def test_the_library_is_checked_too(self) -> None:
        status, out = self.check(core=True)
        self.assertEqual(status, 0, out)
        source = self.root / LIBRARY / "src" / "QuantMath.antt"
        original = source.read_text(encoding="utf-8")
        cases = {
            "\nbad : 1 ≤ 0\nbad = omega\n": "antt refused verified_libs/rattlex_core",
            "\npub unlisted : 1 ≤ 2\nunlisted = omega\n": "doesn't match THEOREM_SIGNATURES.lock",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                source.write_text(original + text, encoding="utf-8")
                status, out = self.check(core=True)
                self.assertEqual(status, 1, out)
                self.assertIn(expected, out)


if __name__ == "__main__":
    unittest.main()
