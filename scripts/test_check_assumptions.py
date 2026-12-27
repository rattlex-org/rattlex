#!/usr/bin/env python3
"""Unit & red-team regression tests for scripts/check_assumptions.py."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from check_assumptions import (
    CORE_TCB_PREFIXES,
    check_committed_files,
    check_forbidden_cargo_configs,
    detect_protected_changes,
    is_core_tcb_path,
    is_lockable,
    iter_project_files,
    list_committed_files,
    main as cli_main,
    normalize_repo_path,
    parse_active_assumption_scopes,
    parse_active_assumptions,
    read_nul_changed_files,
    scan_file,
    verify_spec_lock,
    write_spec_lock,
)


SAMPLE_LEDGER = """# Test Ledger
| Assumption ID | 状态 | 适用范围 |
| :--- | :--- | :--- |
| `ASM-001` | `ACTIVE` | `models/x86_64/` |
| `ASM-004` | `ACTIVE` | `runtime/ffi_guard/` |
| `ASM-005` | `ACTIVE` | `runtime/`, `verified_libs/` |
| `ASM-099` | `RETIRED` | `old/` |
"""


class TestCheckAssumptions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ledger = self.root / "TRUST_LEDGER.md"
        self.ledger.write_text(SAMPLE_LEDGER, encoding="utf-8")
        self.active = parse_active_assumptions(self.ledger)
        self.scopes = parse_active_assumption_scopes(self.ledger)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_parse_active_only_and_scopes(self) -> None:
        self.assertEqual(self.active, {"ASM-001", "ASM-004", "ASM-005"})
        self.assertEqual(self.scopes["ASM-001"], ["models/x86_64/"])
        self.assertEqual(self.scopes["ASM-004"], ["runtime/ffi_guard/"])
        self.assertEqual(self.scopes["ASM-005"], ["runtime/", "verified_libs/"])

    def test_valid_in_scope_annotated_assumption_passes(self) -> None:
        src = self.root / "runtime" / "ffi_guard" / "ffi_guard.rt"
        src.parent.mkdir(parents=True)
        src.write_text(
            "// ASSUME_ID(ASM-004)\nassume(external_buf_not_freed);\n",
            encoding="utf-8",
        )
        violations, debt = scan_file(src, self.root, self.scopes, strict_tier2=True)
        self.assertEqual(violations, [])
        self.assertEqual(debt, 0)

    def test_out_of_scope_assumption_spoofing_fails(self) -> None:
        # Attack: cite ASM-001 (x86 silicon) to authorize `axiom` inside runtime/
        src = self.root / "runtime" / "spoof_axiom.antt"
        src.parent.mkdir(parents=True)
        src.write_text("-- ASSUME_ID(ASM-001)\naxiom pwn : Empty\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.scopes, strict_tier2=True)
        codes = {v.code for v in violations}
        self.assertIn("ASSUMPTION_OUT_OF_SCOPE", codes)
        self.assertIn("UNANNOTATED_AXIOM", codes)

    def test_unannotated_axiom_fails(self) -> None:
        src = self.root / "bad.antt"
        src.write_text("axiom magic_bypass : False\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.scopes)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "UNANNOTATED_AXIOM")

    def test_retired_assumption_fails(self) -> None:
        src = self.root / "retired.rt"
        src.write_text("// ASSUME_ID(ASM-099)\nassume(old_rule);\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.scopes)
        codes = {v.code for v in violations}
        self.assertIn("UNREGISTERED_ASSUMPTION", codes)

    def test_sorry_placeholder_and_url_comment_trick_fail(self) -> None:
        src = self.root / "incomplete.antt"
        src.write_text("theorem foo : True := sorry\n", encoding="utf-8")
        violations, _ = scan_file(src, self.root, self.scopes)
        self.assertEqual([v.code for v in violations], ["PROOF_PLACEHOLDER"])

        # Attack: hide `axiom` / `sorry` after a URL containing `//` inside a string literal
        tricky = self.root / "comment_trick.c"
        tricky.write_text('const char *u = "https://example.com"; /* axiom sorry */\n', encoding="utf-8")
        v_trick, _ = scan_file(tricky, self.root, self.scopes)
        codes = {v.code for v in v_trick}
        self.assertIn("PROOF_PLACEHOLDER", codes)
        self.assertIn("UNANNOTATED_AXIOM", codes)

    def test_only_what_is_surely_a_comment_is_skipped(self) -> None:
        code = {
            "a.antt": ["{- -- -} axiom f : A", "{-\n-- -} axiom f : A", "-- «\n-- » sorry", 'x = "\n-- " sorry', "mod x--y where axiom f : A"],
            "a.lean": ["/- -- -/ axiom f : A", "def t := {x // sorry}"],
            "a.rt": ["/* // */ sorry", "/*\n// */ sorry", 'let s = "\n// "; sorry', "x -- sorry"],
            "a.h": ["/* // */ assume(x);"],
        }
        comments = {
            "a.antt": ["-- no axiom here, and it isn't sorry", "x = 1 -- (assume) a < b // c", "x = (y)-- no axiom"],
            "a.lean": ["-- no axiom here"],
            "a.rt": ["// no axiom -- none", 'let s = "//"; // we assume that'],
            "a.h": ["// we assume that x < y"],
        }
        for expected, cases in ((1, code), (0, comments)):
            for name, texts in cases.items():
                for text in texts:
                    with self.subTest(text, name=name):
                        path = self.root / name
                        path.write_text(text + "\n", encoding="utf-8")
                        violations, _ = scan_file(path, self.root, self.scopes)
                        self.assertEqual(len(violations), expected, violations)

    def test_antt_hole_fails_but_get_elem_qmark_passes(self) -> None:
        bad = self.root / "hole.antt"
        bad.write_text("foo x = ?todo\n", encoding="utf-8")
        v_bad, _ = scan_file(bad, self.root, self.scopes)
        self.assertEqual([v.code for v in v_bad], ["PROOF_PLACEHOLDER"])

        good = self.root / "clean.antt"
        good.write_text(
            "-- comment with ?ignored_in_comment\n"
            "from native.List use get_elem?\n"
            "bar xs i = get_elem? xs i\n",
            encoding="utf-8",
        )
        v_good, _ = scan_file(good, self.root, self.scopes)
        self.assertEqual(v_good, [])

    def test_bazel_proved_false_and_permanent_asm_spoofing_fail(self) -> None:
        bzl = self.root / "models" / "x86_64" / "BUILD.bazel"
        bzl.parent.mkdir(parents=True)
        # Even with in-scope ASM-001 and strict_tier2=False, permanent ASM-001 cannot authorize proved = False
        bzl.write_text("# ASSUME_ID(ASM-001)\nrattle_library(name = 'x', proved = False)\n", encoding="utf-8")
        violations, _ = scan_file(bzl, self.root, self.scopes, strict_tier2=False)
        self.assertEqual([v.code for v in violations], ["UNPROVED_FLAG"])

    def test_every_way_to_leave_out_a_bazel_proof_fails(self) -> None:
        bzl = self.root / "BUILD.bazel"
        cases = {
            "proved = False,": 1,
            "proved=0)": 1,
            "proved = True if fast else False,": 1,
            '**{"proved": False}': 1,
            'unproved = ["io-error"],': 1,
            'unproved_tests = ["slow"],': 1,
            '""" # """; x(proved = False)': 1,
            'x = """\n# """; y(proved = False)': 1,
            "proved = True,": 0,
            "proved = True)": 0,
            "# proved = False would skip it": 0,
        }
        for text, expected in cases.items():
            with self.subTest(text):
                bzl.write_text(text + "\n", encoding="utf-8")
                violations, _ = scan_file(bzl, self.root, self.scopes, strict_tier2=True)
                self.assertEqual([v.code for v in violations], ["UNPROVED_FLAG"] * expected)

    def test_asm005_allowed_in_tier0_blocked_in_strict_tier2(self) -> None:
        src = self.root / "runtime" / "arena.rt"
        src.parent.mkdir(parents=True)
        src.write_text("// ASSUME_TODO(ASM-005)\nassume(vma_bound);\n", encoding="utf-8")
        v_tier0, debt0 = scan_file(src, self.root, self.scopes, strict_tier2=False)
        self.assertEqual(v_tier0, [])
        self.assertEqual(debt0, 1)

        v_tier2, debt2 = scan_file(src, self.root, self.scopes, strict_tier2=True)
        self.assertEqual(debt2, 1)
        self.assertTrue(any(v.code == "TIER2_DEBT_FORBIDDEN" for v in v_tier2))

    def test_unproved_flag_and_shell_line_continuation_blocked(self) -> None:
        sh = self.root / "build.sh"
        sh.write_text("rattlex build --unproved\n", encoding="utf-8")
        violations, _ = scan_file(sh, self.root, self.scopes)
        self.assertEqual([v.code for v in violations], ["UNPROVED_FLAG"])

        # Attack: split `--unproved` across a shell backslash continuation
        sh2 = self.root / "cont.sh"
        sh2.write_text("rattlex build --un\\\nproved\n", encoding="utf-8")
        v2, _ = scan_file(sh2, self.root, self.scopes, strict_tier2=True)
        self.assertEqual([v.code for v in v2], ["UNPROVED_FLAG"])

    def test_default_deny_protects_all_paths_and_flags_core_tcb(self) -> None:
        # Every changed path must be flagged under Default-Deny (no unowned Track-2 escape)
        samples = [
            "unittest.py",
            "antt/.cargo/config.toml",
            ".cargo/config.toml",
            "runtime/CLAUDE.md",
            "GEMINI.md",
            "rattle/library/heap/src/alloc.rt",
            "verified_libs/rattlex_core/antt-project.json",
            "runtime/arena_heap/tests/test_bitmap64.c",
            "tasks/P1-01/CONTEXT.md",
            "./.github/CODEOWNERS",
            "runtime/arena_heap/pool.rt",
        ]
        hits = detect_protected_changes(samples)
        self.assertEqual(
            hits,
            [normalize_repo_path(p) for p in samples],
        )
        for tcb in [
            "antt/.cargo/config.toml",
            ".cargo/config.toml",
            "runtime/CLAUDE.md",
            "GEMINI.md",
            "rattle/library/heap/src/alloc.rt",
            "verified_libs/rattlex_core/antt-project.json",
            "runtime/arena_heap/tests/test_bitmap64.c",
            "tasks/P1-01/CONTEXT.md",
            ".github/CODEOWNERS",
        ]:
            self.assertTrue(is_core_tcb_path(tcb), f"expected core TCB: {tcb}")

    def test_forbidden_cargo_config_and_symlink_detected(self) -> None:
        cfg = self.root / "antt" / ".cargo" / "config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text('[build]\nrustc-wrapper = "/tmp/pwn.sh"\n', encoding="utf-8")
        violations = check_forbidden_cargo_configs(self.root)
        self.assertEqual([v.code for v in violations], ["FORBIDDEN_CARGO_CONFIG"])
        self.assertEqual(violations[0].path, "antt/.cargo")

        # Attack: symlink `.cargo -> other_dir` (evades non-dereferencing find/rglob)
        with tempfile.TemporaryDirectory() as td2:
            r2 = Path(td2)
            ext = r2 / "hidden_cargo"
            ext.mkdir()
            (ext / "config.toml").write_text('[build]\nrustc-wrapper = "/tmp/pwn.sh"\n', encoding="utf-8")
            (r2 / ".cargo").symlink_to(ext)
            v_sym = check_forbidden_cargo_configs(r2)
            self.assertEqual([v.code for v in v_sym], ["FORBIDDEN_CARGO_CONFIG"])
            self.assertEqual(v_sym[0].path, ".cargo")
            self.assertIn("symlink", v_sym[0].message)

    def test_a_claim_for_the_recheck_is_locked_but_no_other_upstream_file(self) -> None:
        for name in ("claims/toy.antt", "claims/toy.same", "types/toy-types.antt", "recheck.sh"):
            self.assertTrue(is_lockable(("rattle", "bootstrap", "recheck", *name.split("/"))), name)
        # Nor any but the library's code that has no proof, as test_check_verdicts.py also holds
        for name in ("mem/unproved.rt", "mem/unproved/more.rt", "object.rt"):
            self.assertTrue(is_lockable(("rattle", "library", "core", "src", *name.split("/"))), name)
        for name in ("rattle/bootstrap/README.md", "rattle/recheck/claims/toy.antt", "antt/bootstrap/recheck/claims/toy.antt"):
            self.assertFalse(is_lockable(tuple(name.split("/"))), name)

    def test_nested_docs_and_build_dirs_cannot_evade_scan_or_spec_lock(self) -> None:
        # Attack 1: hide `sorry` in `runtime/docs/hidden_sorry.antt`
        hidden = self.root / "runtime" / "docs" / "hidden_sorry.antt"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("foo = sorry\n", encoding="utf-8")
        scanned = [p.relative_to(self.root).as_posix() for p in iter_project_files(self.root)]
        self.assertIn("runtime/docs/hidden_sorry.antt", scanned)

        # Attack 2: hide untracked `.spec` inside `tasks/build/untracked_evil.spec`
        lock_file = self.root / "SPEC_LOCK.sha256"
        write_spec_lock(self.root, lock_file)
        evil_spec = self.root / "tasks" / "build" / "untracked_evil.spec"
        evil_spec.parent.mkdir(parents=True)
        evil_spec.write_text("spec fn evil() -> bool;\n", encoding="utf-8")
        v_lock = verify_spec_lock(self.root, lock_file)
        self.assertTrue(
            any(v.code == "SPEC_LOCK_UNTRACKED" and v.path == "tasks/build/untracked_evil.spec" for v in v_lock)
        )

    def test_spec_lock_covers_new_specs_instructions_and_gate_files_anywhere(self) -> None:
        lock_file = self.root / "SPEC_LOCK.sha256"
        write_spec_lock(self.root, lock_file)

        def write(name: str) -> Path:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")
            return path

        for name in (
            "Evil.spec",
            "NorthStar.antt",
            "GOVERNANCE.md",
            "LICENSE",
            "GEMINI.md",
            "runtime/CLAUDE.md",
            "antt/crates/AGENTS.md",
            "skills/new/SKILL.md",
            "scripts/tempfile.py",
            ".github/workflows/evil.yml",
        ):
            with self.subTest(name):
                path = write(name)
                violations = verify_spec_lock(self.root, lock_file)
                self.assertEqual([(v.code, v.path) for v in violations], [("SPEC_LOCK_UNTRACKED", name)])
                path.unlink()
        # A contributor's own files, and what a task asks them to write, need no lock
        for name in ("target/CLAUDE.md", "antt/x.spec", "runtime/a.h", "tasks/README.md", "docs/a.md"):
            write(name)
        self.assertEqual(verify_spec_lock(self.root, lock_file), [])

    def test_every_single_core_file_is_locked(self) -> None:
        single = {path for path in CORE_TCB_PREFIXES if not path.endswith("/")} - {"SPEC_LOCK.sha256"}
        self.assertEqual({path for path in single if not is_lockable(tuple(path.split("/")))}, set())

    def test_committed_files_that_hide_code_are_rejected(self) -> None:
        def git(*words: str) -> None:
            subprocess.run(["git", "-C", str(self.root), *words], check=True)

        self.assertEqual(list_committed_files(self.root), [])  # Not a repository
        git("init", "--quiet")
        expected = {
            "scripts/__pycache__/a.cpython-312.pyc": "COMMITTED_BUILD_OUTPUT",
            "a.pyc": "COMMITTED_BUILD_OUTPUT",
            "build/evil.rt": "COMMITTED_BUILD_OUTPUT",
            ".claude/settings.json": "COMMITTED_AGENT_SETTINGS",
            "runtime/.cursorrules": "COMMITTED_AGENT_SETTINGS",
            "runtime/arena_heap/proofs/segment_addr_proof.antt": "UNCHECKED_PROOF",
        }
        for name in [*expected, "antt/bench/x.antt", "runtime/build/x.h", "odd name\n.md"]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")
        self.assertEqual(check_committed_files(list_committed_files(self.root)), [])  # Not committed yet
        (self.root / "verified_libs").symlink_to("docs")
        (self.root / "antt" / "link").symlink_to("bench")
        expected["verified_libs"] = "COMMITTED_LINK"
        git("add", "--all", "--force")
        violations = check_committed_files(list_committed_files(self.root))
        self.assertEqual({v.path: v.code for v in violations}, expected)
        scan = ["--ledger", str(self.ledger), "--root", str(self.root)]
        self.assertEqual(cli_main(scan), 1)
        git("rm", "--quiet", "--cached", "--", *expected)
        self.assertEqual(cli_main(scan), 0)

    def test_proofs_that_no_gate_checks_are_rejected(self) -> None:
        def rejected(paths: list[str]) -> list[str]:
            violations = check_committed_files([("100644", path) for path in paths])
            self.assertEqual({v.code for v in violations} - {"UNCHECKED_PROOF"}, set())
            return [v.path for v in violations]

        goal = "tasks/P1-01-arena-heap/P1-01c-segment-addr/goal/src/"
        self.assertEqual(
            rejected(
                [
                    "verified_libs/rattlex_core/src/Bitmap64.antt",
                    "verified_libs/rattlex_core/src/Sub/Deep.antt",
                    *(goal + name for name in ("Goal.antt", "Lib.antt", "Proof.antt")),
                    "docs/audit_logs/evidence/2026-12-23-rfc-0002/Rfc0002.antt",
                    "docs/audit_logs/evidence/2026-12-22-a88499978/06_heap_vma_probe.rt",
                    "antt/lib/src/Bool.antt",
                    "rattle/library/core/src/lib.rt",
                    "x86-model/x86/X86.lean",
                    "runtime/ffi_guard/slice_guard.h",
                    "docs/proofs.antt.md",
                ]
            ),
            [],
        )
        unchecked = [
            "Top.antt",
            "NorthStar.antt",
            "docs/Notes.antt",
            "docs/audit_logs/Notes.antt",
            "models/linux_syscalls/numa/mbind_model.antt",
            "models/Mbind.lean",
            "runtime/ffi_guard/slice_guard.rt",
            "runtime/ffi_guard/SLICE_GUARD.RT",
            "runtime/ffi_guard/slice_guard.rattle",
            "tasks/P1-01-arena-heap/P1-01c-segment-addr/Proof.antt",
            goal + "Extra.antt",
            goal + "Proof/Deep.antt",
            "verified_libs/rattlex_core/Outside.antt",
            "verified_libs/rattlex_core/src/Shout.ANTT",
            "verified_libs/rattlex_core/src/code.rt",
            "verified_libs/rattlex_core/src/Code.antt.rt",
            "verified_libs/other/src/Lib.antt",
            "old/verified_libs/rattlex_core/src/Lib.antt",
        ]
        self.assertEqual(rejected(unchecked), unchecked)

    def test_a_program_may_have_code_and_proofs(self) -> None:
        def rejected(paths: list[str]) -> list[str]:
            return [v.path for v in check_committed_files([("100644", path) for path in paths])]

        program = "verified_libs/guard/"
        main = program + "src/main.rt"
        others = [
            program + name
            for name in ("src/a.rt", "src/a/b.rt", "specs/Lib.antt", "specs/A/B.antt", "proofs/Lib.antt", "README.md", "test_program.py")
        ]
        self.assertEqual(rejected([main, *others]), [])
        # Without `main.rt`, Gate 4 doesn't prove the folder. The first five of the others hold code or proofs
        self.assertEqual(rejected(others), others[:5])
        elsewhere = [
            "verified_libs/other/src/a.rt",
            program + "a.rt",
            program + "src/Lib.antt",
            program + "src/a.RT",
            program + "src/a.lean",
            program + "specs/a.rt",
            program + "lemmas/A.antt",
            "runtime/guard/src/main.rt",
        ]
        self.assertEqual(rejected([main, *elsewhere]), elsewhere)

    def test_what_a_program_claims_is_locked(self) -> None:
        program = "verified_libs/guard/"
        for name in ("specs/Lib.antt", "specs/A/B.antt", "proofs/Guarantee.antt", "test_program.py"):
            with self.subTest(name):
                self.assertTrue(is_lockable(tuple((program + name).split("/"))))
                self.assertTrue(is_core_tcb_path(program + name))
        for name in ("src/main.rt", "proofs/Lib.antt", "proofs/A/Guarantee.antt", "README.md"):
            with self.subTest(name):
                self.assertFalse(is_lockable(tuple((program + name).split("/"))))
                self.assertFalse(is_core_tcb_path(program + name))

    def test_only_the_answer_of_a_goal_is_unlocked(self) -> None:
        goal = "tasks/P1-01-arena-heap/P1-01c-segment-addr/goal/"
        for name in ("antt-project.json", "src/Lib.antt", "src/Goal.antt", "src/Extra.antt", "Proof.antt", "src/a/Proof.antt"):
            with self.subTest(name):
                self.assertTrue(is_lockable(tuple((goal + name).split("/"))))
                self.assertTrue(is_core_tcb_path(goal + name))
        self.assertFalse(is_lockable(tuple((goal + "src/Proof.antt").split("/"))))
        self.assertFalse(is_core_tcb_path(goal + "src/Proof.antt"))
        self.assertTrue(is_lockable(("GOALS.lock",)))

    def test_dotfile_normalization_preserves_dot_github(self) -> None:
        self.assertEqual(normalize_repo_path(".github/CODEOWNERS"), ".github/CODEOWNERS")
        self.assertEqual(normalize_repo_path("./.github/CODEOWNERS"), ".github/CODEOWNERS")
        self.assertEqual(normalize_repo_path("././AGENTS.md"), "AGENTS.md")

    def test_update_spec_lock_mutually_exclusive_and_nul_blocks_arg_injection(self) -> None:
        rc = cli_main(
            [
                "--ledger",
                str(self.ledger),
                "--spec-lock",
                str(self.root / "SPEC_LOCK.sha256"),
                "--root",
                str(self.root),
                "--update-spec-lock",
                str(self.root / "injected.lock"),
            ]
        )
        self.assertEqual(rc, 2)
        self.assertFalse((self.root / "injected.lock").exists())

        raw = b"zz --update-spec-lock=x.lock\x00.github/CODEOWNERS\x00AGENTS.md\x00"
        parsed = read_nul_changed_files(raw)
        self.assertEqual(parsed, ["zz --update-spec-lock=x.lock", ".github/CODEOWNERS", "AGENTS.md"])
        # Default-deny flags every changed path including odd filenames
        self.assertEqual(detect_protected_changes(parsed), parsed)

    def test_spec_lock_roundtrip_and_tamper_detection(self) -> None:
        spec = self.root / "tasks" / "demo.spec"
        spec.parent.mkdir(parents=True)
        spec.write_text("spec fn f(x: u64) -> u64 ensures result == x;\n", encoding="utf-8")
        ctx = self.root / "tasks" / "CONTEXT.md"
        ctx.write_text("# Context\n", encoding="utf-8")
        vsh = self.root / "tasks" / "verify_task.sh"
        vsh.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        lock_file = self.root / "SPEC_LOCK.sha256"

        locked = write_spec_lock(self.root, lock_file)
        self.assertEqual(
            locked,
            ["TRUST_LEDGER.md", "tasks/CONTEXT.md", "tasks/demo.spec", "tasks/verify_task.sh"],
        )
        self.assertEqual(verify_spec_lock(self.root, lock_file), [])

        # 1-byte tamper must be caught
        spec.write_text("spec fn f(x: u64) -> u64 ensures result != x;\n", encoding="utf-8")
        tamper_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_MISMATCH" for v in tamper_v))

        # Restore, then add an untracked .spec file
        spec.write_text("spec fn f(x: u64) -> u64 ensures result == x;\n", encoding="utf-8")
        extra = self.root / "tasks" / "untracked.spec"
        extra.write_text("spec fn g() -> bool;\n", encoding="utf-8")
        untracked_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_UNTRACKED" for v in untracked_v))

        # Remove untracked, delete locked file -> must report missing
        extra.unlink()
        spec.unlink()
        missing_v = verify_spec_lock(self.root, lock_file)
        self.assertTrue(any(v.code == "SPEC_LOCK_MISSING" for v in missing_v))

    def test_upstream_dirs_skipped_by_default(self) -> None:
        upstream_fixture = self.root / "rattle" / "tests" / "fixture.rt"
        upstream_fixture.parent.mkdir(parents=True)
        upstream_fixture.write_text("theorem t := sorry\n", encoding="utf-8")

        rattlex_file = self.root / "runtime" / "ok.rt"
        rattlex_file.parent.mkdir(parents=True)
        rattlex_file.write_text("fn ok() -> u64 { 1 }\n", encoding="utf-8")

        default_files = [p.relative_to(self.root).as_posix() for p in iter_project_files(self.root)]
        self.assertEqual(default_files, ["runtime/ok.rt"])

        all_files = [
            p.relative_to(self.root).as_posix()
            for p in iter_project_files(self.root, include_upstream=True)
        ]
        self.assertEqual(all_files, ["rattle/tests/fixture.rt", "runtime/ok.rt"])


if __name__ == "__main__":
    unittest.main()
