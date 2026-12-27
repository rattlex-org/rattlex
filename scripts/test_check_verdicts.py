#!/usr/bin/env python3
"""Unit tests for scripts/check_verdicts.py that need no compiler. gate4_end_to_end.py has the others."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_verdicts
from check_assumptions import collect_lockable_files
from check_verdicts import EXTERN_LINES, LIBRARY, ROOT, UNPROVED_MODULES, Refused, check_unproved_code, find_programs, main

RULE = """rattle_library(
    name = "{crate}",
    unproved = [{modules}],
    sliced = True,
)
"""


class TestCheckVerdicts(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("verified_libs/toy/src/main.rt", "fn main() {}\n")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_rule(self, crate: str, modules: list[str]) -> None:
        self.write(f"{LIBRARY}/{crate}/BUILD.bazel", RULE.format(crate=crate, modules=", ".join(f'"{it}"' for it in modules)))

    def write_library(self) -> None:
        for crate in ("core", "os", "global", "alloc", "std"):
            self.write_rule(crate, list(UNPROVED_MODULES.get(crate, {})))
            self.write(f"{LIBRARY}/{crate}/src/lib.rt", "pub mod lock;\n// An external crate\n")
        for name, lines in EXTERN_LINES.items():
            self.write(f"{LIBRARY}/{name}", "\n".join(["// First", *lines, "}"]) + "\n")

    def refuses(self, reason: str) -> None:
        with self.assertRaisesRegex(Refused, reason):
            check_unproved_code(self.root / LIBRARY)

    # ---- What the library leaves unproved ----

    def test_the_library_leaves_out_only_what_is_listed_and_locked(self) -> None:
        check_unproved_code(ROOT / LIBRARY)
        locked = collect_lockable_files(ROOT)
        for crate, modules in UNPROVED_MODULES.items():
            for module, name in modules.items():
                # Each is a module `unproved`, in its own file or in its parent's
                parent = module.removesuffix("-unproved").replace("-", "/")
                self.assertIn(name, (f"{parent}/unproved.rt", f"{parent}.rt"))
                self.assertIn(f"{LIBRARY}/{crate}/src/{name}", locked)
                ending = ";" if name.endswith("/unproved.rt") else r" \{"
                text = (ROOT / LIBRARY / crate / "src" / f"{parent}.rt").read_text(encoding="utf-8")
                self.assertRegex(text, rf"(?m)^(pub(\(crate\))? )?mod unproved{ending}$")
        for path in [ROOT / LIBRARY / "global/src/lib.rt", *(ROOT / LIBRARY / "global/specs").rglob("*")]:
            self.assertIn(path.relative_to(ROOT).as_posix(), locked)

    def test_another_unproved_module_is_refused(self) -> None:
        self.write_library()
        check_unproved_code(self.root / LIBRARY)
        for crate, modules in (
            ("os", ["semaphore"]),
            ("core", [*UNPROVED_MODULES["core"], "cell"]),
            ("alloc", list(UNPROVED_MODULES["alloc"])[1:]),  # The list has to be true in both directions
            ("std", 2 * list(UNPROVED_MODULES["std"])),
            ("fresh", ["lib"]),
        ):
            with self.subTest(crate):
                self.write_library()
                self.write_rule(crate, modules)
                self.refuses(f"the modules that `{crate}` leaves unproved have changed")

    def test_a_contract_that_is_only_assumed_is_refused(self) -> None:
        block = 'unsafe extern "Rattle" {\n    #[total]\n    safe fn truth() -> u8\n        ensures { result ≡ 1 };\n}\n'
        for name, text in (
            ("os/src/lib.rt", block),
            ("os/src/lock/word.rt", "pub mod a;\n" + block.replace('"Rattle"', '"C"')),
            ("os/src/lib.rt", "/* A comment\n// */ " + block),
            ("os/src/lib.rt", "macro_rules! declare { ($($it:tt)*) => { unsafe extern $($it)* } }\n"),
            ("os/src/other.rs", block),
            ("global/src/lib.rt", 2 * block),
            ("core/src/ffi.rt", ""),
            ("core/src/ffi.rt", "\n".join(EXTERN_LINES["core/src/ffi.rt"]) + "*/ " + block),
        ):
            with self.subTest(text):
                self.write_library()
                path = self.write(f"{LIBRARY}/{name}", text)
                self.refuses(f"the lines of {name} with the word `extern` have changed")
                path.unlink()

    def test_all_sources_are_read(self) -> None:
        self.refuses("there is no .*BUILD.bazel")
        self.write_library()
        (self.root / LIBRARY / "core/src/ffi.rt").unlink()
        self.refuses("core/src/ffi.rt is gone")
        self.write_library()
        (self.root / "elsewhere").mkdir()
        (self.root / LIBRARY / "os/src/lock").symlink_to(self.root / "elsewhere")
        self.refuses("os/src/lock is a link to a folder")

    def test_the_gate_looks_before_it_proves_anything(self) -> None:
        self.write_library()
        self.write_rule("os", ["semaphore"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            status = main(["--compiler", str(self.root / "missing")], self.root)
        self.assertEqual(status, 1)
        self.assertIn("the modules that `os` leaves unproved have changed: semaphore", out.getvalue())

    # ---- The programs ----

    def test_a_program_needs_a_name_of_its_own(self) -> None:
        self.write_library()
        self.assertEqual([program.name for program in find_programs(self.root)], ["toy"])
        for name in ("core", "std", "logic", "with_core", "rattlex_core"):
            with self.subTest(name):
                path = self.write(f"verified_libs/{name}/src/main.rt", "fn main() {}\n")
                with self.assertRaisesRegex(Refused, f"verified_libs/{name} needs another name"):
                    find_programs(self.root)
                path.unlink()

    def test_no_test_runs_before_the_last_proof(self) -> None:
        self.write("verified_libs/zoo/src/main.rt", "fn main() {}\n")
        executable = self.write("executable", "")
        for name in ("toy", "zoo"):
            test = f"open({str(self.root / 'done')!r}, 'a').write('test of {name}\\n')\n"
            self.write(f"verified_libs/{name}/test_program.py", test)
        for refused in (False, True):
            done = self.write("done", "")

            def prove(program: Path) -> Path:
                if refused and program.name == "zoo":
                    raise Refused("no verdict")
                with done.open("a", encoding="utf-8") as file:
                    file.write(f"proof of {program.name}\n")
                return executable

            prover = mock.Mock(crates=["core", "std"], prove_program=prove)
            out = io.StringIO()
            with mock.patch.object(check_verdicts, "make_prover", return_value=prover):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    status = main([], self.root)
            expected = ["proof of toy"] if refused else ["proof of toy", "proof of zoo", "test of toy", "test of zoo"]
            self.assertEqual((status, done.read_text(encoding="utf-8").splitlines()), (int(refused), expected), out.getvalue())
            self.assertIn("They leave out 9 modules", out.getvalue())


if __name__ == "__main__":
    unittest.main()
