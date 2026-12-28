# Upstream Verification & Soundness Baseline (`U0-01`)

> **Snapshot audited**: `rattlex-org/rattlex` at `ee53bdf7a` (forked from `anthropics/rattle` `3237c149`, after RattleX PRs `#15`, `#28`, and `#29`).
> **Date**: 2026-12-25
> **Blueprint / Issue**: `U0-01` ([Issue #12](https://github.com/rattlex-org/rattlex/issues/12)), cross-referenced in [`TRUST_LEDGER.md`](../TRUST_LEDGER.md) and [`BLUEPRINT.md`](../BLUEPRINT.md).

This report establishes a machine-counted baseline of what is verified versus unverified, assumed, or excluded across the inherited upstream trees (`rattle/`, `antt/`, and `x86-model/`). Every number below was generated directly from the repository tree (reproduction commands in Section 6).

---

## 1. Executive Summary

| Tree | Key Measured Facts | Practical Impact on RattleX |
| :--- | :--- | :--- |
| **`rattle/`** | **523** Bazel `proved = False` targets (**515** test/example/harness + **8** non-test tools/utilities); **12** `unproved` modules across `core`/`alloc`/`std` (`0` in `access`, `arena`, `bump`, `global`, `heap`, `os`); **1** conditional compiler verdict (`//compiler/cli/rattle`: MIR-only, **141** AnTT facade axioms) | `rattle verdict` and Gate 4 reject any program that reaches an `unproved` module or foreign function. `build/rattle` is built with `--unproved`, so Gate 4 alone trusts it; **`Gate 4 Recheck` (`#29`) removes `build/rattle` from the TCB** for verified programs (`slice_guard` is now `Tier 2`). |
| **`antt/`** | `kernels/judge`: **20,411** non-test Rust LOC; `kernels/proved`: **19,741** non-test Rust LOC (**2,205** unverified wrapper `src/` + **15,781** Aeneas-translated `kernel/src/` + **1,698** `unsafe` `store/src/` + **57** `wide/src/`); `antt-native`: **1,685** Rust LOC (`nat`, `string`, `char`, `list`); `soundness-record.md`: **6** open soundness classes + **62** open misreading rows | Gate 2 and Gate 4 Recheck run **both** kernels (`--kernel both`) with zero axioms; Gate 2 `check_notation.py` + `antt tokens` mitigates name/operator misreadings (`E269` logged in `known_fail/`). `antt-native` (`nat`, `char`, `string`) is an active TCB boundary and is now explicitly registered in `TRUST_LEDGER.md`. |
| **`x86-model/`** | **0** `sorry` and **0** `axiom` across all `.lean` and `.antt` files | Formally models `mbind`, `mmap`, `VPDPBUSD`, `BF16`, `FP16`, and `FP8`. However, `rattle/logic/linux/calls/src/Calls.antt:538` excludes `mbind`/`mlock*` from Rattle's Linux syscall whitelist, placing `P1-03` `.rt` wiring into `v0.2`. |

---

## 2. `rattle/`: `proved = False`, `unproved = [...]`, and `--unproved`

### 2.1 Bazel `proved = False` Inventory (`523` total)

| Subtree | `proved = False` Count | Breakdown |
| :--- | :---: | :--- |
| `rattle/compiler/` | 302 | 300 test & harness targets (`204` `printing_test`, `65` `rattle_test`, `13` `program_test`, `12` `rattle_binary` tests, `6` `rattle_library` tests, plus `test-harness`), and **2** non-test targets: `compiler/cli/listing:listing` and `compiler/backend/passes/prune/pass/selected` |
| `rattle/tests/` | 187 | Compiler/language integration and regression tests |
| `rattle/library/` | 22 | All 22 reside under `rattle/library/*/tests/`; **0** production `rattle_library` rules set `proved = False` |
| `rattle/tools/` | 11 | **5** non-test tool crates/CLIs (`format/cli`, `frames/{cli,hooks,records}`, `stack-depth`) + 6 test targets |
| `rattle/examples/` | 1 | Example target |

Among the 7 compiler CLI binaries (`rattle/compiler/cli/*/BUILD.bazel`), 6 are built with proofs enabled (`bootstrap`, `header`, `rattle`, `source-hash`, `sparse`, `verified`) and only `listing` has `proved = False`. As audited in [`2026-12-22-bootstrap-and-compiler-proofs.md`](./audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover):
- `//compiler/cli/rattle` has a **conditional verdict**: MIR only (no theorem covers the `build/rattle` executable), assuming **141 axioms** for the `extern` AnTT facade contracts (`rattle/compiler/antt/src/facade.rt`).
- `//compiler/cli/verified` (the compiler without the prover) has an **unconditional verdict**.

### 2.2 Standard Library `unproved = [...]` Modules (`12` production modules)

`rattle/library/*/BUILD.bazel` leaves 12 modules unproved across 3 crates (plus 1 test example module `futures` in `compiler/proving/proof-terms/tests/...`):

| Crate | `proved = False` | `unproved` Modules |
| :--- | :---: | :--- |
| `core` | 0 | `any-outline-unproved`, `mem-unproved`, `object-unproved`, `slice-disjoint-unproved` |
| `alloc` | 0 | `alloc-unproved`, `object-unproved`, `vec-unproved` |
| `std` | 0 | `error-unproved`, `object-unproved`, `rc-object-counts-unproved`, `string-unproved`, `sync-arc-object-counts-unproved` |
| `access`, `arena`, `bump`, `global`, `heap`, `os` | 0 | *(none)* |

Any `.rt` program that reaches one of these modules is rejected by `rattle verdict` (and verified as a live attack in `scripts/gate4_end_to_end.py`).

### 2.3 `--unproved` Code Paths and `extern` Boundaries

- **118** non-Markdown, non-comment lines containing `--unproved` or `--unproved-module` exist in `rattle/` (`108` in `.sh` scripts, `7` in `.rt` sources, `3` in `.bzl` rules — including CLI argument parsing, Bazel rule plumbing, test scripts, and bootstrap build scripts `rattle/bootstrap/steps.sh:141,236` and `rattle/bootstrap/recheck/listing.sh:24`; plus `8` in `.md` docs and `7` in code comments = `133` raw lines).
- Production `extern "..." {` blocks (non-test `.rt`/`.rs` files under `rattle/library/` and `rattle/compiler/`) appear in **1** library file (`rattle/library/global/src/lib.rt`, declaring `unsafe extern "Rattle"` allocator hooks) and **1** compiler file (`rattle/compiler/antt/src/facade.rt`, declaring `unsafe extern "Rust"` for the 141 AnTT facade functions). *(An earlier draft counted `3` and `27` by matching doc comments in `core/src/ffi*.rt` and compiler diagnostic strings; corrected in `v0.1.1`. Outside `library/` and `compiler/`, bootstrap image Rust sources under `rattle/bootstrap/image/` and `rattle/third_party/llvm-libc/bootstrap/image/memory.rs` also declare `extern "C"` blocks/functions.)*
- **Mitigation in RattleX**: `scripts/check_assumptions.py` strictly forbids `proved = False`, `unproved = [...]`, and `--unproved` anywhere outside upstream roots, and PR `#29` (`scripts/recheck_verdicts.py`) re-checks `.rt` proofs with both AnTT kernels on an isolated CI runner that never executes `build/rattle`.

---

## 3. `antt/`: Kernels, Native Extensions, Axioms, and Soundness Record

### 3.1 Dual-Kernel Source Footprint (Non-Test `.rs` LOC)

| Component | Files | Non-Test LOC | Verification & Audit Status |
| :--- | :---: | :---: | :--- |
| `antt/kernels/judge/` | 31 | 20,411 | Fast cubical kernel; unaudited (excludes `src/raw/tests.rs`, 195 LOC) |
| `antt/kernels/proved/src/` | 6 | 2,205 | Unverified outer wrapper (`books.rs`, `grammar.rs`, `lib.rs`, etc.); LEB128/count wraparound fixes landed in PRs `#15`, `#28`, and commit `8e458abaa` |
| `antt/kernels/proved/kernel/src/` | 56 | 15,781 | Aeneas-translated core rules; upstream Lean proof is **not** included in the public snapshot |
| `antt/kernels/proved/store/src/` | 6 | 1,698 | `unsafe` storage layer beneath `proved` (`#![forbid(unsafe_code)]` exempted per `antt/Cargo.toml`; excludes `store/src/{raw,life}/tests.rs`, 427 LOC) |
| `antt/kernels/proved/wide/src/` | 1 | 57 | Wide arithmetic support |
| **`antt/kernels/proved/` Subtotal** | **69** | **19,741** | Checked alongside `judge` via `--kernel both` in Gate 2 and Gate 4 Recheck |

### 3.2 Native Extensions (`antt/crates/antt-native/src/`, `1,685` LOC)

| File | LOC | Active Usage in RattleX |
| :--- | :---: | :--- |
| `nat.rs` | 1,002 | Enabled in Gate 2 (`rattlex_core`, pending goals), Gate 4, and Gate 4 Recheck |
| `string.rs` | 442 | Enabled in Gate 4 and Gate 4 Recheck (`recheck.sh --allow-native-ext nat,char,string`) |
| `char.rs` | 166 | Enabled in Gate 4 and Gate 4 Recheck |
| `lib.rs` | 47 | Registry wiring |
| `list.rs` | 28 | Unused in RattleX projects |

Bugs in native extensions (`N1`–`N3` in `antt/docs/soundness-record.md`) bypass kernel typing rules because both kernels delegate native evaluation to these routines; this boundary is now explicitly recorded in [`TRUST_LEDGER.md`](../TRUST_LEDGER.md).

### 3.3 Axiom Inventory & Soundness Record

- **Production `.antt` axioms (`5` files, `8` declarations)**: `Prim.Axiom.lem` and `Prim.Axiom.ac` in `antt/crates/antt-core/built-in/prim.core.antt`, `antt/crates/antt-elab/prelude/Axiom.antt`, and `antt/third_party/cubical/...`, plus `Choice.eps` in `antt/mathlib/`. None are permitted in RattleX proofs (Gate 2 and Gate 4 Recheck require `axioms: none`).
- **Lean translation overrides (`antt/mathlib/**/*.lean`)**: 16 files, 165 axioms (outside RattleX's build and verification pipeline).
- **Test fixtures**: 190 `.antt` test files (626 test axioms) in `antt/`, 1 test file (1 axiom) in `rattle/`.
- **Open soundness rows (`antt/docs/soundness-record.md`, post-PR `#28`)**:
  - **6** open soundness classes (`C116`, `C93`, `E280`, `E273`, `C104`, `C117`);
  - **62** open misreading rows (**19** concerning names/operators; **11** mitigated by Gate 2 `scripts/check_notation.py` + `antt tokens`, with `E269` reproduced and tracked in [`tests/soundness_regressions/known_fail/E269-antt-path-with-two-meanings.md`](../tests/soundness_regressions/known_fail/E269-antt-path-with-two-meanings.md)).

---

## 4. `x86-model/`: Proof Cleanliness & Linux Syscall Gaps

- **Zero `sorry` and zero `axiom`** across every `.lean` and `.antt` file in `x86-model/`.
- Existing upstream instruction/syscall models ready for RattleX reuse:
  - `X86User/Linux/Mm/Mlock` (`mbind`, `set_mempolicy`), `X86User/Linux/Mm/Mmap` (`mmap`),
  - `X86/Arith/{Fp8,Convert,Matrix}` (`FP8`, `BF16`, `FP16`, `VPDPBUSD`).
- **Identified Rattle runtime gap**: `rattle/logic/linux/calls/src/Calls.antt:538` explicitly leaves `Sysno.mbind` and `Sysno.mlock*` outside Rattle's permitted Linux syscall set; enabling `P1-03` `.rt` wiring therefore requires a coordinated logic/runtime change and compiler bootstrap (scheduled in `v0.2`).

---

## 5. Gaps Registered into `TRUST_LEDGER.md` and `P0-04`

1. Updated [`TRUST_LEDGER.md`](../TRUST_LEDGER.md) with accurate `antt/kernels/proved/` LOC breakdown (`19,741` non-test LOC across wrapper, Aeneas core, `unsafe` store, and `wide`, excluding `tests.rs`) and added a dedicated TCB row for **`antt/crates/antt-native/`** (`nat`, `char`, `string`).
2. Cross-linked this baseline into `U0-01` ([`BLUEPRINT.md`](../BLUEPRINT.md)) and [`Issue #11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04` tracking issue), where PRs `#15` (`#1446/#1451/#1452`) and `#28` (12 Open Rattle AnTT fixes + `E269` MRE) are logged.
3. Deferred intrusive compiler/heap rewrites (`P1-01` heap rewrite, `P1-02b` `.so` codegen pass, `P1-03` `mbind` whitelist change) to `v0.2` so `v0.1` closes cleanly on verified toolchain fixes, `U0-01`, and the first dual-kernel `Tier 2` program (`slice_guard`).

---

## 6. Reproduction Commands

```bash
# 1. Count non-test .rs LOC in antt/kernels/judge, antt/kernels/proved, and antt/crates/antt-native
python3 -c '
from pathlib import Path
for p in [
    "antt/kernels/judge",
    "antt/kernels/proved",
    "antt/kernels/proved/src",
    "antt/kernels/proved/kernel/src",
    "antt/kernels/proved/store/src",
    "antt/kernels/proved/wide/src",
    "antt/crates/antt-native/src",
]:
    files = [
        f for f in Path(p).rglob("*.rs")
        if "tests" not in f.parts and "target" not in f.parts and f.name != "tests.rs"
    ]
    print(f"{p:35s}: {len(files):3d} files, {sum(len(f.read_text().splitlines()) for f in files):6d} LOC")
'

# 2. Count Bazel proved = False and unproved = [...] in rattle/
grep -rn "proved = False" rattle/ --include="BUILD*" | wc -l
grep -rn "unproved = \[" rattle/ --include="BUILD*"

# 3. Verify zero sorry / axiom in x86-model/
python3 -c '
import re
from pathlib import Path
hits = [f"{p}:{i}" for p in Path("x86-model").rglob("*") if p.suffix in (".lean", ".antt")
        for i, l in enumerate(p.read_text(errors="ignore").splitlines(), 1)
        if not l.lstrip().startswith("--") and (re.search(r"\bsorry\b", l) or re.match(r"^\s*(?:pub\s+)?axiom\b", l))]
print("x86-model sorry/axiom hits:", len(hits))
'

# 4. Count --unproved / --unproved-module lines and production `extern "..." {` blocks in rattle/
python3 -c '
import re
from pathlib import Path
pat = re.compile(r"--unproved(?:-module)?\b")
raw, code, by_ext = 0, 0, {}
for p in sorted(Path("rattle").rglob("*")):
    if not p.is_file(): continue
    for line in p.read_text(errors="ignore").splitlines():
        if not pat.search(line): continue
        raw += 1
        if p.suffix == ".md" or line.lstrip().startswith(("#", "//", "--")): continue
        code += 1
        by_ext[p.suffix or p.name] = by_ext.get(p.suffix or p.name, 0) + 1
print(f"--unproved: raw={raw}, non_md_non_comment={code}, by_ext={by_ext}")
for root in ["rattle/library", "rattle/compiler"]:
    blocks = [
        str(p) for p in sorted(Path(root).rglob("*"))
        if p.is_file() and "tests" not in p.parts and p.suffix in (".rt", ".rs")
        and any(re.match(r"^\s*(?:pub\s+)?(?:unsafe\s+)?extern\s+\"[^\"]+\"\s*\{", l)
                for l in p.read_text(errors="ignore").splitlines())
    ]
    print(f"{root} extern blocks ({len(blocks)}): {blocks}")
'
```
