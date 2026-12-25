#!/usr/bin/env python3
"""Unit tests for scripts/check_notation.py. gate2_end_to_end.py has texts that the real `antt` accepts."""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from check_notation import BUILT_IN, DELIMITERS, REFUSED_WORDS, SYNTAX, check_library, check_meanings, check_text

ROOT = Path(__file__).resolve().parents[1]
TEXT = """-- infix and mutual in a comment, and `«`
from Prim.Native.Nat use ℕ, zero,
  ◌%◌, ◌*◌

  , ◌≤◌
pub from native.Nat use mod-lt, div-add-mod
from std.List use [], ◌∷◌
from std.Order use ≤_trans

pub record Slice : Type 0 where
  pub len : ℕ -- open
  pub used : ℕ

pub fits : (s : Slice) → s.used % s.len ≤ s.len
fits s = modular s where
  modular : (s : Slice) → s.used % s.len ≤ s.len
  modular s = ≤_trans 0x1F x₁' [] _ omega
"""
# AnTT's keywords that a text may use. For a new one, look at what it can hide before you add it.
ALLOWED_WORDS = """
    data record where deriving pub unfoldable abbrev unfold unfolding ruleset let in do elim as Type
    coe fcoe tcoe hcom com λ package
""".split()  # `package` is refused on its own


class TestCheckNotation(unittest.TestCase):
    def check(self, text: str, names_modules: bool = False) -> str:
        found = check_text(text, ["toy", "std", "native", "Prim"], names_modules)
        return "\n".join(f"{number}: {problem}" for number, problem in found)

    def test_plain_texts_pass(self) -> None:
        self.assertEqual(self.check(TEXT), "")
        self.assertEqual(self.check("-- SPDX\npub mod QuantMath\nmod Proof\n", names_modules=True), "")

    def test_the_repository_passes(self) -> None:
        folders = [ROOT / "verified_libs" / "rattlex_core", *(path.parent for path in ROOT.glob("tasks/*/*/goal/src"))]
        self.assertGreater(len(folders), 1)
        for path in (path for folder in folders for path in folder.glob("src/**/*.antt") if path.name != "Proof.antt"):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(check_text(text, ["rattlex_core", "std", "native", "Prim"], path.name == "Lib.antt"), [], path)

    def test_misleading_notation_is_refused(self) -> None:
        imports, blocks, words = "an import must be", "no blocks", "no fixities"
        comments, own = "no block comments", "no operators of its own"
        cases = {
            "from std.Path use *": imports,
            "from std.Path use refl, *": imports,
            "from std.Bool use false as true": imports,
            "from std.Order (λ x. x) use least": imports,
            "from std.Path use refl\n  «mod»": imports,
            "use std.Path as P": imports,
            "from std.Path use Sub.name": imports,
            "from std.Path use Sub.◌+◌": imports,
            "from std.Path use refl, {-\n-}sym": comments,
            "from std.Path use refl{-": comments,
            "from package.toy.Base use k": "no paths through `package`",
            "pub from package.toy.Base use k": "no paths through `package`",
            "x : T\nx = y where\n  from std.Path use refl": imports,
            "mod Toy (never : 1 ≤ 0) where": blocks,
            "mod _ where\n  x : T": blocks,
            "module Toy (never : 1 ≤ 0) where": blocks,
            "module _ (never : 1 ≤ 0) where\n  x : T": blocks,
            "abbrev mutual\n  x : T": blocks,
            "x : T\nx = y where\n  mod B where": blocks,
            "mutual\n  x : T": blocks,
            "infix 4 ◌≡◌": words,
            "infixl 6 ◌+◌": words,
            "x = open r use *": words,
            "x = (package.Base.a)": "no paths through `package`",
            "pub ◌+◌ : ℕ → ℕ → ℕ": own,
            "x = fold (◌+◌) 0": own,
            "x = «y»": "no names in",
            "{-\nfrom std.Path use refl\n-}": comments,
            "-} x = y": comments,
            "pub 1+1 : ℕ": "`1+1` is a single name",
            "f : (n m n+m : ℕ) → T": "`n+m` is a single name",
            "f : (n m n-m : ℕ) → T": "`n-m` is a single name",
            "f : i ≤ size-1": "`size-1` is a single name",
            "f : x≤y": "`x≤y` is a single name",
            "x = a 𝓁": "`𝓁` (U+1D4C1) isn't in SYMBOLS",  # a letter that looks like `ℓ`
            "x : std.Path.Path": "no paths through a library",
            "x = (a std.Nat.+ b)": "no paths through a library",
            "x = a ≤ (Prim .Nat.b)": "no paths through a library",
            "x = a ≥ b": "`≥` (U+2265) isn't in SYMBOLS",
            "x = \u0430": "`\u0430` (U+0430) isn't in SYMBOLS",  # a Cyrillic letter that looks like `a`
            "x = a\u00a0b": "`\u00a0` (U+00A0) isn't in SYMBOLS",
            "x = a -- \u202e": "U+202E doesn't show",
            "x = a -- \u2028infix": "U+2028 doesn't show",
            "x = a\tb": "U+0009 doesn't show",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertIn(f": {expected}", self.check(text + "\n"))

    def test_an_operator_is_used_as_one(self) -> None:
        imports = "from std.Nat use ◌+◌, ≤_trans\n\n"
        self.assertEqual(self.check(imports + "x = ≤_trans (a + b)\n"), "")
        self.assertIn("3: use an operator as in `a + b`", self.check(imports + "x = fold ◌+◌ 0\n"))
        self.assertIn("1: `≤_trans` is a single name", self.check("x = ≤_trans a b\n"))

    def test_a_known_name_has_to_come_from_elsewhere(self) -> None:
        text = "from std.Path use ◌≡◌, ◌on◌, ap\n\nf : n ≡ 0 → ⊥ -- ⊥\nf = rw [ ← ap ] tt on a\n--\n"
        names = {(1, 30): "ap", (3, 7): "≡", (3, 13): "⊥", (4, 12): "ap", (4, 17): "tt", (4, 20): "on"}
        given = dict.fromkeys(names, "given")

        def check(places: dict) -> list:
            words = {**names, (4, 10): "←", (3, 18): "⊥"}
            tokens = [
                {"line": at[0], "column": at[1], "token": {"kind": "variable", "text": words[at]}, "definitions": place.split()}
                for at, place in places.items()
            ]
            tokens.append({"line": 5, "column": 1, "token": {"kind": "comment", "text": "--"}, "definitions": []})
            return list(check_meanings(text, tokens, str))

        self.assertEqual(check(given), [])
        for at, name in {**names, (4, 10): "←"}.items():
            own = [(at[0], f"`{name}` may not have a meaning of its own")]
            self.assertEqual(check({**given, at: "file"}), own)
            self.assertEqual(check({**given, at: "given file"}), own)
            self.assertEqual(check({**given, at: "library"}), [] if name in ("ap", "on") else own)
        for at, name in names.items():
            unknown = [(at[0], f"AnTT doesn't say what `{name}` means here")]
            self.assertEqual(check({**given, at: ""}), unknown)
            self.assertEqual(check({place: given[place] for place in given if place != at}), unknown)
        # Even if AnTT sees code where check_notation.py sees a comment
        self.assertEqual(check({**given, (3, 18): "file"}), [(3, "`⊥` may not have a meaning of its own")])

    def test_every_keyword_of_antt_is_allowed_or_refused(self) -> None:
        words = json.loads((ROOT / "antt" / "tools" / "words" / "words.json").read_text(encoding="utf-8"))
        known = {*ALLOWED_WORDS, *REFUSED_WORDS} - {"from"}  # which AnTT doesn't reserve
        self.assertEqual(set(words["keywords"]), known)
        self.assertEqual(set(words["delimiters"]), set(DELIMITERS))
        self.assertEqual({*words["signs"], "λ"}, SYNTAX)

    def test_every_name_of_the_prelude_is_known(self) -> None:
        text = (ROOT / "antt" / "crates" / "antt-elab" / "prelude" / "Prim.antt").read_text(encoding="utf-8")
        declared = set(re.findall(r"^(?:\w+ )*pub (?:(?:data|record) )?([^\s({]+)", text, re.MULTILINE))
        constructors = set(re.findall(r"^  ([^\s({]+) : ", text, re.MULTILINE))
        names = {name for name in declared | constructors if "◌" not in name}
        self.assertLessEqual({"⊥", "Path", "Unit", "refl"}, names)
        self.assertLessEqual(names, BUILT_IN)

    def test_a_comment_or_text_hides_nothing(self) -> None:
        for text in ('x = "--" infix', "{- -- -} infix 4", 'x = "a\n-- " mutual', "-- /- «\n  mutual", "p : x--y mod", "p : (x) --y -} mod"):
            with self.subTest(text):
                self.assertNotEqual(self.check(text), "")

    def test_lib_only_names_modules(self) -> None:
        for text in ("mod A where", "pub mod A\n  where", "from A use b", "  mod A", "pub  mod A", "mod _", "module A", "mod {--}A"):
            with self.subTest(text):
                self.assertIn("Lib.antt may only have lines", self.check(text, names_modules=True))

    def test_every_file_but_one_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "goal"
            (folder / "src" / "Deep").mkdir(parents=True)
            (folder / "antt-project.json").write_text('{"name": "toy", "mounts": {"far": "../far"}}', encoding="utf-8")
            for name in ("src/Lib.antt", "src/Goal.antt", "src/Proof.antt", "src/Deep/Proof.antt"):
                (folder / name).write_text("\nx = far.y ⊥\n", encoding="utf-8")

            def check(kind: str, file: str) -> str:
                token = {"kind": "data-type", "text": "⊥"}
                tokens = [{"line": 2, "column": 11, "token": token, "definitions": [{"in": kind, "file": file}]}]
                return "\n".join(check_library(folder, folder / "../lib", lambda name: tokens, skip="src/Proof.antt"))

            found = check("prelude", "prelude:Prim")
            self.assertEqual(found.count("\n"), 2, found)
            self.assertIn("src/Deep/Proof.antt:2: no paths through a library", found)
            self.assertIn("src/Goal.antt:2: no paths through a library", found)
            self.assertIn("src/Lib.antt:2: Lib.antt may only have lines", found)
            self.assertEqual(check("file", f"{directory}/lib/src/Path.antt"), found)
            # Whichever other file it is, and however the path to it is written
            for file in ("src/Goal.antt", "src/Proof.antt", "../goal/src/Deep/Proof.antt", "../lib/../far/src/Path.antt"):
                self.assertEqual(check("file", file).count("`⊥` may not have a meaning"), 3)
            self.assertEqual(check("built", "../lib/src/Path.antt").count("`⊥` may not have a meaning"), 3)
            (folder / "src" / "Goal.antt").write_bytes(b"-- a comment\rx = 1\n")
            self.assertIn("src/Goal.antt:1: U+000D doesn't show", check("prelude", "prelude:Prim"))


if __name__ == "__main__":
    unittest.main()
