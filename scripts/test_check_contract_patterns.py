#!/usr/bin/env python3
"""Unit tests for scripts/check_contract_patterns.py (KD-008 gate check)."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import check_assumptions
import check_verdicts
import recheck_verdicts
from check_contract_patterns import (
    ROOT,
    check_claim,
    check_program,
    check_repository,
)

OPEN_DEFECT = ROOT / "docs" / "audit_logs" / "evidence" / "2026-12-26-kd008-contract-patterns"


class TestCheckContractPatterns(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def make_program(
        self,
        main_rt: str,
        spec_antt: str = "",
        guarantee_antt: str = "",
        extra_rt: dict[str, str] | None = None,
    ) -> Path:
        prog = self.root / "verified_libs" / "toy"
        self.write("verified_libs/toy/src/main.rt", main_rt)
        if spec_antt:
            self.write("verified_libs/toy/specs/Lib.antt", spec_antt)
        if guarantee_antt:
            self.write("verified_libs/toy/proofs/Guarantee.antt", guarantee_antt)
        for rel, body in (extra_rt or {}).items():
            self.write(f"verified_libs/toy/src/{rel}", body)
        return prog

    def test_real_repository_passes(self) -> None:
        self.assertEqual(check_repository(ROOT), [])

    def test_all_ten_kd008_reproducers_are_refused(self) -> None:
        cases = sorted(main.parents[1] for main in OPEN_DEFECT.glob("*/src/main.rt"))
        self.assertEqual(len(cases), 10)
        for case in cases:
            with self.subTest(case.name):
                findings = check_program(case, ROOT)
                self.assertTrue(findings, f"expected KD-008 case `{case.name}` to be refused")

    def test_non_crate_enum_variants_and_prelude_type_params_are_not_allowed(self) -> None:
        """Unscoped uppercase names (including Prelude data params T/E) must be refused."""
        for typo in ("Error", "Nothing", "Empty", "Zero", "Null", "Non", "Eror", "T", "E"):
            with self.subTest(typo):
                prog = self.make_program(
                    f"fn f(x: Option<u8>) -> bool\n"
                    f"    ensures {{ elim x [ | Some {typo} ↦ true | None ↦ false ] ≡ true }}\n"
                    f"{{ true }}\n"
                )
                findings = check_program(prog, ROOT)
                self.assertTrue(any(f.word == typo for f in findings), findings)

    def test_own_crate_enum_variants_are_allowed(self) -> None:
        prog = self.make_program(
            "pub enum Phase { Open, Done }\n"
            "fn f(p: Phase) -> bool\n"
            "    ensures { elim p [ | Open ↦ true | Done ↦ false ] ≡ true }\n"
            "{ true }\n",
            spec_antt=(
                "from Rattle.toy.types use\n"
                "    Done, Open, Phase\n"
                "from std.Bool use Bool, false, true\n"
                "abbrev pub is_done : Phase → Bool\n"
                "is_done Done = true\n"
                "is_done Open = false\n"
            ),
        )
        self.assertEqual(check_program(prog, ROOT), [])

    def test_other_enum_variants_in_match_arms_are_refused(self) -> None:
        cases = (
            (
                "option_vs_other_enum",
                "enum Kind { Missing, Found }\n"
                "fn f(x: Option<Option<u8>>) -> bool\n"
                "    ensures { elim x [ Some (Some _) ↦ ⊥ | Missing ↦ Unit {0} ] }\n"
                "{ true }\n",
                "Missing Some",
            ),
            (
                "result_vs_other_enum",
                "enum Status { Fine, Error }\n"
                "fn f(x: Result<Result<u8, u8>, u8>) -> bool\n"
                "    ensures { elim x [ Ok (Ok _) ↦ ⊥ | Error ↦ Unit {0} ] }\n"
                "{ true }\n",
                "Error Ok",
            ),
            (
                "guillemet_other_enum",
                "enum Kind { Missing, Found }\n"
                "fn f(x: Option<u8>) -> bool\n"
                "    ensures { elim x [ Some _ ↦ ⊥ | «Missing» ↦ Unit {0} ] }\n"
                "{ true }\n",
                "Missing Some",
            ),
        )
        for name, src, expected in cases:
            with self.subTest(name):
                prog = self.make_program(src)
                words = {f.word for f in check_program(prog, ROOT)}
                self.assertIn(expected, words, f"{name}: got {words}")

    def test_comment_or_string_cannot_spoof_enum_variant(self) -> None:
        prog = self.make_program(
            "// enum Fake {\n//     LIMIT,\n// }\n"
            'const NOTE: &str = "enum Fake { BOGUS }";\n'
            "fn f(x: Option<u8>) -> bool\n"
            "    ensures { elim x [ | Some LIMIT ↦ true | Some BOGUS ↦ true | None ↦ false ] ≡ true }\n"
            "{ true }\n"
        )
        words = {f.word for f in check_program(prog, ROOT)}
        self.assertIn("LIMIT", words)
        self.assertIn("BOGUS", words)

    def test_let_lambda_do_and_quantifier_patterns_are_refused(self) -> None:
        cases = (
            ("let_bare", "ensures { let LIMIT = x in true }", "LIMIT"),
            ("let_ctor", "ensures { let Some LIMIT = x in true }", "LIMIT"),
            ("let_mark", "ensures { let («LIMIT», _) = x in «LIMIT» ≡ x.0 }", "LIMIT"),
            ("let_literal", "ensures { let 1u8 = x in true }", "1u8"),
            ("let_neg", "ensures { let (-1, _) = x in true }", "-1"),
            ("let_char", "ensures { let ('a', _) = x in true }", "'a'"),
            ("let_dollar", "ensures { let ($x, _) = x in true }", "$x"),
            ("let_record", "ensures { let record { a = LIMIT; b = _ } = x in true }", "LIMIT"),
            ("lam_bare", "ensures { (λ LIMIT. true) x }", "LIMIT"),
            ("lam_typed", "ensures { (λ (LIMIT : ℕ). true) x }", "LIMIT"),
            ("lam_tuple", "ensures { (λ (Color::Red, _). true) x }", "Color::Red"),
            ("do_bind", "ensures { do { LIMIT ← f x; return true } }", "LIMIT"),
            ("quantifier", "ensures { (LIMIT : ℕ) × (x ≡ Some LIMIT) }", "LIMIT"),
            ("ghost_eq", "ghost bad = { λ LIMIT. LIMIT };", "LIMIT"),
        )
        for name, clause, expected in cases:
            with self.subTest(name):
                prog = self.make_program(
                    f"const LIMIT: u8 = 5;\nfn f(x: u8) -> bool\n    {clause}\n{{ true }}\n"
                )
                words = {f.word for f in check_program(prog, ROOT)}
                self.assertIn(expected, words, f"{name}: got {words}")

    def test_all_rt_clause_positions_are_scanned(self) -> None:
        cases = (
            (
                "ghost_field",
                "const LIMIT: u8 = 5;\n"
                "struct Even { n: (u8, u8), ghost even: { let (LIMIT, _) = n in LIMIT ≡ n.0 } }\n",
            ),
            (
                "canceled",
                "const LIMIT: u8 = 5;\n"
                "async fn wait(n: (u8, u8)) -> u8\n"
                "    canceled { let (LIMIT, _) = n in LIMIT ≡ n.0 }\n"
                "{ n.0 }\n",
            ),
            (
                "prove_macro",
                "const LIMIT: u8 = 5;\n"
                "fn main() -> u8 {\n"
                "    prove! { let (LIMIT, _) = (0, 0) in LIMIT ≡ 0 };\n"
                "    0\n"
                "}\n",
            ),
            (
                "requires_star",
                "const LIMIT: u8 = 5;\n"
                "fn f(x: u8) -> u8 requires* { let LIMIT = x in true } { x }\n",
            ),
            (
                "ensures_star",
                "const LIMIT: u8 = 5;\n"
                "fn f(x: u8) -> u8 ensures* { let LIMIT = result in true } { x }\n",
            ),
            (
                "always_and_panics_only_if",
                "const LIMIT: u8 = 5;\n"
                "fn f(x: u8) -> u8 always { let LIMIT = x in true } { x }\n",
            ),
            (
                "for_string_clause",
                "const LIMIT: u8 = 5;\n"
                'fn f(x: u8) -> u8 for "step" { let LIMIT = x in true } { x }\n',
            ),
        )
        for name, src in cases:
            with self.subTest(name):
                prog = self.make_program(src)
                words = {f.word for f in check_program(prog, ROOT)}
                self.assertIn("LIMIT", words, f"{name}: got {words}")

    def test_unicode_in_ghost_field_does_not_crash_or_false_alarm(self) -> None:
        prog = self.make_program(
            "const LIMIT: u8 = 5;\n"
            "struct Even {\n"
            "    n: (u8, u8),\n"
            "    ghost even: { (λ (it : ℕ). it ≡ n.0) n.0 },\n"
            "}\n"
            "fn main() -> u8 { Even { n: (8, 9) }.n.0 }\n"
        )
        self.assertEqual(check_program(prog, ROOT), [])

    def test_antt_lexer_byte_literals_slashes_and_comments(self) -> None:
        cases = (
            (
                "rt_byte_quote",
                "const LIMIT: u8 = 5;\n"
                "fn f(x: (u8, u8)) -> (u8, u8)\n"
                "    ensures { let q : ℕ = b'\"' in let (LIMIT, _) = result in let a : ℕ = b'\"' in LIMIT ≡ result.0 }\n"
                "{ x }\n",
                "",
                "LIMIT",
            ),
            (
                "rt_byte_bracket",
                "const limit: u8 = 5;\n"
                "fn f(x: Option<u8>) -> Option<u8>\n"
                "    ensures { elim result [ None ↦ let close : ℕ = b']' in ⊥ | Some limit ↦ Unit {0} ] }\n"
                "{ x }\n",
                "",
                "limit",
            ),
            (
                "spec_byte_quote",
                "fn main() -> u8 { 0 }\n",
                "from Prim.Native.Nat use ℕ\n"
                "from RattleGenerated.Prelude use None, Option, Some\n"
                "abbrev pub quote : ℕ\nquote = b'\"'\n"
                "abbrev pub is_limit : Option ℕ → Type 0\n"
                "is_limit (Some LIMIT) = Unit {0}\n"
                "is_limit None = ⊥\n"
                "abbrev pub again : ℕ\nagain = b'\"'\n",
                "LIMIT",
            ),
            (
                "spec_byte_bracket",
                "fn main() -> u8 { 0 }\n",
                "from Prim.Native.Nat use ℕ\n"
                "from RattleGenerated.Prelude use None, Option, Some\n"
                "abbrev pub is_limit : Option ℕ → Type 0\n"
                "is_limit x = elim x [ None ↦ let close : ℕ = b']' in ⊥ | Some LIMIT ↦ Unit {0} ]\n",
                "LIMIT",
            ),
            (
                "spec_double_slash_is_not_comment",
                "fn main() -> u8 { 0 }\n",
                "from Prim.Native.Nat use ℕ\n"
                "from RattleGenerated.Prelude use None, Option, Some\n"
                "abbrev pub six//two : ℕ\nsix//two = 3\n"
                "abbrev pub is_limit : Option ℕ → Type 0\n"
                "is_limit x = elim x [ None ↦ let half : ℕ = six//two in ⊥ | Some LIMIT ↦ Unit {0} ]\n",
                "LIMIT",
            ),
            (
                "comment_braces_inside_ensures",
                "const LIMIT: u8 = 5;\n"
                "fn f(x: Option<u8>) -> bool\n"
                "    ensures\n"
                "    {\n"
                "        -- closing brace } inside line comment\n"
                "        {- nested {- } -} block comment -}\n"
                '        let _ = "}" in\n'
                "        elim x [ | Some LIMIT ↦ true | None ↦ false ]\n"
                "    }\n"
                "{ true }\n",
                "",
                "LIMIT",
            ),
        )
        for name, main_rt, spec_antt, expected in cases:
            with self.subTest(name):
                prog = self.make_program(main_rt, spec_antt=spec_antt)
                words = {f.word for f in check_program(prog, ROOT)}
                self.assertIn(expected, words, f"{name}: got {words}")

    def test_indented_spec_where_and_mod_equations_are_checked(self) -> None:
        cases = (
            (
                "where_block",
                "abbrev pub is_limit : Option ℕ → Type 0\n"
                "is_limit x = go x\n"
                "  where\n"
                "    go : Option ℕ → Type 0\n"
                "    go (Some LIMIT) = Unit {0}\n"
                "    go _ = ⊥\n",
                "LIMIT",
            ),
            (
                "mod_params",
                "mod _ (extra : ℕ) where\n"
                "  abbrev pub is_limit_of : Option ℕ → Type 0\n"
                "  is_limit_of (Some LIMIT) = Unit {0}\n"
                "  is_limit_of _ = ⊥\n",
                "LIMIT",
            ),
            ("top_level_suffixed", "bad 5u8 = 0\n", "5u8"),
            ("top_level_typo", "bad (Some Non) = 0\n", "Non"),
            ("top_level_const", "bad limit = 0\n", "limit"),
        )
        for name, body, expected in cases:
            with self.subTest(name):
                prog = self.make_program(
                    "const limit: u8 = 5;\nfn main() -> u8 { 0 }\n",
                    spec_antt=(
                        "from Prim.Native.Nat use ℕ\n"
                        "from RattleGenerated.Prelude use Option, Some\n"
                        f"{body}"
                    ),
                )
                words = {f.word for f in check_program(prog, ROOT)}
                self.assertIn(expected, words, f"{name}: got {words}")

    def test_what_declares_no_name_hides_none(self) -> None:
        head = "from RattleGenerated.Prelude use None, Option, Some\n"
        cases = {
            # An import in a block ends with its own lines
            "import": "mod _ (n : ℕ) where\n  from std.Bool use\n    true, false\n  f : Option ℕ → Type 0\n  f (Some LIMIT) = Unit {0}\n",
            # Neither line declares `LIMIT`, though a ` : ` comes after it
            "arm": "f : Option ℕ → Type 0\nf x = elim x [ None ↦ ⊥ | Some\n  LIMIT ↦ let n : ℕ = 0 in Unit {0} ]\n",
            "let": "f : Option ℕ → Type 0\nf x = let\n  LIMIT : Option ℕ = x in Unit {0}\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                prog = self.make_program("const LIMIT: u8 = 5;\nfn main() -> u8 { 0 }\n", head + text)
                self.assertIn("LIMIT", {finding.word for finding in check_program(prog, ROOT)})
        prog = self.make_program(
            "fn f(x: Option<u8>) -> bool\n    ensures {\n        elim x [ None ↦ ⊥ | Some\n            Non ↦ let n : ℕ = 0 in ⊤ ]\n    }\n{ true }\n"
        )
        self.assertIn("Non", {finding.word for finding in check_program(prog, ROOT)})

    def test_a_mark_joined_to_a_name_is_no_way_around(self) -> None:
        for word in ("&LIMIT", "&limit", "*limit", "limit|more", "limit+1", "+5", "x≤limit", "-LIMIT", "-limit"):
            with self.subTest(word):
                prog = self.make_program(
                    f"const LIMIT: u8 = 5;\nconst limit: u8 = 5;\nfn f(x: Option<u8>) -> bool\n    ensures {{ elim x [ Some {word} ↦ ⊤ | _ ↦ ⊥ ] }}\n{{ true }}\n",
                    f"f : Option ℕ → Type 0\nf (Some {word}) = Unit {{0}}\n",
                )
                found = [finding.path for finding in check_program(prog, ROOT) if finding.word == word]
                self.assertEqual(len(found), 2, found)
        # AnTT has operators of its own with a non-ASCII symbol (including `-ℤ`)
        prog = self.make_program("fn main() -> u8 { 0 }\n", "f : ℤ → ℤ\nf n = -ℤ (n +ℤ n *ℤ n)\n")
        self.assertEqual({finding.word for finding in check_program(prog, ROOT)} - {"ℤ"}, set())

    def test_a_variant_stands_only_in_the_pattern_of_an_arm(self) -> None:
        kind = "enum Kind { Missing, Found }\nfn f(x: Option<Kind>) -> bool\n    ensures { CLAIM }\n{ true }\n"
        for claim in ("let (Missing, _) = (x, 0) in ⊤", "(λ Missing. ⊤) x", "(Missing : Option ℕ) × (x ≡ Missing)"):
            with self.subTest(claim):
                prog = self.make_program(kind.replace("CLAIM", claim))
                self.assertIn("Missing", {finding.word for finding in check_program(prog, ROOT)})
        prog = self.make_program(kind.replace("CLAIM", "elim x [ Some Missing ↦ ⊤ | Some Found ↦ ⊥ | None ↦ ⊥ ]"))
        self.assertEqual(check_program(prog, ROOT), [])
        # AnTT built-ins (`Unit`, `Type`) and qualified guillemet variants (`Kind.«Type»`) must not be falsely flagged.
        builtin_clash = (
            "enum Kind { Unit, Type }\n"
            "fn g(x: Kind) -> bool\n"
            "    ensures { (A : Type 0) → x ≡ Kind.«Type» → Unit {0} }\n"
            "{ true }\n"
        )
        self.assertEqual(check_program(self.make_program(builtin_clash), ROOT), [])

    def test_qualified_names_are_left_to_antt(self) -> None:
        prog = self.make_program(
            "fn f(x: Option<u8>) -> bool\n"
            "    ensures { elim x [ Option.Some n ↦ n ≡ n | Option.None ↦ true ] }\n"
            "{ true }\n",
            spec_antt=(
                "from Prim.Native.Nat use ℕ\n"
                "from RattleGenerated.Prelude use Option\n"
                "abbrev pub ok : Option ℕ → ℕ\n"
                "ok x = elim x [ Option.Some n ↦ n | Option.None ↦ 0 ]\n"
                "abbrev pub typo_for_antt : Option ℕ → ℕ\n"
                "typo_for_antt x = elim x [ Option.Non ↦ 0 | _ ↦ 1 ]\n"
            ),
        )
        self.assertEqual(check_program(prog, ROOT), [])

    def test_valid_binders_ghost_imports_and_raw_pointer_types_are_allowed(self) -> None:
        prog = self.make_program(
            "ghost { from Rattle.toy.specs.Lib use Good };\n"
            "fn ptr_helper<T>(p: *const T) -> bool\n"
            "    where *const T: Copy\n"
            "    ensures { (λ {A : Type 0} (it : A). Good it) p }\n"
            "    ensures { let ok_val : ℕ ≡ 0 = refl in true }\n"
            "{ true }\n",
            spec_antt=(
                "from Prim.Native.Nat use ℕ\n"
                "from RattleGenerated.Prelude use\n"
                "    None, Option, Some\n"
                "from std.List use List, [], ◌∷◌\n"
                "abbrev pub Good : {A : Type 0} → A → Type 0\n"
                "Good _ = Unit {0}\n"
                "abbrev pub if_some : {A B : Type 0} → Option A → (A → Option B) → Option B\n"
                "if_some None _ = None\n"
                "if_some (Some it) next = next it\n"
                "abbrev pub head : List ℕ → Option ℕ\n"
                "head [] = None\n"
                "head (first ∷ rest) = Some first\n"
            ),
            guarantee_antt=(
                "from Prim.Native.Nat use ℕ\n"
                "abbrev pub claim {𝓁} : ℕ → ℕ\n"
                "claim inputs = (λ status _. status) inputs 0\n"
            ),
        )
        self.assertEqual(check_program(prog, ROOT), [])

    def test_imported_and_aliased_constants_are_refused(self) -> None:
        self.write("rattle/library/std/src/lib.rt", "pub const magic_limit: u8 = 5;\n")
        prog1 = self.make_program(
            "use std::magic_limit;\n"
            "fn f(x: Option<u8>) -> bool\n"
            "    ensures { elim x [ | Some magic_limit ↦ true | None ↦ false ] ≡ true }\n"
            "{ true }\n"
        )
        self.assertIn("magic_limit", {f.word for f in check_program(prog1, self.root)})

        prog2 = self.make_program(
            "mod inner { pub const LIMIT: u8 = 5; }\n"
            "use inner::LIMIT as limit;\n"
            "fn f(x: Option<u8>) -> bool\n"
            "    ensures { elim x [ | Some limit ↦ true | None ↦ false ] ≡ true }\n"
            "{ true }\n"
        )
        self.assertIn("limit", {f.word for f in check_program(prog2, ROOT)})

    def test_guarantee_and_recheck_claim_are_checked(self) -> None:
        prog = self.make_program(
            "fn main() -> u8 { 0 }\n",
            guarantee_antt="claim inputs = elim inputs [ | Some LIMIT ↦ 0 | _ ↦ 1 ]\n",
        )
        self.assertTrue(any(f.word == "LIMIT" for f in check_program(prog, ROOT)))

        claim = self.write(
            "rattle/bootstrap/recheck/claims/toy.antt",
            "abbrev pub claim : ℕ → ℕ\nclaim LIMIT = 0\n",
        )
        self.assertTrue(any(f.word == "LIMIT" for f in check_claim(claim, ROOT)))

    def test_gate4_and_recheck_refuse_before_running_tools(self) -> None:
        self.make_program(
            "const LIMIT: u8 = 5;\n"
            "fn main() -> u8\n"
            "    ensures { let (LIMIT, _) = (0, 0) in true }\n"
            "{ 0 }\n"
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = check_verdicts.main(["--compiler", str(self.root / "missing")], self.root)
        self.assertEqual(status, 1)
        self.assertIn("misleading KD-008 pattern binder", out.getvalue())

        self.write(
            "rattle/bootstrap/recheck/claims/toy.antt",
            "abbrev pub claim : ℕ → ℕ\nclaim Non = 0\n",
        )
        with self.assertRaisesRegex(check_verdicts.Refused, "misleading KD-008 pattern binder"):
            recheck_verdicts.recheck(self.root, "toy", [], self.root)

    def test_gate1_check_assumptions_refuses_kd008_pattern(self) -> None:
        self.write(
            "TRUST_LEDGER.md",
            "| Assumption ID | 状态 | 适用范围 |\n| :--- | :--- | :--- |\n| `ASM-001` | `ACTIVE` | `models/x86_64/` |\n",
        )
        self.make_program(
            "const N: u8 = 5;\n"
            "fn main() -> u8\n"
            "    ensures { elim Some(0) [ | Some N ↦ true | None ↦ false ] }\n"
            "{ 0 }\n"
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = check_assumptions.main(["--ledger", "TRUST_LEDGER.md", "--root", str(self.root)])
        self.assertEqual(status, 1)
        self.assertIn("MISLEADING_CONTRACT_PATTERN", out.getvalue())


if __name__ == "__main__":
    unittest.main()
