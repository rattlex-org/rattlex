#!/usr/bin/env python3
"""
Gate 4: prove RattleX's own `.rt` programs down to machine code.

A program is a folder of `verified_libs/` with a `src/main.rt`, and `specs/` and `proofs/` beside it.
Its proofs may cite `verified_libs/rattlex_core`, which Gate 2 checks on its own. This script:

1. Takes the compiler that RattleX bootstrapped, from its release, and checks its hash.
2. Has it prove the standard library, from the sources in `rattle/library/`. Its theorems leave out a few
   modules, and this script refuses any that it doesn't list. A program that needs one at run time gets no verdict.
3. Has it prove each program and compile the proved code, which is its `verdict` step. No step gets an
   `--axiom` or `--unproved`, so the compiler refuses a proof with a hole, an axiom or foreign code.
4. Runs each program's own test, `test_program.py`, on the executable that came out. This comes after all
   the proofs, since a test may also run code that no proof covers.

The steps and their options are those of `rattle/bazel/proofs.bzl`. The first run takes about 20
minutes on two processors, and up to 6 GiB of memory. With `--work DIR` the library's proofs stay in that
folder, for later runs on the same machine. CI starts from nothing each time.

The kernel here is the compiler's own. With `--caches DIR`, the checked proofs stay in that folder, and
recheck_verdicts.py checks them again with both of AnTT's kernels and without the compiler.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # `python3 -I` leaves it out
from check_contract_patterns import (  # noqa: E402
    check_program as check_program_patterns,
    check_repository as check_repository_patterns,
)

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = Path("verified_libs")
CORE = "rattlex_core"  # The only library that programs add to Rattle's own

# RattleX's own bootstrap of commit 682e71a06 (cold === incremental). RFC-0008 records this replacement.
COMPILER_URL = (
    "https://github.com/rattlex-org/rattlex/releases/download/"
    "bootstrap-682e71a06/rattlex-bootstrap-cold-682e71a06.tar.gz"
)
COMPILER_MEMBER = "build/rattle"
COMPILER_SHA256 = "7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625"

LIBRARY = Path("rattle") / "library"
LIBRARY_BELOW_PROGRAMS = "std"
# The modules that the library's theorems leave out, by crate, each with its file. Other proofs may still rest on what
# these say, so SPEC_LOCK locks the files (`is_unproved_code` in check_assumptions.py).
UNPROVED_MODULES = {
    "alloc": {
        "alloc-unproved": "alloc/unproved.rt",
        "object-unproved": "object/unproved.rt",
        "vec-unproved": "vec/unproved.rt",
    },
    "core": {
        "any-outline-unproved": "any/outline.rt",
        "mem-unproved": "mem/unproved.rt",
        "object-unproved": "object.rt",
        "slice-disjoint-unproved": "slice/disjoint/unproved.rt",
    },
    "std": {
        "error-unproved": "error/unproved.rt",
        "object-unproved": "object/unproved.rt",
        "rc-object-counts-unproved": "rc/object/counts/unproved.rt",
        "string-unproved": "string/unproved.rt",
        "sync-arc-object-counts-unproved": "sync/arc/object/counts/unproved.rt",
    },
}
# Each line of the library's code with the word `extern`. A crate's theorem only assumes the contracts of an `extern`
# block. SPEC_LOCK locks the file with the one block, whose functions each program defines. The others are comments.
EXTERN_LINES = {
    "core/src/ffi.rt": [
        '//! Types for `extern "C"` and `extern "Rust"`.',
        '/// What a type of an `extern "Rust"` block holds. Only foreign code can make one or free it.',
    ],
    "core/src/ffi/function.rt": [
        '/// `extern "C" fn(A) -> R` means `ExternFn<fn(A) -> R>`. It holds the address of code, and owns no bytes.'
    ],
    "core/src/ptr/functions.rt": [
        "/// A function pointer that isn't `extern`, whatever its parameters and the lifetimes that it binds. A function's"
    ],
    "global/src/lib.rt": ['unsafe extern "Rattle" {'],
}
MOST_THREADS = 4  # Each one takes more memory, and with these the library fits in 8 GiB
CACHED_STEPS = ("contracts", "theorem")  # Those that leave what antt checked for a crate of the library
MALLOC_TUNING = "glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000"


class Refused(Exception):
    pass


def link_or_copy(source: str, target: str) -> None:
    try:
        os.link(source, target)
    except OSError:  # They may be on two file systems
        shutil.copyfile(source, target)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def check_compiler(path: Path) -> Path:
    if not path.is_file():
        raise Refused(f"there is no compiler at {path}")
    if (found := sha256_of(path)) != COMPILER_SHA256:
        raise Refused(f"{path} isn't the bootstrapped compiler: its SHA-256 is {found}")
    return path


def download_compiler(folder: Path) -> Path:
    """Take the compiler out of the release's archive, and nothing else."""
    path = folder / "rattle"
    if not path.is_file() or sha256_of(path) != COMPILER_SHA256:  # An earlier download may have been cut off
        archive = folder / "compiler.tar.gz"
        print(f"Downloading {COMPILER_URL}", flush=True)
        with urllib.request.urlopen(COMPILER_URL, timeout=120) as reply, archive.open("wb") as file:
            shutil.copyfileobj(reply, file)
        with tarfile.open(archive) as members:
            member = members.extractfile(COMPILER_MEMBER)
            if member is None:
                raise Refused(f"{COMPILER_MEMBER} isn't a file in the release's archive")
            path.write_bytes(member.read())
        archive.unlink()
        path.chmod(0o755)
    return check_compiler(path)


def list_of(text: str, name: str) -> List[str]:
    """A list of strings in a rule of a BUILD.bazel."""
    found = re.search(rf"^    {name} = \[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    return re.findall(r'"([^"]*)"', found[1]) if found else []


def antt_files(folder: Path) -> List[Tuple[str, Path]]:
    """The files of specs/ or proofs/, each with its path from there."""
    return sorted((path.relative_to(folder).as_posix(), path) for path in folder.rglob("*.antt"))


def check_unproved_code(library: Path) -> None:
    """Refuse a library whose theorems would cover less than UNPROVED_MODULES and EXTERN_LINES say."""
    rules = sorted(library.glob("*/BUILD.bazel"))
    if not rules:
        raise Refused(f"there is no {library}/*/BUILD.bazel")
    if missing := [name for name in EXTERN_LINES if not (library / name).is_file()]:
        raise Refused(f"{missing[0]} is gone. See EXTERN_LINES")
    for rule in rules:
        crate = rule.parent.name
        found, listed = list_of(rule.read_text(encoding="utf-8"), "unproved"), list(UNPROVED_MODULES.get(crate, {}))
        if sorted(found) != listed:
            changed = ", ".join(sorted(set(found) ^ set(listed))) or "one of them twice"
            raise Refused(f"the modules that `{crate}` leaves unproved have changed: {changed}. See UNPROVED_MODULES")
        for path in sorted((rule.parent / "src").rglob("*")):
            if path.is_dir():
                if path.is_symlink():
                    raise Refused(f"{path} is a link to a folder, which this doesn't read")
                continue
            name = path.relative_to(library).as_posix()
            lines = [line for line in path.read_bytes().split(b"\n") if re.search(rb"\bextern\b", line)]
            if lines != [line.encode() for line in EXTERN_LINES.get(name, [])]:
                raise Refused(f"the lines of {name} with the word `extern` have changed. See EXTERN_LINES")


class Prover:
    """Runs the compiler's steps in `rattle/`, with their outputs in a folder."""

    def __init__(self, root: Path, compiler: Path, out: Path, keep_caches: bool = False) -> None:
        self.root = root
        self.rattle, self.compiler, self.out = root / "rattle", compiler, out
        self.core = root / PROGRAMS / CORE
        self.threads = str(min(MOST_THREADS, os.cpu_count() or 1))
        self.crates: List[str] = []  # Those of the library, each after those that it needs
        self.keep_caches = keep_caches
        out.mkdir(parents=True, exist_ok=True)

    def shell(self, command: str, *words: str) -> str:
        return subprocess.run(
            ["bash", "-euo", "pipefail", "-c", command, "-", *words],
            cwd=self.rattle, check=True, stdout=subprocess.PIPE, encoding="utf-8",
        ).stdout  # fmt: skip

    def step(self, step: str, crate: str, output: Path, *options: object) -> None:
        """Run a step. What it leaves out of `output` can't be mistaken for a result later."""
        # antt trusts the cache beside a step's output, so each step starts with none
        cache = output.with_name(output.name + ".cache")
        shutil.rmtree(cache, ignore_errors=True)
        start = time.monotonic()
        done = subprocess.run(
            [str(self.compiler), step, "--crate-name", crate, "--output", str(output), *map(str, options)],
            cwd=self.rattle,
            env={"PATH": os.environ["PATH"], "LC_ALL": "C", "GLIBC_TUNABLES": MALLOC_TUNING},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        )
        if not self.keep_caches or done.returncode != 0:
            shutil.rmtree(cache, ignore_errors=True)
        if done.returncode != 0:
            shutil.rmtree(output, ignore_errors=True) if output.is_dir() else output.unlink(missing_ok=True)
            how = "" if done.returncode == 1 else f" with status {done.returncode}, so the compiler crashed or was killed"
            raise Refused(f"the `{step}` step of `{crate}` failed{how}:\n{done.stdout.rstrip()}")
        if (seconds := time.monotonic() - start) >= 10:
            print(f"  {crate}: {step} took {seconds:.0f} s", flush=True)

    def step_once(self, step: str, crate: str, output: Path, *options: object) -> None:
        """Run a step of which `--work` keeps the output, unless an earlier run finished it."""
        finished = output.with_name(output.name + ".finished")
        lacks_cache = self.keep_caches and step in CACHED_STEPS and not output.with_name(output.name + ".cache").is_dir()
        if not finished.exists() or lacks_cache:
            finished.unlink(missing_ok=True)  # Do not leave a stale marker if an interrupted re-run leaves a partial cache
            shutil.rmtree(output, ignore_errors=True)  # What a run left that was stopped, if it is a folder
            self.step(step, crate, output, *options)
            finished.touch()

    # ---- The logic ----

    def logic_words(self, name: str, folders: Dict[str, Path]) -> List[object]:
        """The options that name the logic's libraries, and list their hashes."""
        hashes = self.out / f"{name}.hashes"
        lines = [
            self.shell('bash bazel/hash_library.sh "$@"', library, f"{folder}/src",
                       *[path for path, _ in antt_files(self.rattle / folder / "src")])
            for library, folder in folders.items()
        ]  # fmt: skip
        hashes.write_text("".join(lines), encoding="utf-8")
        words: List[object] = ["--logic-hashes", hashes]
        for library, folder in folders.items():
            words += ["--logic", f"{library}={folder}/src"]
        return words

    def check_logic(self) -> None:
        """Check Rattle's logic, and then rattlex_core on top of it."""
        self.shell("source bootstrap/steps.sh; rm -rf build/call-table; write_call_table build/call-table/src")
        text = (self.rattle / "bazel" / "BUILD.bazel").read_text(encoding="utf-8")
        places = {"antt:std": "antt/lib", "antt:native": "antt/lib/native", "antt:reals": "antt/lib/reals",
                  "antt:text": "antt/lib/native-text", "logic/linux/table": "build/call-table"}  # fmt: skip
        folders: Dict[str, Path] = {}
        for rule in ("compiler_logic", "stated_logic", "logic", "linux_logic"):
            body = re.search(rf'^logic\(\n    name = "{rule}",(.*?)^\)', text, re.MULTILINE | re.DOTALL)
            found = re.findall(r'"//([^"]+)": "(\w+)"', body[1]) if body else []
            if not found:
                raise Refused(f"bazel/BUILD.bazel no longer lists the libraries of `{rule}` in the way that this reads")
            for label, library in found:
                folders[library] = Path(places.get(label, label.replace("antt:", "antt/port/")))
        self.logic = self.logic_words("logic", folders)
        checked = self.out / "logic"
        self.step_once("logic", "logic", checked, *self.logic, "--threads", self.threads)
        self.logic += ["--checked-logic", checked]

        self.with_core = self.logic_words("with_core", folders | {CORE: Path("..") / PROGRAMS / CORE})
        ours = self.out / "with_core"
        shutil.rmtree(ours, ignore_errors=True)
        shutil.copytree(checked, ours)  # So that it checks only what is new, as Bazel's rule does
        self.step("logic", "logic", ours, *self.with_core, "--threads", self.threads)
        self.with_core += ["--checked-logic", ours]

    # ---- The library ----

    def interfaces(self, crates: List[str]) -> List[object]:
        words: List[object] = []
        for crate in crates:
            words += ["--interface", self.out / f"{crate}.interface"]
            words += ["--codegen-interface", self.out / f"{crate}.codegen-interface"]
        return words

    def contracts(self) -> List[object]:
        return [word for crate in self.crates for word in ("--contracts", self.out / f"{crate}.contracts")]

    def prove_library(self, crate: str) -> None:
        """Prove a crate of `rattle/library/`, after those that it needs."""
        if crate in self.crates:
            return
        folder = Path("library") / crate
        here = self.rattle / folder
        rule = (here / "BUILD.bazel").read_text(encoding="utf-8")
        depth = re.search(r"^    needs_type_depth = (\d+),$", rule, re.MULTILINE)
        if "rattle_library(" not in rule or "sliced = True" not in rule:
            raise Refused(f"{folder}/BUILD.bazel is no longer a rule that this reads")
        direct = [] if crate == "core" else ["core"] + [label.rpartition("/")[2] for label in list_of(rule, "deps")]
        for needed in direct:
            self.prove_library(needed)

        root, below = folder / "src" / "lib.rt", self.interfaces(direct)
        named = lambda files, start="": [w for name, path in files for w in ("--antt", f"{start}{name}={path}")]  # noqa: E731
        proofs = antt_files(here / "proofs")
        impls = [it for it in proofs if it[0] == "Impls.antt" or it[0].startswith("Impls/")]
        specs = named(antt_files(here / "specs")) + named(antt_files(here / "lemmas"), "Lemmas/")
        options = [*self.logic, *(["--max-type-depth", depth[1]] if depth else []), "--threads", self.threads]
        own = ["--library-crates", crate]
        everything = ["--library-crates", ",".join([*self.crates, crate])]
        unproved = [word for module in list_of(rule, "unproved") for word in ("--unproved-module", module)]

        def once(step: str, *words: object) -> None:
            self.step_once(step, crate, self.out / f"{crate}.{step}", *words, root)

        self.check_where_unproved_code_is(crate, *own, *below)
        contracts = self.contracts()
        once("interface", *own, *below)
        once("codegen-interface", *own, *below)
        once("contracts", *everything, *options, *below, *contracts, *specs, *named(impls, "../proofs/"), "--untracked")
        self.crates.append(crate)
        # A program that reaches an unproved module gets no verdict
        once("theorem", *own, *options, *below, *self.contracts(), *unproved, *named(proofs), "--sliced", "--untracked")
        # Until this step a theorem may rest on a false description of a static, in `proofs/Invariants.antt`
        typing = [*self.logic, "--threads", self.threads, *self.contracts(), "--sliced", self.out / f"{crate}.theorem"]
        self.step_once("typing", crate, self.out / f"{crate}.typing", *typing)

    def check_where_unproved_code_is(self, crate: str, *options: object) -> None:
        """Refuse a crate that doesn't take each of its unproved modules from the file that SPEC_LOCK locks."""
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "src"
            shutil.copytree(self.rattle / "library" / crate / "src", copy)  # It has the files that links lead to
            for module, name in UNPROVED_MODULES.get(crate, {}).items():
                file = copy / name
                text = file.read_bytes()
                file.write_text("this is no Rattle\n", encoding="utf-8")  # So the compiler complains if it reads this
                try:
                    self.step("interface", crate, Path(directory) / "interface", *options, copy / "lib.rt")
                except Refused as refusal:
                    if f"--> {file}:1:" in str(refusal):
                        file.write_bytes(text)
                        continue
                raise Refused(f"the compiler doesn't take `{module}` of `{crate}` from src/{name}, which SPEC_LOCK locks")

    # ---- The programs ----

    def check_that_sources_are_read(self, program: Path, crate: str) -> None:
        """Refuse a file in `src/` that the compiler never reads, since nothing would check it."""
        below = self.interfaces(["core", LIBRARY_BELOW_PROGRAMS])
        with tempfile.TemporaryDirectory() as directory:
            for path in sorted((program / "src").rglob("*")):
                name = path.relative_to(program / "src")
                if path.is_dir() or name == Path("main.rt"):
                    continue
                copy = Path(directory) / "src"
                shutil.rmtree(copy, ignore_errors=True)
                shutil.copytree(program / "src", copy)
                (copy / name).unlink()
                try:
                    self.step("interface", crate, Path(directory) / "interface", *below, copy / "main.rt")
                except Refused:
                    continue
                raise Refused(f"the compiler doesn't read src/{name}, so nothing checks that file: add its `mod` line")

    def prove_program(self, program: Path) -> Path:
        """Prove a program down to machine code. Return the executable."""
        # SPEC_LOCK locks these. `main` could otherwise claim nothing, and still get its verdict
        for claim in ("specs/Lib.antt", "proofs/Guarantee.antt"):
            if not (program / claim).is_file():
                raise Refused(f"{program.name} has no {claim}, which says what `main` claims")
        if findings := check_program_patterns(program, self.root):
            details = "\n".join(f"  {finding.format()}" for finding in findings)
            raise Refused(f"{program.name} has misleading KD-008 pattern binder(s):\n{details}")
        crate, main = program.name, program / "src" / "main.rt"
        theorem, verdict = self.out / f"{crate}.theorem", self.out / f"{crate}.verdict"
        for old in (theorem, verdict):
            old.unlink(missing_ok=True)
        self.check_that_sources_are_read(program, crate)
        options = [*self.with_core, "--threads", self.threads]
        clauses = [word for name, path in antt_files(program / "specs") for word in ("--spec", f"{name}={path}")]
        proofs = [word for name, path in antt_files(program / "proofs") for word in ("--antt", f"{name}={path}")]
        below = [*self.interfaces(["core", LIBRARY_BELOW_PROGRAMS]), *self.contracts()]
        self.step("theorem", crate, theorem, *options, *below, *clauses, *proofs, "--untracked", main)
        self.step("verdict", crate, verdict, *options, *(self.out / f"{it}.theorem" for it in self.crates), theorem)
        return verdict

    def save_caches(self, program: str, folder: Path) -> None:
        """Leave what antt checked for a proved program in `folder`, with a list of its parts in their order."""
        names = ["with_core", *(f"{crate}.{step}.cache" for crate in self.crates for step in CACHED_STEPS)]
        names += [f"{program}.{step}.cache" for step in ("theorem", "verdict")]
        for name in names:
            if not (folder / name).exists():
                shutil.copytree(self.out / name, folder / name, copy_function=link_or_copy)  # 4 GB with the library
        (folder / f"{program}.order").write_text("".join(f"{name}\n" for name in names), encoding="utf-8")


def find_programs(root: Path) -> List[Path]:
    programs = [main.parents[1] for main in sorted((root / PROGRAMS).glob("*/src/main.rt"))]
    for program in programs:
        # Its files would replace the library's, which have the same names
        if program.name in ("logic", "with_core", CORE) or (root / LIBRARY / program.name).exists():
            raise Refused(f"{program.relative_to(root)} needs another name, since the library's proofs have this one")
    return programs


def folder_for_library(root: Path, work: Path) -> Path:
    """A folder of `work` for the library's proofs, named after all that they are made from."""
    listed = subprocess.run(
        ["git", "ls-files", "-s", "--", "rattle", "antt/lib", "antt/port", "x86-model"],
        cwd=root, check=True, stdout=subprocess.PIPE,
    ).stdout  # fmt: skip
    changed = subprocess.run(
        ["git", "status", "--porcelain", "--", "rattle", "antt/lib", "antt/port", "x86-model"],
        cwd=root, check=True, stdout=subprocess.PIPE, encoding="utf-8",
    ).stdout  # fmt: skip
    if changed.strip():
        raise Refused(f"commit or undo these changes first, or leave out `--work`:\n{changed.rstrip()}")
    made_from = listed + COMPILER_SHA256.encode() + Path(__file__).read_bytes()
    return work / hashlib.sha256(made_from).hexdigest()[:16]


def make_prover(root: Path, compiler: Path | None, work: Path, keep: bool, keep_caches: bool = False) -> Prover:
    """Get the compiler, and have it prove the library."""
    check_unproved_code(root / LIBRARY)
    work.mkdir(parents=True, exist_ok=True)
    checked = check_compiler(compiler.resolve()) if compiler else download_compiler(work)
    out = folder_for_library(root, work) if keep else work / "proofs"
    prover = Prover(root, checked, out, keep_caches)
    prover.check_logic()
    prover.prove_library(LIBRARY_BELOW_PROGRAMS)
    return prover


def test_program(program: Path, executable: Path) -> None:
    subprocess.run([sys.executable, "-I", str(program / "test_program.py"), str(executable)], check=True)


def main(argv: List[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Prove RattleX's own .rt programs down to machine code, as Gate 4 does.")
    parser.add_argument("--compiler", type=Path, help="the bootstrapped compiler, if you have it already")
    parser.add_argument("--work", type=Path, help="keep the library's proofs in this folder, for later runs")
    parser.add_argument("--caches", type=Path, help="leave the checked proofs in this new folder, for recheck_verdicts.py")
    args = parser.parse_args(argv)
    try:
        if args.caches:
            args.caches.mkdir(parents=True)  # What an earlier run left there could be of other proofs
        programs = find_programs(root)
        if not programs:
            raise Refused(f"there is no {PROGRAMS}/*/src/main.rt, so nothing was checked")
        if findings := check_repository_patterns(root):
            details = "\n".join(f"  {finding.format()}" for finding in findings)
            raise Refused(f"misleading KD-008 pattern binder(s) refused before proving:\n{details}")
        with tempfile.TemporaryDirectory() as directory:
            work = args.work.resolve() if args.work else Path(directory)
            prover = make_prover(root, args.compiler, work, args.work is not None, args.caches is not None)
            print(f"[PASS] The standard library's theorems are proved: {', '.join(prover.crates)}", flush=True)
            left_out = sum(len(UNPROVED_MODULES.get(crate, [])) for crate in prover.crates)
            print(f"  They leave out {left_out} modules, and a program that needs one at run time gets no verdict", flush=True)
            executables = []
            for program in programs:
                executables.append(prover.prove_program(program))
                print(f"[PASS] {program.name} has a verdict: SHA-256 {sha256_of(executables[-1])}", flush=True)
                if args.caches:
                    prover.save_caches(program.name, args.caches)
            for program, executable in zip(programs, executables):
                test_program(program, executable)
    except (Refused, OSError, ValueError, LookupError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"[FAIL] {error}", file=sys.stderr)
        return 1
    print(f"[PASS] {len(programs)} program(s) proved down to machine code.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
