# Public Audit Log: The Checks of Rattle's Front End Before `v0.1` and Batch 1 Defect Closure (2026-12-26/27)

[`BLUEPRINT.md`](../../BLUEPRINT.md), section 3, asks for two hard gates before each release from `v0.1` to `v0.3`: (1) a round of differential fuzzing and mutation tests of Rattle's front end covering the `.rt` modules landed or modified in that release, and (2) an explicit batch closure of serious upstream defects. This records both ([Issue `#13`](https://github.com/rattlex-org/rattlex/issues/13)). The only `.rt` program that RattleX has added for `v0.1` is [`verified_libs/slice_guard/`](../../verified_libs/slice_guard/) (`Tier 2`).

**The front end matters because no proof covers it.** A theorem is about the MIR that the front end made, so a front end that misreads a program gives a true theorem about a different program.

> **Manual per-milestone execution**: Neither script below is run by GitHub Actions on every PR; both are run **by hand** on the audit machine before cutting a release tag (PR CI runs `scripts/gate4_end_to_end.py`, which enforces `slice_guard` verification, the five `KD-007` reproducers, all 289 `rattle/tests/errors/`, and independent dual-kernel recheck).

| Script | What it checks |
| :--- | :--- |
| [`scripts/fuzz_slice_guard_frontend.py`](../../scripts/fuzz_slice_guard_frontend.py) | A front end that crashes or panics, wrong `slice_guard` code or `KD-007` contracts that still get a proof, clean `slice_guard` 4-way/3-way execution, plus built-in `--self-test` for silent `SIGSEGV`/`exit 139` detection |
| [`scripts/compare_front_end.py`](../../scripts/compare_front_end.py) | A front end that misreads a program, by comparing Rattle directly with independent `rustc` on the same source text and inputs (with a planted `^` → `|` misreading control) |

## Environment & Reproduction

- **Rattle compiler**: [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) (`build/rattle` SHA-256 `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`, zero-seed cold === incremental)
- **Independent Rust oracle**: `rustc 1.98.1 (48a229cea 2026-09-01)`
- **Deterministic seed**: `20261226`
- **Commands**:
  ```bash
  # Fast self-test (~1s): silent SIGSEGV / exit 139 on direct runner & check_verdicts.Prover.step + planted divergence
  python3 -I scripts/fuzz_slice_guard_frontend.py --self-test

  # Crash, soundness-mutation & clean slice_guard 4-way/3-way suite
  python3 -I scripts/fuzz_slice_guard_frontend.py \
    --work ~/.cache/rattlex-verdicts \
    --seed 20261226 \
    --clean-numeric 2000

  # Deep Rattle-vs-rustc frontend misreading comparison (mutations + random functions + structured types + control)
  python3 -I scripts/compare_front_end.py \
    --work ~/.cache/rattlex-verdicts \
    --seed 20261226
  ```

## 1. Crashes, Wrong Code, and Clean Execution (`fuzz_slice_guard_frontend.py`)

| Phase | Scope & What It Actually Checks | Live Result |
| :--- | :--- | :--- |
| **Built-in Self-Tests** | Fake compilers dying via silent `SIGSEGV` (`kill -SEGV $$`) and silent `exit 139` exercised through BOTH `run_theorem_for_program_dir` (direct exit-code path used by Phases 1B & 2) AND `check_verdicts.Prover.step` (path used by Gate 4 CI); planted binary output divergence via `compare_two_binaries`; and broken-environment sanity check (`phase1b_env_mismatch` rejects a run where `deep_parens_128_in_ensures` fails) | **`PASS`**: caught `killed by signal 11`, `unexpected exit status 139`, `failed with status -11` from `Prover.step`, `a=(rc=0, out=b'v=1\n') != b=(rc=0, out=b'v=2\n')`, and broken Phase 1B proof env |
| **Phase 1A** | Compiles **160 deterministic mutations** of `slice_guard/src/{main,guard}.rt` (30 lexer/UTF-8/truncation/nesting, 30 parser/macro, 40 typeck/borrowck/MIR, 60 seeded random edits) via `rattle interface` + `object --baseline`, with explicit `must_refuse` assertions on `builtin_tail_macro`, `extern_deref_move_dyn`, and `tuple_13_default`. Does not inspect semantics of accepted mutations (`compare_front_end.py` checks that vs `rustc`) | **0 crashes, 0 panics/ICEs, 0 timeouts, 0 `must_refuse` escapes** (`127` refused cleanly with `rc=1`; `33` accepted with `rc=0`) |
| **Phase 1B** | Proves **20 deterministic mutations** inside `ensures`, `requires`, and `ghost` blocks directly via `rattle theorem` (preserving real subprocess exit codes, and asserting `deep_parens_128_in_ensures` is accepted so a broken proof environment cannot falsely report PASS) | **0 crashes, 0 panics/ICEs, 0 timeouts, `env_sanity_ok=true`** (`19` refused with **real `rc=1`**; `1` expected accept: `deep_parens_128_in_ensures` with **real `rc=0`**) |
| **Phase 2** | Proves **26 surgical wrong versions** of `slice_guard` (9 `guard.rt` boundary flips, 9 `main.rt` parser/CLI flips, 4 UB/OOB/shift-overflow/mod-by-zero/non-termination mutations, 4 `KD-007` misleading contract attacks: `Ok SAFE`, `Some 0u64`, `Some u64::MAX`, macro `$name`) | **26 / 26 compile cleanly (`rattle object --baseline` `rc=0`)**, and **26 / 26 refused by direct `rattle theorem` with real `rc=1`** (`0` crashes, `0` escapes; all 4 `KD-007` attacks matched exact `would match anything in a pattern` diagnostics) |
| **Phase 3** | Unchanged `slice_guard` (`5d2d857b…`): **2,000 valid 8-`u64` numeric slice pairs** compared **4-way** (proved verdict vs `rattle build` baseline vs `rustc 1.98.1` vs C `slice_guard.h`), plus **100 malformed/non-UTF-8 raw-byte CLI cases** compared **3-way** (proved verdict vs baseline vs `rustc`; **explicitly NOT compared with C `slice_guard.h`**, which takes parsed `u64` structs) | **2,000 / 2,000 4-way matches** covering every status `0..6` with `>= 61` cases each (`0: 182`, `1: 521`, `2: 272`, `3: 274`, `4: 443`, `5: 61`, `6: 247`, **0 mismatches**) + **100 / 100 3-way CLI matches** (`0: 3`, `7: 97`, **0 mismatches**) |

**Crash-vs-refusal hardening in Gate 4 CI too**: The first draft of `fuzz_slice_guard_frontend.py` passed a hardcoded exit code `1` after catching `check_verdicts.Refused`, so a fake compiler dying with `SIGSEGV` still reported `0 crashes` in Phases 1B and 2, and `gate4_end_to_end.py` likewise treated a crash as a refusal. Now `scripts/check_verdicts.py` appends `failed with status <rc>, so the compiler crashed or was killed` whenever `returncode != 1`, `scripts/gate4_end_to_end.py` asserts `failed with status` never appears in expected refusals, and `fuzz_slice_guard_frontend.py` both checks real exit codes directly and self-tests both paths on every run.

## 2. Front-End Comparison with `rustc` (`compare_front_end.py`)

`compare_front_end.py` hands the same source text to Rattle (`2f959390…`) and independent `rustc 1.98.1` (which shares no code with Rattle's front end), checks accept/refuse agreement, and compares executable results on the same inputs (precompiling `core..std` once via `object --baseline` + `link --unproved`; full run completed in **1m 48s** with **0 findings**):

| Category | Generated | Taken / Matched by Both | Runs / Evals Compared | Different |
| :--- | :---: | :---: | :---: | :---: |
| **1. Mutations of `slice_guard` (contracts stripped)**: operator/literal/value/paren/line edits | 1,500 | 259 | 7,383 | **0** |
| **2. Random expression & control-flow functions**: unparenthesized precedence, casts, 45% shadowing, labeled `loop`/`break`/`continue`, `match` ranges/or-patterns/`@`/guards, `matches!`, nested `fn`, 5 kinds of `macro_rules!` (hygiene, token trees, variadic recursion) | 3,000 | 2,393 | 45,884 | **0** |
| **3. Variants of a structured-type template**: 300 parameterized variants of one template (3 structural shapes) exercising `struct`, `enum`, `Option`, `Result`, `&[u8]` slices, `checked_*`/`saturating_*`/`wrapping_*`, signed `i64` arithmetic/shifts, `rotate_left`/`rotate_right`/`count_ones`/`leading_zeros`, tuples (full stdout + exit status; narrower in surface syntax than Category 2) | 300 | 300 | 9,000 | **0** |
| **Total** | **4,800** | **2,952** | **62,267** | **0** |

- **Accept/refuse agreement**: `1,825` generated mutations/functions were refused by both compilers (`1,218` mutations + `607` functions), **0 were refused by Rattle alone**, `1` mutation was refused only by `rustc`, and `22` mutations left `slice_guard` unchanged.
- **Panic/endless filtering**: `2,363` inputs where `rustc` (compiled with `-C overflow-checks=on` and a `SIGABRT` panic hook) panicked or timed out were cleanly left out, because plain unproved Rattle performs no runtime overflow/index checks (it relies on proofs instead).
- **Planted misreading control**: `69` generated functions were re-run with their last `^` silently replaced by `|` for Rattle alone. `compare_front_end.py` detected **30 of 69** (independent check confirmed the exact same 30 functions change output under `rustc` alone at these inputs, while the other 39 are unchanged at those inputs).

## 3. `v0.1` Batch 1 Upstream Defect Closure List & Maintainer Sign-Off

Per `BLUEPRINT.md` Section 3 Item 2, the table below sets the **20 upstream Rattle / AnTT defects closed in `v0.1` Batch 1** (tracked under [`P0-04` / Issue `#11`](https://github.com/rattlex-org/rattlex/issues/11) and closing [`Issue #13`](https://github.com/rattlex-org/rattlex/issues/13)):

| Pull Request | Closed | Defect / Upstream Reference | Summary of Fix & Live Verification |
| :--- | :---: | :--- | :--- |
| **`#15` + `8e458abaa`** | 3 | [`#1446`, `#1451`, `#1452`](../../tests/soundness_regressions/fixed/P0-04-antt-deser-1446-1451-1452.md) (upstreamed in `openrattleorg/rattle#1321`) | Strict LEB128 width bounds across 6 AnTT crates (`#15` fixed `antt-bytes`/`antt-text`/`antt-tree`/`antt-values` plus `head.rs` and `rows.rs`; direct-to-`main` commit `8e458abaa` closed the remaining 4 sibling sites including `proved/books.rs:rank` and `antt-elab/second_reading.rs:strings`), duplicate `.oantt` singleton header rejection, and elimination of silent `as u32` / `LEVELS_AT` truncation; all backed by unit tests (`second_reading` verified manually on `nightly-2026-08-15`, `cargo check` in CI) |
| **`#28`** | 12 | [`P0-04-antt-readings.md`](../../tests/soundness_regressions/fixed/P0-04-antt-readings.md) & [`2026-12-24-antt-readings.md`](./2026-12-24-antt-readings.md) | 12 Open Rattle AnTT fixes (`E302`, `R89`, `E172`, `E291`, `C125`, `proved` `2^32` count overflow, shared-value lifetime during serialization, duplicate archive parts, sealed-definition listing, deterministic read-set bytes, 1-char literals, `0`/`1` bools) + Gate 2 `check_notation.py` |
| **`#31` + `#32`** | 5 | [`KD-007`](../../tests/soundness_regressions/fixed/KD-007-contracts-that-say-less-than-they-read.md) & [RFC-0006](../../rfcs/0006-new-compiler-for-gate-4.md) | 5 Open Rattle compiler & stdlib fixes (constants/literals/Rust paths & macro `$name` in `.rt` contract patterns, `builtin #` trailing tokens, external `impl DerefMove` for `&dyn`, 13+ tuple `Default`). Enforced in Gate 4 via `bootstrap-af61b0992` (`2f959390…`, zero-seed cold === incremental), 5 `KD-007` reproducers, and all 289 `rattle/tests/errors/` |

### Explicitly Deferred High-Severity Items (`v0.2`+ Batch 2) & Mitigations

**Closing Batch 1 does not mean no serious defect remains.** Three open `High` items in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md) stay outside `v0.1` Batch 1 by explicit scope decision:

- **`KD-008`** (unchecked contract patterns still accepted by `2f959390…`: `let` destructuring patterns such as `let (LIMIT, _)`, `let (1u8, _)`, `let (u8::MAX, _)`, `let (Color::Red, _)`, plus `Some N`, `Some limit`, misspelled constructors in later arms of `Option`/`Result`/field-only enums such as `Non`/`Nothing`/`Eror`, and `specs/` patterns): deferred to `v0.2` (`--weak-contracts` + `specs/` checking + next bootstrap). Ten live MREs (6 initial + 4 `let`-pattern cases added in the post-`v0.1.0` audit) are documented in [`known_fail/KD-008`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md); `slice_guard` contains none of these patterns and is independently checked against AnTT `Guarantee.antt` under dual-kernel recheck.
- **`KD-006`** (remaining upstream AnTT [`soundness-record.md`](../../antt/docs/soundness-record.md) backlog: 6 open unsoundness paths + 62 misreading rows, including [`E269`](../../tests/soundness_regressions/known_fail/E269-antt-path-with-two-meanings.md)): scheduled across later batches (`U1-02`). By reading AnTT's record, each of the 6 unsoundness rows requires an admitted axiom, a stale cache output, or overlapping checks (RattleX's gates admit no axiom and CI starts clean — note that this is a reading of the upstream record; the 6 rows were not reproduced one by one). Meanwhile Gate 2 `check_notation.py` blocks dangerous notation in `rattlex_core`/`GOALS.lock`, and Gate 2 + Gate 4 recheck run `--kernel both`.
- **`KD-001`** (`rattlex_core` `.antt` models and C prototypes beyond `slice_guard` lack `.rt` machine-code verdicts): by `v0.1` milestone scope (`slice_guard` is the sole `v0.1` `Tier 2` `.rt` program; `P1-01`/`P1-02b`/`P1-03`/`P2` land in `v0.2`).

**Maintainer Sign-Off (`v0.x` Governance)**: Per [`MAINTAINERS.md`](../../MAINTAINERS.md) and [`GOVERNANCE.md`](../../GOVERNANCE.md), core maintainer `@jlogos-dev`'s merge of PR `#33` constitutes explicit sign-off on this 20-item Batch 1 list and the deferral of `KD-006`, `KD-008`, and `KD-001` to `v0.2`+ under their documented mitigations.

## 4. What Neither Script Covers (Honest Scope Limits)

- **What the front end makes of contracts isn't compared with anything**, since `rustc` has none. Phases 1B and 2, `KD-007`, and `KD-008` are all that cover contract elaboration.
- **Constructs outside this scope**: the `rustc` comparison focuses on `slice_guard` constructs plus expressions, control flow, macros, structs, enums, `Option`/`Result`, slices, signed/unsigned integer ops, and tuples. It does **not** exercise generics, traits, closures, `String`/formatting edge cases, floats, `unsafe`, or threads. [Upstream's front-end bug list](../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) still has 66 open entries.
- **PR `#31`'s modified `.rt` modules**: `BLUEPRINT.md` Section 3 also refers to modified `.rt` modules. PR `#31` modified five compiler `.rt` files (`rattle/compiler/{antt/src/module,resolve/src/resolver,resolve/src/resolver/stages,syntax/expand/src/built_in,syntax/expand/src/rules}.rt`) and one library file (`rattle/library/core/src/tuple.rt`). Those are covered by `bootstrap-af61b0992`'s `307/307` compiler proof tests (including `core`, `resolve`, `expansion`), `289/289` `rattle/tests/errors/`, `13/13` `antt-facade` suites, Gate 4's `KD-007` reproducers, dual-kernel `core`/`std` recheck, and the fact that the compared `2f959390…` compiler itself contains those changes — **neither fuzz script mutates those 6 files directly**.
- **Fixed seed**: both scripts use seed `20261226` for reproducibility, so repeating the exact command finds nothing new; `v0.2` should pick a fresh seed.
