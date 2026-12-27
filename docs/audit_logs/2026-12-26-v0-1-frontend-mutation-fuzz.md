# Public Audit Log: `v0.1` Targeted `.rt` Frontend Differential & Mutation Fuzz Gate (`slice_guard`, 2026-12-26/27)

Per [`BLUEPRINT.md`](../../BLUEPRINT.md#三小版本发版前置硬检查项把上游审计压力平摊到每个小版本) Section 3 and [Issue `#13`](https://github.com/rattlex-org/rattlex/issues/13), every `v0.1`–`v0.3` release runs (1) a targeted `.rt` frontend differential and mutation check covering the `.rt` modules landed or modified in that release, and (2) an explicit batch closure of high-severity upstream defects before cutting the release tag.

> **Manual per-milestone execution**: [`scripts/fuzz_slice_guard_frontend.py`](../../scripts/fuzz_slice_guard_frontend.py) is run **manually** on the audit machine per release milestone and is **not** executed by GitHub Actions on every PR (PR CI runs `scripts/gate4_end_to_end.py`, which enforces `slice_guard` verification, the five `KD-007` reproducers, all 289 `rattle/tests/errors/`, and independent dual-kernel recheck).

## Coverage of All `.rt` Modules Landed or Modified in `v0.1`

`BLUEPRINT.md` Section 3 requires coverage of all `.rt` modules newly landed or modified in the release:

1. **Newly landed RattleX `.rt` program — [`verified_libs/slice_guard/`](../../verified_libs/slice_guard/)** (`src/main.rt`, `src/guard.rt`, `Tier 2`): covered directly by this harness (`scripts/fuzz_slice_guard_frontend.py`, including 200 mutated `slice_guard` programs + 500 random multi-function programs differentially tested against independent `rustc`, plus 206 frontend/contract/semantic/UB/`KD-007` mutations), as well as Gate 4 (6,000-case C oracle) and dual-kernel recheck.
2. **Upstream `.rt` modules modified in PR `#31`** (`rattle/compiler/antt/src/module.rt`, `rattle/compiler/resolve/src/resolver{,/stages}.rt`, `rattle/compiler/syntax/expand/src/{built_in,rules}.rt`, and `rattle/library/core/src/tuple.rt`): covered by the `bootstrap-af61b0992` single-shot validation (`307/307` `//compiler:proved` + `verdicts` proofs covering `core`, `resolve`, and `expansion`; `289/289` `rattle/tests/errors/` including `builtin_tail.rt`, `deref_move_dyn.rt`, and `tuple_default.rs`; `13/13` `//compiler/antt-facade/...` Rust test suites; `//tests/programs/cat`; bit-identical zero-seed cold === incremental bootstrap), Gate 4's `test_compiler_readings_reproducers` (`macro_tail.rt`, `deref_dyn.rt`, `tuple_default.rt`), and Gate 4 dual-kernel recheck of `core`/`std` (see [RFC-0006](../../rfcs/0006-new-compiler-for-gate-4.md) and [`2026-12-25-compiler-readings.md`](./2026-12-25-compiler-readings.md)).

## Environment & Reproduction

- **Rattle compiler**: [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) (`build/rattle` SHA-256 `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`, cold === incremental)
- **Independent Rust oracle**: `rustc 1.98.1 (48a229cea 2026-09-01)`
- **Harness**: [`scripts/fuzz_slice_guard_frontend.py`](../../scripts/fuzz_slice_guard_frontend.py)
- **Deterministic seed**: `20261226`
- **Commands**:
  ```bash
  # Fast harness self-test (~1s): verifies silent SIGSEGV / exit 139 / planted divergence detection
  python3 -I scripts/fuzz_slice_guard_frontend.py --self-test

  # Full v0.1 mutation + Rattle-vs-rustc differential run
  python3 -I scripts/fuzz_slice_guard_frontend.py \
    --work ~/.cache/rattlex-verdicts \
    --seed 20261226 \
    --sg-muts 200 \
    --rand-progs 500 \
    --clean-numeric 2000
  ```

## Results (`ALL PASS`, warm stdlib cache total `108.5s`)

| Phase | Scope & What It Actually Checks | Live Result | Duration |
| :--- | :--- | :--- | :---: |
| **Harness Self-Tests** | (1) Fake compilers terminating via silent `SIGSEGV` (`kill -SEGV $$`) and silent `exit 139` invoked directly through `run_theorem_for_program_dir` (same code path used by Phases 1B & 2, preserving real subprocess exit codes instead of hardcoding `1`); (2) Planted binary output divergence tested via `compare_two_binaries` | **`PASS`**: caught `killed by signal 11`, `unexpected exit status 139`, and `a=(rc=0, out=b'v=1\n') != b=(rc=0, out=b'v=2\n')` | `< 1s` |
| **Phase 1A: Code Frontend Crash/ICE Resilience** | **160 deterministic mutations** of `slice_guard/src/{main,guard}.rt` (30 lexer/invalid-UTF-8/truncation/deep-nesting, 30 parser/macro/attribute, 40 typeck/borrowck/MIR, 60 seeded random line/token mutations) via `rattle interface` and `rattle object --baseline` with real exit-code checks. Checks crash/ICE resilience plus explicit `must_refuse` enforcement on the 3 `KD-007` code attacks (`builtin_tail_macro`, `extern_deref_move_dyn`, `tuple_13_default`); semantic misread detection is covered by Phases 2 & 3 | **0 crashes, 0 panics/ICEs, 0 timeouts, 0 `must_refuse` escapes** (`127` refused cleanly with `rc=1`; `33` accepted with `rc=0`) | `1.7s` |
| **Phase 1B: Contract & Ghost Elaborator Fuzzing** | **20 deterministic mutations** inside `ensures`, `requires`, and `ghost` blocks run directly via `rattle theorem` (`run_theorem_for_program_dir`, preserving real exit codes) | **0 crashes, 0 panics/ICEs, 0 timeouts** (`19` refused with **real `rc=1`**; `1` expected accept: `deep_parens_128_in_ensures` with **real `rc=0`**) | `23.9s` |
| **Phase 2: Compilable Semantic, UB/Termination & `KD-007` Mutations** | **26 surgical mutations** (9 `guard.rt` boundary flips, 9 `main.rt` parser/CLI flips, 4 UB/OOB/shift-overflow/mod-by-zero/non-termination mutations, 4 `KD-007` misleading contract patterns injected into `slice_guard`: `Ok SAFE`, `Some 0u64`, `Some u64::MAX`, macro `$name`) | **26 / 26 mechanically verified to compile via `rattle object --baseline` (`rc=0`)**, and **26 / 26 refused by direct `rattle theorem` with real `rc=1`** (`0` crashes, `0` soundness escapes; all 4 `KD-007` attacks matched exact `would match anything in a pattern` diagnostics) | `40.7s` |
| **Phase 3A: Mutated `slice_guard` (`rattle` vs. `rustc`)** | **200 distinct compilable mutations** of `slice_guard` (combining 1–3 `guard.rt` + 0–2 `main.rt` semantic edits, contracts stripped for `rustc` with thin `Args::next_bytes` / `ExitCode` shim), compiled independently by BOTH `rattle` and `rustc 1.98.1`, executed on 30 randomized/boundary/malformed CLI inputs each (**6,000 runs**) | **6,000 / 6,000 exact matches (`0` build mismatches, `0` runtime divergences)** | `6.7s` |
| **Phase 3B: Random Multi-Function Programs (`rattle` vs. `rustc`)** | **500 seeded random pure-Rust/Rattle multi-function programs** (structs, enums, `Option`/`Result`, slices, loops, wrapping/saturating/checked arithmetic, signed/unsigned shifts & bitops, tuples, pattern matching) compiled identically by BOTH `rattle` and `rustc 1.98.1`, evaluating 30 deterministic test vectors each (**15,000 evaluations**) | **15,000 / 15,000 exact matches (`0` build mismatches, `0` stdout/exit divergences)** | `12.1s` |
| **Phase 3C: Clean `slice_guard` 4-Way & 3-Way Check** | **2,000 valid 8-`u64` numeric slice pairs** compared **4-way** across proved `slice_guard` verdict (`5d2d857b…`), `rattle build` baseline, independent `rustc 1.98.1`, and C `runtime/ffi_guard/slice_guard.h`; plus **100 malformed/leading-zero/overflow/non-UTF-8 raw-byte CLI argv cases** compared **3-way** across proved verdict, `rattle build` baseline, and `rustc 1.98.1` (**explicitly NOT compared with C `slice_guard.h`**, which accepts parsed `u64` structs) | **2,000 / 2,000 4-way matches** covering every status `0..6` with `>= 44` cases each (`0: 212`, `1: 541`, `2: 284`, `3: 263`, `4: 436`, `5: 44`, `6: 220`, `0` mismatches) + **100 / 100 3-way CLI matches** (`0: 3`, `7: 97`, `0` mismatches) | `9.1s` |

**Phase 3 total**: **701 distinct programs** (`200` mutated `slice_guard` + `500` random programs + `1` clean `slice_guard`) and **23,100 independent `rattle`-vs-`rustc` differential comparisons** (`0` mismatches).

## `v0.1` Batch 1 Upstream Defect Closure List & Maintainer Sign-Off

Per `BLUEPRINT.md` Section 3 Item 2, the table below is the explicit itemized list of **20 upstream Rattle / AnTT defects closed in `v0.1` Batch 1** (tracked under [`P0-04` / Issue `#11`](https://github.com/rattlex-org/rattlex/issues/11) and closing [`Issue #13`](https://github.com/rattlex-org/rattlex/issues/13)):

| Batch 1 Source | Defect / Upstream Reference | Summary of Fix & Live Verification |
| :--- | :--- | :--- |
| **PR `#15`** (3 fixes; upstreamed in `openrattleorg/rattle#1321`) | `P0-04 / #1446` | Strict bit-width bounds on all AnTT LEB128 decoders (`antt-bytes`, `antt-text`, `antt-tree`, `antt-values`, `antt-proved/books.rs:rank`, `antt-elab/second_reading.rs:strings`); unit tests reject `2^64`/`2^128` shift wraparound |
| **PR `#15`** | `P0-04 / #1451` | Reject duplicate singleton header lines in `.oantt` (`antt-formats/head.rs`) |
| **PR `#15`** | `P0-04 / #1452` | Eliminate silent `as u32` and `levels << LEVELS_AT` truncation across `antt-formats` and `antt-elab`; unit tests reject `2^24`/`2^32` overflows |
| **PR `#28`** (12 Open Rattle AnTT fixes + Gate 2 notation lock; see [`2026-12-24-antt-readings.md`](./2026-12-24-antt-readings.md)) | `E302`, `R89`, `E172`, `E291`, `C125` | Refuse `package`/`«package»` confusion (`E302`), foreign fixities in `mutual` blocks (`R89`), conflicting operator fixities (`E172`), unreadable mount paths (`E291`), and stale-cache deletion failures (`C125`); live Gate 2 regression tests |
| **PR `#28`** | Kernel `proved` `2^32` count overflow + 6 binary/surface fixes | Refuse `>= 2^32` counts in `proved` wrapper (`grammar.rs`, `books.rs`, `lib.rs`), keep shared values alive during serialization, reject duplicate archive parts, record sealed definitions, serialize equal read-sets deterministically, require 1-char char literals, and require `0`/`1` bool bytes |
| **PR `#31` + PR `#32` (`RFC-0006` / `bootstrap-af61b0992`)** (5 Open Rattle compiler & stdlib fixes, closing `KD-007`; see [`2026-12-25-compiler-readings.md`](./2026-12-25-compiler-readings.md)) | `KD-007` (4 compiler fixes + `tuple.rt`) | Refuse multi-letter all-caps constants, literals, Rust paths, and macro `$name` (`anthropics/rattle#376`) in `.rt` contract patterns; refuse trailing tokens after `builtin #`; refuse external `impl DerefMove` for `&dyn`; align 13+ tuple `Default` with Rust. Enforced live in Gate 4 via `bootstrap-af61b0992` (`2f959390…`, zero-seed cold === incremental), 5 `KD-007` reproducers, and all 289 `rattle/tests/errors/` |

### Explicitly Deferred High-Severity Items (`v0.2` Batch 2) & Active Mitigations

Three open `High` entries in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md) remain **outside `v0.1` Batch 1** by explicit scope decision:

- **`KD-006`** (remaining upstream AnTT `soundness-record.md` backlog: 6 open unsoundness paths + 62 misreading rows, including [`E269`](../../tests/soundness_regressions/known_fail/E269-antt-path-with-two-meanings.md)): *Why deferred*: spans multi-crate AnTT elaborator and kernel refactors scheduled incrementally across `v0.2`–`v1.0` (`U1-02`). *Active mitigation*: Gate 2 `scripts/check_notation.py` forbids dangerous notation in `rattlex_core` and `GOALS.lock`; Gate 2 and Gate 4 recheck run `--kernel both`; `THEOREM_SIGNATURES.lock` and `GOALS.lock` pin exact elaborated statements.
- **`KD-008`** (remaining unchecked contract patterns in `2f959390…`: `Some N`, `Some limit`, misspelled constructors in non-first arms of `Option`/`Result`/field-only enums such as `Non`/`Nothing`/`Eror`, and `specs/` patterns referencing Rust constants or suffixed literals): *Why deferred*: closing these systematically requires `--weak-contracts` (~20 compiler/prover files) plus `specs/` checks and a fresh cloud bootstrap, explicitly scheduled for `v0.2`. *Active mitigation*: 6 live MREs published under [`known_fail/KD-008`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md); `verified_libs/slice_guard/` audited free of all such patterns and independently verified against AnTT `Guarantee.antt` under dual-kernel recheck.
- **`KD-001`** (`rattlex_core` `.antt` models and C prototypes beyond `slice_guard` lack `.rt` machine-code verdicts): by `v0.1` milestone scope (`slice_guard` is the sole `v0.1` `Tier 2` `.rt` program; `P1-01`/`P1-02b`/`P1-03`/`P2` land in `v0.2`).

**Maintainer Sign-Off (`v0.x` Governance)**: Per [`MAINTAINERS.md`](../../MAINTAINERS.md) and [`GOVERNANCE.md`](../../GOVERNANCE.md), core maintainer `@jlogos-dev`'s merge of PR `#33` constitutes explicit sign-off accepting the 20-item Batch 1 closure list above and deferring `KD-006`, `KD-008`, and `KD-001` to `v0.2`+ under their documented mitigations.

## Honest Scope Limits (What This Does NOT Claim)

- This is a **targeted, deterministic mutation and Rattle-vs-`rustc` differential gate** (run manually per milestone), not exhaustive coverage-guided fuzzing of the entire Rattle compiler or its unsafe/async/concurrency subsets.
- Upstream's front-end bug list ([`THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end`](../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end)) still contains 66 open items, and `KD-006` / `KD-008` remain openly tracked in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md).
