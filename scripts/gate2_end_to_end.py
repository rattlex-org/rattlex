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
# AnTT accepts each of these beside GOAL, and `⊥`, `+` or `Path` then isn't what a reader takes it for
OWN_MEANINGS = (
    "abbrev ⊥ : Type 0\n⊥ = ℕ",
    "abbrev ⊥ {ℓ} : Type 0\n(⊥) = ℕ",
    "pub data ⊥ {ℓ} : Type ℓ where\n  mk : ⊥",
    "pub record ⊥ {ℓ} : Type ℓ where",
    "data T : Type 0 where\n  ⊥ : T",
    "abbrev f : Type 1\nf = (A ⊥ : Type 0) → ⊥",
    "abbrev f : ℕ → ℕ → ℕ\nf = λ (x : ℕ) ⊥. ⊥",
    "abbrev f : ℕ → ℕ → ℕ\nf (x) ⊥ = ⊥",
    "abbrev f : {x : ℕ} → ℕ → ℕ\nf {x} ⊥ = ⊥",
    "abbrev f : ℕ → ℕ\nf (⊥) = ⊥",
    "abbrev f : Type 0\nf = let ⊥ = ℕ in ⊥",
    "abbrev f : ℕ × ℕ → ℕ\nf p = let (x, ⊥) = p in ⊥",
    "data T : Type 0 where\n  pair : ℕ → ℕ → T\nabbrev f : T → ℕ\nf p = elim p [ pair (x) ⊥ ↦ ⊥ ]",
    "abbrev f : ℕ → ℕ\nf x = g x where\n  g : ℕ → ℕ\n  g ⊥ = ⊥",
    "abbrev f : Type 1\nf = (ℕ : Type 0) → ℕ",
    "abbrev ¬ : Type 0 → Type 0\n(¬) _ = ℕ",
    "abbrev + : ℕ → ℕ → ℕ\n(+) a b = a",
    "abbrev * : ℕ → ℕ\n* x = x",
    "abbrev ← : ℕ → ℕ\n← x = x",
    "abbrev Path : (A : Type 0) → A → A → Type 0\nPath _ _ _ = ℕ",
    "abbrev f : Type 1\nf = (Unit : Type 0) → Unit",
    "abbrev IsProp : Type 0 → Type 0\nIsProp _ = ℕ",
    "abbrev f : Type 1\nf = (zero : Type 0) → zero",
    "data T : Type 0 where\n  zero : T",
)
ANSWER = IMPORTS + "answer : Goal\nanswer = (λ x. x + 2, λ x. refl)\n"

# Two modules pass on one operator, and only the way in which they group a chain of it differs
OPERATORS = {
    "Lib": "pub mod Base\npub mod Raw\npub mod LeftOf\npub mod RightOf\npub mod Left\npub mod Right\npub mod Use\n",
    "Base": """infix 4 ◌≡◌
abbrev pub ◌≡◌ {l} : {A : Type l} → A → A → Type l
◌≡◌ {A = A} x y = Path A x y

abbrev pub refl {l} : {A : Type l} → {x : A} → x ≡ x
refl {x = x} = λ i. x

pub data T : Type 0 where
  a : T
  b : T
  c : T
  node : T → T → T

abbrev pub ◌⋆◌ : T → T → T
◌⋆◌ x y = node x y
""",
    "Raw": "from toy.Base use T\nmod Raw (k : T) where\npub from toy.Base use ◌⋆◌\n",
    "LeftOf": "from toy.Base use T\nmod LeftOf (k : T) where\npub from toy.Raw k use ◌⋆◌\ninfixl 6 ◌⋆◌\n",
    "RightOf": "from toy.Base use T\nmod RightOf (k : T) where\npub from toy.Raw k use ◌⋆◌\ninfixr 6 ◌⋆◌\n",
    "Left": "from toy.Base use a\npub from toy.LeftOf a use ◌⋆◌\n",
    "Right": "from toy.Base use a\npub from toy.RightOf a use ◌⋆◌\n",
}
LEFT, RIGHT = "from toy.Left use ◌⋆◌\n", "from toy.Right use ◌⋆◌\n"
AS_LEFT, AS_RIGHT = (
    f"from toy.Base use a, b, c, node, ◌≡◌, refl\n{{}}\np : a ⋆ b ⋆ c ≡ {tree}\np = refl\n"
    for tree in ("node (node a b) c", "node a (node b c)")
)
# `package.toy` is this library, and `«package».toy` is a block, where 1 + 1 is 0
PACKAGE = {
    "Lib": "pub mod Nat\npub mod Use\n",
    "Nat": """pub data ℕ : Type 0 where
  zero : ℕ
  suc : ℕ → ℕ

infixl 6 ◌+◌
abbrev pub ◌+◌ : ℕ → ℕ → ℕ
zero + m = m
suc n + m = suc (n + m)
""",
    "Use": """use toy.Nat
from toy.Nat use ℕ, zero, suc

mod «package» where
  pub mod toy where
    pub mod Nat where
      infixl 6 ◌+◌
      abbrev pub ◌+◌ : ℕ → ℕ → ℕ
      a + b = zero

p : Path ℕ (suc zero «package».toy.Nat.+ suc zero package.toy.Nat.+ suc zero) (RESULT)
p = λ i. RESULT
""",
}
# `facade` passes on a module and a type that are both named `Sum`, and both have an operator `◌+◌`
FACADE = {
    "antt-project.json": '{"name": "app", "src": "src", "mounts": {"base": "base", "facade": "facade"}}',
    "base/antt-project.json": '{"name": "base", "src": "."}',
    "base/Lib.antt": "pub mod Data\npub mod Sum\n",
    "base/Data.antt": """infixl 6 ◌+◌
pub data Sum : Type 0 where
  zero : Sum
  ◌+◌ : Sum → Sum → Sum
""",
    "base/Sum.antt": """from base.Data use Sum, zero

infixl 6 ◌+◌
abbrev pub ◌+◌ : Sum → Sum → Sum
x + y = zero
""",
    "facade/antt-project.json": '{"name": "facade", "src": ".", "mounts": {"base": "../base"}}',
    "facade/Lib.antt": "pub use base.Sum\npub from base.Data use Sum\n",
}
TWO_MEANINGS = """from base.Data use Sum, zero

p : Path Sum (CLAIM) zero
p = λ i. zero
"""


VALUES = """pub data T : Type 0 where
  a : T
  b : T

pub data Same : T → T → Type 0 where
  same : {x : T} → Same x x

pub record Box : Type 0 where
  pub it : T
"""
VAL_IS_A, VAL_IS_B = (f"from toy.T use T, {name}\nabbrev pub val : T\nval = {name}\n" for name in "ab")
DEPENDENCY = {
    "base/antt-project.json": '{"name": "base", "src": "."}',
    "base/Lib.antt": VALUES,
}
# For each fault: the modules, other files beside them, and the words of the refusal
MISREAD: dict[str, tuple[dict[str, str], dict[str, str], str]] = {
    "R101: through its type's name, `a` is the module's `a`, which is `b`": (
        {
            "Lib": "pub mod T\npub mod Swapped\nmod Use\n",
            "T": VALUES,
            "Swapped": "pub from toy.T use T, a as b, b as a\n",
            "Use": "from toy.T use Same, same\nfrom toy.Swapped use T.a\n\np : Same a toy.T.b\np = same\n",
        },
        {},
        "does not pass it on under that name",
    ),
    "R111: `toy.One` below the header is what a glob calls `toy`": (
        {
            "Lib": "pub mod T\npub mod One\npub mod Two\npub mod Fake\npub mod Use\n",
            "T": VALUES,
            "One": VAL_IS_A,
            "Two": VAL_IS_B,
            "Fake": "pub use toy.Two as One\n",
            "Use/Sub": "pub use toy.Fake as toy\n",
            "Use": """pub mod Sub
from package.toy.T use b, Same, same
from Sub use *

mod _ where
  from toy.One use val
  p : Same val b
  p = same
""",
        },
        {},
        "the glob of `toy.Use.Sub` brings `toy`",
    ),
    "R131: a mounted library's parameter is looked up behind `Q`": (
        {
            "Lib": """from base use T, a, b, Box
use lib.P a as Q

instance pub local : Box
local = record { it = b }

p : T
p = Q.seen.val
"""
        },
        {
            **DEPENDENCY,
            "antt-project.json": '{"name": "toy", "mounts": {"base": "base", "lib": "lib", "lib.P.seen": "seen"}}',
            "lib/antt-project.json": '{"name": "lib", "src": ".", "mounts": {"base": "../base"}}',
            "lib/Lib.antt": "pub mod P\n",
            "lib/P.antt": "from base use T\nmod P (x : T) where\npub val : T\nval = x\n",
            "seen/antt-project.json": '{"name": "seen", "src": ".", "mounts": {"base": "../base"}}',
            "seen/Lib.antt": "from base use T, Box\nmod seen ⦃box : Box⦄ where\npub val : T\nval = box.it\n",
        },
        "`Q.seen.val` comes through a module that has parameters",
    ),
    "E280: inside `◌+◌-◌`, its own signs mean two other operators": (
        {
            "Lib": "pub mod T\nmod Use\n",
            "T": VALUES,
            "Use": """from toy.T use T

infixr 7 ◌+◌
abbrev ◌+◌ : T → T → T
x + y = x

infixr 4 ◌-◌
abbrev ◌-◌ : T → T → T
x - y = y

infixr 5 ◌+◌-◌
◌+◌-◌ : T → T → T → T
◌+◌-◌ x y z = inner
  where
    inner : T
    inner = x + y - z
""",
        },
        {},
        "`+` is a name part of `◌+◌-◌`, which is not in scope inside its own `where` block",
    ),
    "E281: a name of the file means a constructor, and then a variable": (
        {
            "Lib": "pub mod T\npub mod Use\n",
            "T": VALUES,
            "Use/Sub": "pub data D : Type 0 where\n  c : D\n  d : D\n",
            "Use": """pub mod Sub
from toy.T use T, a, b
from Sub use *

f : D → T
f c = a

abbrev c : T
c = b
""",
        },
        {},
        "`c` is not in scope: the file declares it further down",
    ),
    "E288: another project file gives `base` another meaning": (
        {"Lib": "pub mod Child\n", "Child/Lib": "from base use T\n\nabbrev pub f : T → T\nf x = x\n"},
        {
            **DEPENDENCY,
            "antt-project.json": '{"name": "toy", "mounts": {"base": "base"}}',
            "src/Child/antt-project.json": '{"name": "child", "src": ".", "mounts": {"base": "../../other"}}',
            "other/antt-project.json": '{"name": "base", "src": "."}',
            "other/Lib.antt": "pub data Other : Type 0 where\n",
        },
        "lies below another project file",
    ),
    "E307: `it` is the box's, until a line below declares another": (
        {
            "Lib": "pub mod T\nmod Use\n",
            "T": VALUES,
            "Use": """from toy.T use T, a, b, Same, Box

mod X where
  record Claim : Type 0 where
    box : Box
    open box use *
    claim : Same it a
  it : T
  it = b
""",
        },
        {},
        "`it` is not in scope: the file declares it further down",
    ),
}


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
        (self.root / "antt").symlink_to(ROOT / "antt")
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

    def test_a_goal_must_be_easy_to_read(self) -> None:
        from_nat = "from Prim.Native.Nat use ℕ, ◌+◌\n"
        own_plus = "\n\ninfixl 6 ◌+◌\nabbrev ◌+◌ : ℕ → ℕ → ℕ\nx + y = x\n\n"
        block = "mod _ (never : ℕ) where\n  " + GOAL.split("\n\n", 1)[1].replace("\n", "\n  ").rstrip() + "\n"
        cases = {
            "minus as plus": (GOAL.replace("◌+◌", "◌-◌ as ◌+◌"), "1: an import must be"),
            "a path": (GOAL.replace("f x ≡ x + step", "std.Path.Path ℕ (f x) (x + step)"), "no paths through"),
            "a plus of its own": (
                GOAL.replace(from_nat, "from Prim.Native.Nat use ℕ\n").replace("\n\n", own_plus, 1),
                "no operators of its own",
            ),
            "a premise far above": (GOAL.split("\n\n", 1)[0] + "\n\n" + block, "4: no blocks"),
            "the same, by another word": (GOAL.split("\n\n", 1)[0] + "\n\n" + block.replace("mod", "module"), "4: no blocks"),
            "a comment in an import": (GOAL.replace("ℕ, ◌+◌", "ℕ, {-\n-}◌+◌"), "1: no block comments"),
            "a path from the package": (GOAL.replace("from std", "from package.std"), "2: no paths through `package`"),
            "an operator by a path": (GOAL.replace("std.Path use ", "std use Path."), "2: an import must be"),
            "a name that looks like a sum": (  # `x+1` is always 2 here
                GOAL.replace("step : ℕ\nstep = 2", "x+1 : ℕ\nx+1 = 2").replace("x + step", "x+1"),
                "`x+1` is a single name",
            ),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(label):
                self.write("Goal", text)
                self.refuses("antt accepts tasks/P0-00/P0-00a/goal, but its text is easily misread")
                self.refuses(expected)
        goal = GOAL.replace("use ℕ", "use zero, ℕ", 1)
        for declared in OWN_MEANINGS:
            with self.subTest(declared):
                self.write("Goal", f"{goal}\n{declared}\n")
                self.refuses("antt accepts tasks/P0-00/P0-00a/goal, but its text is easily misread")
                self.refuses("may not have a meaning of its own")
        # A proof may use it all, since the gate compares what it proves with `Goal`
        self.write("Goal", GOAL)
        helpers = "\nmod _ (n : ℕ) where\n  infixl 6 ◌⊕◌\n  ◌⊕◌ : ℕ → ℕ → ℕ\n  x ⊕ y = n\n"
        self.write("Proof", ANSWER + helpers)
        self.accepts("[PASS] proved: goal toy", "--require", "toy")

    def test_the_library_is_checked_too(self) -> None:
        status, out = self.check(core=True)
        self.assertEqual(status, 0, out)
        source = self.root / LIBRARY / "src" / "QuantMath.antt"
        original = source.read_text(encoding="utf-8")
        cases = {
            "\nbad : 1 ≤ 0\nbad = omega\n": "antt refused verified_libs/rattlex_core",
            "\npub unlisted : 1 ≤ 2\nunlisted = omega\n": "doesn't match THEOREM_SIGNATURES.lock",
            "\nmutual\n  f : ℕ → ℕ\n  f x = x\n": "but its text is easily misread",
            "\ndata Flag : Type 0 where\n  On : Flag\n  Off : Flag\nis_on : Flag → ℕ\nis_on LIMIT = 0\n": "antt warned of a misleading pattern",
            "\nis_fp16 : FloatFormat → ℕ\nis_fp16 FP16 = 0\n": "antt warned of a misleading pattern",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                source.write_text(original + text, encoding="utf-8")
                status, out = self.check(core=True)
                self.assertEqual(status, 1, out)
                self.assertIn(expected, out)


class TestReadingOfTexts(unittest.TestCase):
    """AnTT used to accept texts that say something false, and still does (tests/soundness_regressions/)."""

    def antt(self, texts: dict[str, str], others: dict[str, str] | None = None) -> tuple[int, str]:
        """Check these modules, with other files beside their folder."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "src"
            files = {"antt-project.json": '{"name": "toy"}', **(others or {})}
            for name, text in (files | {f"src/{module}.antt": text for module, text in texts.items()}).items():
                path = source.parent / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            command = [str(BINARIES / "antt"), "check", "src", "--no-cache"]
            checked = subprocess.run(
                command, cwd=source.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8"
            )
        return checked.returncode, checked.stdout

    def reads(self, texts: dict[str, str], expected: str | None) -> None:
        """`antt` must refuse the texts with these words, or accept them if there are none."""
        status, out = self.antt(texts)
        self.assertEqual(status, 0 if expected is None else 1, out)
        self.assertIn(expected or " 0 not", out)

    def test_one_operator_has_one_grouping(self) -> None:
        grouping = {LEFT: (AS_LEFT, AS_RIGHT), RIGHT: (AS_RIGHT, AS_LEFT)}
        for line, (right, wrong) in grouping.items():
            with self.subTest(line):
                self.reads({**OPERATORS, "Use": right.format(line)}, None)
                self.reads({**OPERATORS, "Use": wrong.format(line)}, "TypeMismatch")
        for lines in (LEFT + RIGHT, RIGHT + LEFT):
            for text in (AS_LEFT, AS_RIGHT):
                with self.subTest(lines + text):  # E172: the first line won
                    self.reads({**OPERATORS, "Use": text.format(lines)}, "one name has only one fixity")

    def test_a_fixity_in_a_mutual_block_is_not_dropped(self) -> None:
        for text in (AS_LEFT, AS_RIGHT):
            head, claim = text.format(LEFT).split("\n\n")
            block = "mutual\n  infixr 6 ◌⋆◌\n  " + claim.rstrip().replace("\n", "\n  ")
            with self.subTest(block):  # R89: the text says "from the right", and AnTT read it from the left
                self.reads({**OPERATORS, "Use": f"{head}\n\n{block}\n"}, "is not declared in this block")

    def test_a_block_named_package_is_not_the_package(self) -> None:
        for result, expected in (("suc zero", None), ("zero", "BoundaryMismatch")):
            with self.subTest(result):  # E302: 0 + 1 was 0
                self.reads({**PACKAGE, "Use": PACKAGE["Use"].replace("RESULT", result)}, expected)

    def test_e269_covered_module_operator_is_refused(self) -> None:
        # E269: infix use of a module operator behind a type of the same name with its own operator must be refused.
        for claim, expected in (
            ("zero facade.Sum.+ zero", "which covers the module's"),
            ("facade.Sum.◌+◌ zero zero", "BoundaryMismatch"),
        ):
            with self.subTest(claim):
                status, out = self.antt({"Lib": "mod Use\n", "Use": TWO_MEANINGS.replace("CLAIM", claim)}, FACADE)
                self.assertEqual(status, 1, out)
                self.assertIn(expected, out)

    def test_the_second_batch_of_fixes(self) -> None:
        # `antt` accepted all of these before
        for fault, (texts, others, expected) in MISREAD.items():
            with self.subTest(fault):
                status, out = self.antt(texts, others)
                self.assertEqual(status, 1, out)
                self.assertIn(expected, out)


if __name__ == "__main__":
    unittest.main()
