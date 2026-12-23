#!/usr/bin/env python3
"""Unit & red-team regression tests for scripts/check_theorem_signatures.py."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from check_theorem_signatures import (
    LockFile,
    PublicSurface,
    TheoremEntry,
    find_public_theorems_in_src,
    format_lock_file,
    parse_antt_core_stdout,
    parse_lock_file,
    read_public_surface,
    verify_check_log,
    verify_entries,
    verify_no_unlisted_public_theorems,
    verify_public_meanings,
    verify_public_surface,
)


def make_stdout(
    cache_dir: str,
    stmt_line: str,
    def_line: str = "record SegmentLayout : Type 0 where\n  block_size : ℕ",
    rests: int = 120,
    axioms: str = "none",
    kernels: tuple[str, ...] = ("new", "proved"),
) -> str:
    hdr = []
    for k in kernels:
        hdr.append(f"kernel: {k}")
        hdr.append(
            f'"{cache_dir}": 31 modules checked; '
            "not checked: 0 files with statements alone, 0 second files with the same items; "
            f'not read: 1 other file, the folder "{cache_dir}/records"'
        )
    hdr.append("checked: 3681 items")
    hdr.append("native extensions enabled: nat; items that took an answer from native code: 1124")
    hdr.append("")
    body = [
        def_line,
        "",
        stmt_line,
        f"-- it rests on {rests} other items; items that took an answer from native code: 4; axioms: {axioms}",
        "passed",
    ]
    return "\n".join(hdr + body) + "\n"


ORIG_STMT = (
    '"rattlex_core.SegmentAddr.distinct_slots_disjoint" : (s : SegmentLayout) → (i j : ℕ) → '
    "i < 64 → j < 64 → i ≢ j → (slot_ptr s i + s.block_size ≤ slot_ptr s j) ⊎ "
    "(slot_ptr s j + s.block_size ≤ slot_ptr s i)"
)


def demo_interface(module: str = "Demo") -> dict:
    """An interface as `antt check` writes it, less the keys that the check doesn't read."""
    home = f"rattlex_core.{module}."
    rows, exports = [], []

    def item(name: str, kernel: dict, public: bool = True, kind: object = "def", **marks: object) -> None:
        if not (isinstance(kind, dict) and "field" in kind):
            marks = {"pub": public, "unfoldable": "def" in kernel, "fixity": None, "spelling": name} | marks
            marks["spelling"] = marks["spelling"].replace(".", " ")
            exports.append({"global": len(rows)} | marks)
        rows.append({"name": name, "kind": kind, "kernel": kernel})

    item("helper", {"def": home + "helper"})
    item("secret", {"def": home + "secret"}, public=False)
    item("◌⊕◌", {"def": home + "◌⊕◌"}, fixity=["left", 65])
    item("Layout", {"record": home + "Layout"}, kind="record")
    for name, public in {"size": True, "inner": False}.items():
        kind = {"field": 3, "fixity": None, "pub": public}
        item(f"Layout.{name}", {"fieldfn": f"{home}Layout.{name}"}, kind=kind)
    item("Private", {"record": home + "Private"}, public=False, kind="record")
    kind = {"field": 6, "fixity": None, "pub": True}
    item("Private.x", {"fieldfn": home + "Private.x"}, kind=kind)
    item("Result", {"sort": 0, "data": home + "Result"}, kind="sort")
    item("ok", {"con": 0, "data": home + "Result"}, kind={"con": 8})
    item("count", {"sealed": home + "count"}, unfoldable=True)
    item("Hidden.shown", {"sealed": home + "Hidden.shown"}, spelling="shown")
    item("Visible.lemma", {"sealed": home + "Visible.lemma"})
    uses = [
        {"spelling": spelling, "of": of, "pub": public, "unfoldable": False, "fixity": None}
        for spelling, of, public in [
            ("refl", "std.Path.refl", False),
            ("zero", "native.Nat.ℕ native.Nat.zero", True),
            ("two", "rattlex_core.Other.two", True),
        ]
    ]
    modules = [["Hidden", home + "Hidden", False], ["Bits", "native.Bits", True]]
    return {"module": module, "globals": rows, "exports": exports, "uses": uses, "modules": modules}


def checked_file(interface: dict) -> str:
    return (
        f"--@ antt-checked 98\n--@ module rattlex_core.{interface['module']}\n--@ library rattlex_core\n"
        f"--@ interface {json.dumps(interface, ensure_ascii=False)}\n--@ body 4\n--@ module of the body\n"
    )


def read_surface(*interfaces: dict) -> PublicSurface:
    with tempfile.TemporaryDirectory() as td:
        for interface in interfaces:
            path = Path(td) / f"rattlex_core.{interface['module']}.oantt"
            path.write_text(checked_file(interface), encoding="utf-8")
        other = checked_file(demo_interface()).replace("--@ library rattlex_core", "--@ library std")
        (Path(td) / "std.Demo.oantt").write_text(other, encoding="utf-8")
        return read_public_surface(Path(td))


class TestTheoremSignatureLock(unittest.TestCase):
    def test_deterministic_across_temp_dirs_and_proof_body_refactors(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out1 = make_stdout("/tmp/tmp.AAA111", ORIG_STMT, rests=120)
        out2 = make_stdout("/tmp/tmp.ZZZ999", ORIG_STMT, rests=999)
        p1 = parse_antt_core_stdout(out1, names, "both")
        p2 = parse_antt_core_stdout(out2, names, "both")
        self.assertEqual(p1, p2)

    def test_rejects_custom_axiom(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out = make_stdout("/tmp/c", ORIG_STMT, axioms="cheat_ax")
        with self.assertRaisesRegex(ValueError, "forbidden axioms"):
            parse_antt_core_stdout(out, names, "both")

    def test_rejects_single_kernel_when_both_required(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        out = make_stdout("/tmp/c", ORIG_STMT, kernels=("new",))
        with self.assertRaisesRegex(ValueError, "expected both 'new' and 'proved'"):
            parse_antt_core_stdout(out, names, "both")

    def test_roundtrip_blocks_statement_hollowing_and_def_tampering(self) -> None:
        names = ["rattlex_core.SegmentAddr.distinct_slots_disjoint"]
        seed = LockFile(
            kernel="both",
            allow_native_ext="nat",
            axioms="none",
            entries=[
                TheoremEntry(
                    name=names[0],
                    kind="substantive",
                    block_sha256="",
                    statement="",
                )
            ],
        )
        p_orig = parse_antt_core_stdout(make_stdout("/tmp/c1", ORIG_STMT), names, "both")
        with tempfile.TemporaryDirectory() as td:
            lock_path = Path(td) / "THEOREM_SIGNATURES.lock"
            lock_path.write_text(format_lock_file(seed, p_orig), encoding="utf-8")
            loaded = parse_lock_file(lock_path)

            self.assertEqual(verify_entries(loaded, p_orig), [])

            # Attack A: hollow theorem conclusion to `s.base_addr ≡ s.base_addr`
            hollowed_stmt = (
                '"rattlex_core.SegmentAddr.distinct_slots_disjoint" : '
                "(s : SegmentLayout) → (i j : ℕ) → i < 64 → j < 64 → i ≢ j → s.base_addr ≡ s.base_addr"
            )
            p_hollow = parse_antt_core_stdout(make_stdout("/tmp/c2", hollowed_stmt), names, "both")
            errs_a = verify_entries(loaded, p_hollow)
            self.assertEqual(len(errs_a), 1)
            self.assertIn("THEOREM STATEMENT CHANGED / HOLLOWED", errs_a[0])

            # Attack B: keep statement identical, secretly tamper referenced definition
            p_def_tamper = parse_antt_core_stdout(
                make_stdout(
                    "/tmp/c3",
                    ORIG_STMT,
                    def_line="record SegmentLayout : Type 0 where\n  block_size : Bool",
                ),
                names,
                "both",
            )
            errs_b = verify_entries(loaded, p_def_tamper)
            self.assertEqual(len(errs_b), 1)
            self.assertIn("REFERENCED DEFINITION CHANGED", errs_b[0])

    def test_rejects_unlisted_public_trivial_theorems_and_all_three_variants(self) -> None:
        lock = LockFile(
            kernel="both",
            allow_native_ext="nat",
            axioms="none",
            entries=[
                TheoremEntry(
                    name="rattlex_core.Demo.real_thm",
                    kind="substantive",
                    block_sha256="0" * 64,
                    statement="...",
                )
            ],
        )
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            (src / "Lib.antt").write_text("pub mod Demo\n", encoding="utf-8")
            (src / "Demo.antt").write_text(
                "-- comment pub fake_comment : ℕ\n"
                "{- nested {- pub block_comment : ℕ -} -}\n"
                "pub record Foo : Type 0 where\n"
                "  pub field_a : ℕ\n"
                "abbrev pub helper_fn : ℕ → ℕ\n"
                "helper_fn x = x\n"
                "private_lemma : (x : ℕ) → x ≤ x\n"
                "private_lemma x = omega\n"
                "pub real_thm : (x : ℕ) → x ≡ x\n"
                "real_thm x = refl\n",
                encoding="utf-8",
            )
            # Clean source with only locked `real_thm` passes
            self.assertEqual(verify_no_unlisted_public_theorems(lock, src), [])

            # Variant 1: plain `pub impressive_name : (x : ℕ) → x ≤ x`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write("pub impressive_name : (x : ℕ) → x ≤ x\nimpressive_name x = omega\n")
            errs1 = verify_no_unlisted_public_theorems(lock, src)
            self.assertEqual(len(errs1), 1)
            self.assertIn("rattlex_core.Demo.impressive_name", errs1[0])

            # Variant 2: `unfoldable pub fake_unfoldable : (x : ℕ) → x ≤ x`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write("unfoldable pub fake_unfoldable : (x : ℕ) → x ≤ x\nfake_unfoldable x = omega\n")

            # Variant 3: alias-hidden `abbrev pub` (no `≤` or `≡` in signature line)
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write(
                    "abbrev HiddenProp : Type 0\nHiddenProp = (x : ℕ) → x ≤ x\n"
                    "abbrev pub fake_alias : HiddenProp\nfake_alias x = omega\n"
                )

            # Variant 4: nested `mod Sub where` indented `pub`
            with (src / "Demo.antt").open("a", encoding="utf-8") as f:
                f.write(
                    "mod Sub where\n"
                    "  pub nested_fake : (x : ℕ) → x ≤ x\n"
                    "  nested_fake x = omega\n"
                )

            errs_all = verify_no_unlisted_public_theorems(lock, src)
            joined = "\n".join(errs_all)
            self.assertIn("rattlex_core.Demo.impressive_name", joined)
            self.assertIn("rattlex_core.Demo.fake_unfoldable", joined)
            self.assertIn("rattlex_core.Demo.fake_alias", joined)
            self.assertIn("rattlex_core.Demo.Sub.nested_fake", joined)

    def test_check_log_must_report_no_problem(self) -> None:
        good = (
            "src/Lib.antt: 0 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "src/Numa/Slab.antt: 6 declaration(s) admitted, 0 rejected, 0 with holes\n"
            "antt-project.json: library `rattlex_core`: 2 module(s), 6 declaration(s) admitted, 0 not, "
            "with 24 module(s) of its dependencies (24 elaborated)\n"
        )
        self.assertEqual(verify_check_log(good), [])
        # What `antt check` prints when it refuses something
        file_end, library_end = "6 declaration(s) admitted, 0 rejected, 0 with holes", "2 module(s), 6 decl"
        for old, new in [
            (file_end, "6 declaration(s) admitted, 1 rejected, 0 with holes"),
            (file_end, "6 declaration(s) admitted, 0 rejected, 1 with holes"),
            (file_end, file_end + ", 1 axiom"),
            (file_end, "0 declaration(s) admitted, 0 rejected, 0 with holes; stopped before the end of the file"),
            (library_end, "2 module(s) (1 with errors), 6 decl"),
            (library_end, "2 module(s) (beside them 1 file that is no module), 6 decl"),
            ("6 declaration(s) admitted, 0 not,", "6 declaration(s) admitted, 1 not,"),
            ("library `rattlex_core`", "library `std`"),
        ]:
            with self.subTest(new):
                self.assertEqual(good.count(old), 1)
                self.assertEqual(len(verify_check_log(good.replace(old, new))), 1)
        self.assertEqual(len(verify_check_log("")), 1)

    def test_lock_header_cannot_ask_for_less(self) -> None:
        for change in ({"kernel": "new"}, {"allow_native_ext": "nat,list"}, {"axioms": "cheat"}):
            header = {"kernel": "both", "allow_native_ext": "nat", "axioms": "none"}
            with self.subTest(change):
                self.assertEqual(verify_entries(LockFile(**header, entries=[]), {}), [])
                lock = LockFile(**(header | change), entries=[])
                errs = verify_entries(lock, {})
                self.assertEqual(len(errs), 1)
                self.assertIn(f"lock file must require {next(iter(change))}", errs[0])

    def test_public_surface_lists_what_antt_calls_public(self) -> None:
        self.assertEqual(
            read_surface(demo_interface()).names,
            {
                "rattlex_core.Demo": [
                    "constructor ok",
                    "data Result",
                    "def helper",
                    "def ◌⊕◌ (infix left 65)",
                    "field Layout.size",
                    "module Bits = native.Bits",
                    "record Layout",
                    "sealed Visible.lemma",
                    "sealed shown = Hidden.shown",
                    "unfoldable sealed count",
                    "use two = rattlex_core.Other.two",
                    "use zero = native.Nat.ℕ native.Nat.zero",
                ]
            },
        )

    def test_public_surface_lock_rejects_added_removed_and_changed_names(self) -> None:
        lock = LockFile("both", "nat", "none", [], public_surface=read_surface(demo_interface()).names)
        self.assertEqual(verify_public_surface(lock, read_surface(demo_interface())), [])

        def errors(change) -> list[str]:
            interface = demo_interface()
            change(interface)
            return verify_public_surface(lock, read_surface(interface))

        added = "UNLISTED PUBLIC NAME in rattlex_core.Demo: "
        removed = "LOCKED PUBLIC NAME REMOVED OR CHANGED in rattlex_core.Demo: "
        by_name = {row["name"]: at for at, row in enumerate(demo_interface()["globals"])}

        def export(name: str, **marks: object):
            def change(interface: dict) -> None:
                next(e for e in interface["exports"] if e["global"] == by_name[name]).update(marks)

            return change

        def field(name: str, **marks: object):
            return lambda interface: interface["globals"][by_name[name]]["kind"].update(marks)

        cases = {
            "private made public": (export("secret", pub=True), [added + "`def secret`"]),
            "public made private": (export("helper", pub=False), [removed + "`def helper`"]),
            "field made public": (field("Layout.inner", pub=True), [added + "`field Layout.inner`"]),
            "field opened": (
                field("Layout.size", opened=True),
                [added + "`field Layout.size opened`", removed + "`field Layout.size`"],
            ),
            "can be unfolded": (
                export("Visible.lemma", unfoldable=True),
                [added + "`unfoldable sealed Visible.lemma`", removed + "`sealed Visible.lemma`"],
            ),
            "other precedence": (
                export("◌⊕◌", fixity=["left", 70]),
                [added + "`def ◌⊕◌ (infix left 70)`", removed + "`def ◌⊕◌ (infix left 65)`"],
            ),
            "re-export": (
                lambda interface: interface["uses"][0].update(pub=True),
                [added + "`use refl = std.Path.refl`"],
            ),
            "re-exported module": (
                lambda interface: interface["modules"].append(["Path", "std.Path", True]),
                [added + "`module Path = std.Path`"],
            ),
            "the same name twice": (
                lambda interface: interface["exports"].append(interface["exports"][0]),
                [added + "`def helper`"],
            ),
        }
        for label, (change, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(errors(change), expected)

        with self.subTest("new module"):
            errs = verify_public_surface(lock, read_surface(demo_interface(), demo_interface("Demo.Hidden")))
            self.assertEqual(len(errs), 12)
            self.assertTrue(all("UNLISTED PUBLIC NAME in rattlex_core.Demo.Hidden" in e for e in errs), errs)

        # A lock without the sections is an error, not a reason to skip the check
        lock.public_surface = {}
        self.assertEqual(len(verify_public_surface(lock, read_surface(demo_interface()))), 1)

    def test_every_public_name_needs_a_locked_meaning(self) -> None:
        surface = read_surface(demo_interface())
        lemma = TheoremEntry("rattlex_core.Demo.Visible.lemma", "substantive", "", "")
        lock = LockFile("both", "nat", "none", [lemma])
        printed = {
            "Demo.helper": '"rattlex_core.Demo.helper" = λ x. x',
            "Demo.◌⊕◌": '"rattlex_core.Demo.◌⊕◌" = λ x y. x',
            "Demo.count": 'sealed "rattlex_core.Demo.count" : Sub ℕ [Υ "s" ↦ "u"]',
            "Demo.Hidden.shown": 'sealed "rattlex_core.Demo.Hidden.shown" : Sub ℕ [Υ "s" ↦ "u"]',
            "Demo.Layout": 'record "rattlex_core.Demo.Layout" : Type 0 where',
            "Demo.Result": 'data "rattlex_core.Demo.Result" (A : Type 0) : Type 0 where',
            "Other.two": '"rattlex_core.Other.two" = \\nat 2',
        }
        self.assertEqual(verify_public_meanings(lock, surface, "\n".join(printed.values())), [])
        for name in printed:
            with self.subTest(name):
                rest = [line for other, line in printed.items() if other != name]
                # Neither a mention, nor its type alone, says what a name stands for
                rest += [f'"rattlex_core.{name}" : ℕ', f'"x" : ℕ → data "rattlex_core.{name}"']
                errs = verify_public_meanings(lock, surface, "\n".join(rest))
                self.assertEqual(len(errs), 1, errs)
                self.assertIn("PUBLIC NAME WITH NO LOCKED MEANING", errs[0])
                self.assertIn(surface.items[f"rattlex_core.{name}"], errs[0])
        # A lock holds only the type of what it lists. That will do for a theorem, but not for a value
        # that other modules can unfold.
        lock.entries = [TheoremEntry(item, "substantive", "", "") for item in surface.items]
        errs = verify_public_meanings(lock, surface, "")
        self.assertEqual(len(errs), 3, errs)
        for name in ("def helper", "def ◌⊕◌", "unfoldable sealed count"):
            self.assertTrue(any(f"`{name}" in e and "Lock a theorem whose statement uses it" in e for e in errs), errs)
        lock.entries = []
        errs = verify_public_meanings(lock, surface, "\n".join(printed.values()))
        self.assertEqual(len(errs), 1)
        self.assertIn("If it is a theorem, lock it", errs[0])

    def test_public_surface_fails_closed(self) -> None:
        def broken(change) -> dict:
            interface = demo_interface()
            change(interface)
            return interface

        ruleset = broken(lambda it: it["globals"][0].update(kernel={"set": True}))
        no_mark = broken(lambda it: it["exports"][0].pop("pub"))
        for label, interface in {"ruleset": ruleset, "export without a mark": no_mark}.items():
            with self.subTest(label), self.assertRaises((ValueError, LookupError)):
                read_surface(interface)

        with tempfile.TemporaryDirectory() as td:
            cache = Path(td)
            with self.assertRaisesRegex(ValueError, "no checked file"):
                read_public_surface(cache)
            text = checked_file(demo_interface())
            (cache / "a.oantt").write_text(text, encoding="utf-8")
            (cache / "b.oantt").write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "two checked files"):
                read_public_surface(cache)
            for key in ("module", "library", "interface"):
                line = next(it for it in text.splitlines(True) if it.startswith(f"--@ {key} "))
                (cache / "b.oantt").write_text(text.replace(line, ""), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, f"no {key} line"):
                    read_public_surface(cache)
                (cache / "b.oantt").write_text(line + text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, f"two {key} lines"):
                    read_public_surface(cache)

    def test_public_surface_sections_round_trip(self) -> None:
        name = "rattlex_core.SegmentAddr.distinct_slots_disjoint"
        parsed = parse_antt_core_stdout(make_stdout("/tmp/c", ORIG_STMT), [name], "both")
        lock = LockFile("both", "nat", "none", [TheoremEntry(name, "substantive", "", "")])
        lock.public_surface = {"rattlex_core.A": ["def x", "def x"], "rattlex_core.A.B": ["use y = std.y"]}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "THEOREM_SIGNATURES.lock"
            text = format_lock_file(lock, parsed)
            path.write_text(text, encoding="utf-8")
            loaded = parse_lock_file(path)
            self.assertEqual(loaded.public_surface, lock.public_surface)
            self.assertEqual(verify_entries(loaded, parsed), [])
            for bad in ("[public_surface rattlex_core.C]\ndef y\n", "[public_surface rattlex_core.A]\n| def y\n"):
                path.write_text(text + bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    parse_lock_file(path)

    def test_live_repo_has_zero_unlisted_public_theorems(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        lock_path = repo_root / "THEOREM_SIGNATURES.lock"
        src_dir = repo_root / "verified_libs" / "rattlex_core" / "src"
        lock = parse_lock_file(lock_path)
        discovered, parse_errs = find_public_theorems_in_src(src_dir)
        self.assertEqual(parse_errs, [])
        self.assertEqual(discovered, {e.name for e in lock.entries})
        self.assertEqual(verify_no_unlisted_public_theorems(lock, src_dir), [])
        self.assertTrue(lock.public_surface)


if __name__ == "__main__":
    unittest.main()
