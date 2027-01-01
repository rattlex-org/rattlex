# Changelog

All notable changes to **RattleX** (forked from `anthropics/rattle` at commit `3237c149`) are documented here.

---

## [Unreleased]

---

## [v0.2.0] - 2027-01-01

A second program that is proved down to machine code, [`safetensors_check`](./verified_libs/safetensors_check/), and a new compiler for Gate 4, which has seven more fixes for AnTT and refuses more contracts that mislead. `slice_guard` is the same program with the same verdict and the same executable, `5d2d857b…`. If you work on RattleX, or rest on its gates, please move to this version.

### Gate 4 Compiler Switch & Compiler-Side Contract Pattern Hardening (`KD-008`, `RFC-0008`, 2026-12-30)
- **Switched Gate 4's bootstrapped compiler (`scripts/check_verdicts.py`) from `bootstrap-af61b0992` (`2f959390…`) to [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06) (`7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625`, [RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md))**: embeds both the seven Batch-2 AnTT fixes (`KD-006`) and the compiler-side `KD-008` front-end hardening into Gate 4's compiler.
- **Bit-identical incremental & zero-seed cold bootstrap verified on immutable source commit `682e71a06`**: all 6 binaries (`build/rattle`, `stage2..5/rattle`, `image`) match byte-for-byte between seeded incremental (`48m37s`, peak `9.97 GiB`) and zero-cache/zero-seed cold bootstrap (`255m02s`, peak `20.28 GiB`). `13/13` `//compiler/antt-facade/...`, `simplify_test`, `//tests/programs/cat`, **307/307** `//compiler:proved` + `//compiler:verdicts` (`51m58s`, `19.61 GiB`), and **289/289** `//tests/errors/...` all passed. On the full upstream suite `bazel test --define checked=off //...` (`149m06s`, `17.66 GiB`), `4,092/4,095` passed; the only 3 failures were pre-existing build errors in `//tests/language/long_tuples` from PR `#31`'s `Default` removal, which were fixed in PR `#47` and then verified `6/6` PASS (`7m07s`) with the cold-bootstrapped compiler.
- **Extended the compiler front end (`antt-elab` + `antt-facade`) to directly refuse 8 of 10 `KD-008` reproducers plus both crate-root `pub const` reproducers** without modifying any `.rt` compiler source or `antt/kernels/proved/` (keeping 141 FFI axioms unchanged): `.rt` destructuring patterns (`let`, `λ`, `do`, `record`), crate-owned `.antt` files (`specs/`, `lemmas/`, `proofs/`), misspelled constructors on `Option`, `Result`, and field-only enums, signed/suffixed/joined-operator pattern tokens, and crate-root scalar/array constants emitted into `types` (in all contracts of a program, and in cross-crate reachable contracts of a library). The 2 unreferenced private-constant cases (`single_cap/`, `lower_const/`) remain accepted by the compiler and enforced by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`).
- **Renamed 33 all-caps clause binders (`CV`, `HV` → `cv`, `hv`)** in two `simplify/lemmas/` files so the compiler's own proofs satisfy the new rule.
- **Expanded Gate 4 end-to-end tests and CI trigger paths**: `scripts/gate4_end_to_end.py` (`--min-tests 13`) now asserts that the compiler directly refuses 8 of 10 `KD-008` reproducers and both root `pub const` reproducers (`docs/audit_logs/evidence/2026-12-30-kd008-pub-const/`, also added to Gate 4's CI trigger paths in `.github/workflows/proof-gate.yml`), while asserting the remaining 2 private-constant cases stay tracked and all 12 cases are blocked by the gate check.

### The Checks of the Front End Before `v0.2` (2026-12-30)
- **`compare_front_end.py` covers `safetensors_check` too**: mutations of it go to Rattle and to `rustc`, and both programs read the same files. Its template of structured types now reaches all four arms of a `match`, where it hardly ever reached one. New controls misread each arm, and an operator or a literal of `safetensors_check`, for Rattle alone.
- **`fuzz_safetensors_check_frontend.py` is new**: damaged texts, 27 wrong versions that must not get a verdict, the proved executable beside three others, and a list of the branches that the program's own test never takes.
- **`safetensors_check`'s test has six more examples.** That list named nine branches that no example or random file took: characters of four bytes from `F0` to `F3`, the escapes `\b`, `\r` and `\t`, `\ue000` to `\uffff`, a second half of a surrogate pair that is too large, white space inside a pair, and an offset with no digits. The proofs cover them, and the program was right.
- **A release that changes `rattle/library/` or `rattle/compiler/` now needs all of upstream's tests once** ([`docs/DEVELOPING.md`](./docs/DEVELOPING.md#before-a-release)). `v0.1` left them out, and so missed that one of them no longer built.
- **A control of `compare_front_end.py` no longer fails by chance.** It misreads some functions on purpose, and asked for a quarter of those misreadings to be noticed. Most of them change nothing, so about 1 seed in 10 fell short without anything being wrong. Now `rustc` tells which ones matter, and all of those have to be noticed.
- **`compare_front_end.py` no longer hides a misplaced `#[never_panics]` from `rustc`.** It removed that line wherever it stood, so a text that both refuse looked as if only Rattle did. Now it removes the line right before `main` alone.
- **It asks `rustc` for a whole build before it says that only Rattle refuses a program.** `rustc` refuses some programs only then, as one with an array of `2^64 - 1` bytes.

### A Second Program That Is Proved Down to Machine Code (`P2-03a`, 2026-12-30)
- **[`safetensors_check`](./verified_libs/safetensors_check/) is new, and `Tier 2`.** It reads a `safetensors` file's header from its input, and says whether it is good: status 0 if it is, 1 if it isn't, and 2 if the file's length or its bytes couldn't be had. All three are proved, for every file and however Linux cuts it into reads.
- **Its claim cites the grammar and the rules** of [`SafeTensorsHeader.antt`](./verified_libs/rattlex_core/src/SafeTensorsHeader.antt), and says too which system calls its own code makes: two of `lseek`, and then only `read`.
- **It is the first of RattleX's programs whose claim is about system calls.** `slice_guard` makes none.
- **It checks a header, and loads nothing.** The loader (`P2-03`) needs `mmap`, and comes in `v0.3` or later.
- The recheck with both kernels takes about twice as long, since it checks the standard library's proofs once for each program.

### A Model of `safetensors` Headers (`P2-03a`, 2026-12-29)
- **[`SafeTensorsHeader.antt`](./verified_libs/rattlex_core/src/SafeTensorsHeader.antt) is new.** It has the grammar and the rules of `P2-03a`'s `SPEC.spec`, and a reader that takes one byte at a time. The reader accepts just the files that the rules allow. That closes a gap that [RFC-0007](./rfcs/0007-safetensors-header-check.md) named: nothing checked that a reader and the grammar say the same.
- `rattlex_core` has 47 substantive theorems. Gate 2 takes about a minute now, where it took 10 seconds.

### Contract-Pattern Guard in Gate 1 and Gate 4 (`KD-008`, 2026-12-29)
- **Added `scripts/check_contract_patterns.py`** to Gate 1 (`scripts/check_assumptions.py`) and Gate 4 (`scripts/check_verdicts.py` / `scripts/gate4_end_to_end.py`) to block all 10 `KD-008` reproducers across `.rt` contracts, `specs/`, `claims/`, and `proofs/`, including unreferenced private single-letter/lowercase constants, submodule constants, hyphenated constant arithmetic (`LIMIT-1`), and standalone dual-kernel recheck files. [Audit log](./docs/audit_logs/2026-12-28-kd008-contract-pattern-gate.md)

### Seven More Fixes for AnTT (2026-12-29)
- **AnTT no longer misreads these texts (`KD-006`)**: `E269`, `E280`, `E281`, `E288`, `E307`, `R101`, `R111` and `R131` (seven fix commits; `E280` and `E281` share one fix). In each, a name or an operator meant something else than AnTT's rules say, so a proof could pass for a statement that isn't the written one. Gate 2 tests all eight misreadings, and `v0.1.1` accepts them all. They need no change in `rattlex_core`, whose theorems keep their meanings. [Audit log](./docs/audit_logs/2026-12-28-antt-batch2-seven-fixes.md)
- **`R131` is fixed for a library's root alone**, and most of these rows stay open in AnTT's record until somebody has tried to break the fixes. Upstream's Aeneas-verified `antt/kernels/proved/{kernel,store,wide}/` stays untouched (`wire.rs` was omitted).
- **They come from [Open Rattle](https://github.com/openrattleorg/rattle)**, by manelsen and noler-projects. [`NOTICE`](./NOTICE) has the full hashes.
- **Gate 4's compiler has them too**, since it was built anew for this version. The change that brought them in still had the old one.

### The Scope of `v0.2` (2026-12-28)
- **`v0.2` does two things**: a second `Tier 2` program, `safetensors_check`, and a second batch of upstream fixes with one bootstrap. The heap, the `.so` wrapper, NUMA, `mmap` and `O_DIRECT` move to `v0.3` or later. [`BLUEPRINT.md`](./BLUEPRINT.md) says why.
- **How to raise the limit on mappings** is written down for programs that reach it: [`P1-01`](./blueprint/phase1/P1-01-arena-heap.md#11-遇到上限时怎么办).

### A Specification for `safetensors` Headers (`RFC-0007`)
- **`P2-03a` is new**: its frozen `SPEC.spec` says which files the header checker of `v0.2` accepts. The checker itself comes later. [RFC-0007](./rfcs/0007-safetensors-header-check.md)
- **Three models now say what their specs say (`KD-005`)**: `SafeTensors` lets no file or mapping reach `2^64`, and `SliceGuard` and `NumaModel` ask for a power of two where they only asked for more than 0. Six locked statements changed. `slice_guard` checked this already, so its program and its executable are the same.
- **`is_power_of_two_exact` is new.** With it, `rattlex_core` had 41 substantive theorems. The model of headers above makes that 47.

---

## [v0.1.1] - 2026-12-28

A repair of the gates after an audit of `v0.1.0`. `slice_guard` is the same program with the same verdict and the same executable, `5d2d857b…`. The compiler, the proof kernels and the locked specs are the same too. If you work on RattleX, or rest on its gates, please move to this version.

### Gate 3 Bypass Closed (2026-12-27)
- **A header under test could switch off its own locked test (`SEC-06`)**: Gate 3 checked a header as gcc expands it, and gcc expands that text once more when it compiles the test. A directive that is written with `%:` instead of `#` could hide from the check that way. All of `v0.1.0`'s three tested headers were open to this. The proof of `slice_guard` doesn't rest on Gate 3. [Audit log](./docs/audit_logs/2026-12-27-gate3-second-expansion.md)
- **A header can't tell any more whether it is being tested**: its expanded text has to be the same with and without the test.

### Gate 4 Says What the Standard Library Leaves Unproved (2026-12-27)
- **Library code can't leave its proof unnoticed any more (`SEC-07`)**: Gate 4 said that the standard library is proved, but it accepted any module that a `BUILD.bazel` lists as `unproved`, and any contract that an `extern` block only declares. It also skipped the step that checks how the library's statics start. Now the 12 modules of today are listed, any other is refused, their code is locked, and Gate 4 runs that step. No program could get a verdict that rests on such code at run time, and `slice_guard` has the same verdict as before. [Audit log](./docs/audit_logs/2026-12-27-what-the-library-leaves-unproved.md)
- **Known defects are run in CI**: ten reproducers of `KD-008`, four of them new, and that of `E269`. The new ones show that the compiler doesn't check the patterns of a `let` in a contract.
- **Programs' own tests run after all proofs**, and `slice_guard`'s test checks the C header as Gate 3 does before it compiles it.
- **A program can't have the name of a library crate**, which broke the folder of `--work`.

### Documentation, Ledger, and Baseline Corrections (2026-12-27)
- **Expanded [`KD-008`](./tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md) (`High`) with `let` destructuring patterns**: documented 4 additional live-verified `bootstrap-af61b0992` reproducers (`let_limit/`, `let_literal_u8/`, `let_rust_path/`, `let_enum_path/`) and their root cause (`rattle/compiler/antt-facade/src/replay/{terms.rs:447,matching.rs:31}` checks only `↦` / `BoundBy::Match`, unlike `positions.rs:64-85` for `$name`), synced across [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) and the 2026-12-25/26 audit logs.
- **Corrected [`docs/UPSTREAM_AUDIT_BASELINE.md`](./docs/UPSTREAM_AUDIT_BASELINE.md) & [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) counts**: excluded `tests.rs` files from non-test Rust LOC (`antt/kernels/judge`: `20,411` LOC across `31` files; `antt/kernels/proved`: `19,741` LOC across `69` files, with `store/src/` `1,698` LOC across `6` files), corrected `--unproved` (`118` non-Markdown non-comment lines) and production `extern "..." {` block counts (`1` in `rattle/library/`, `1` in `rattle/compiler/`), and added exact reproduction scripts in Section 6.
- **Calibrated `"Aeneas-verified"`, theorem-comment, and verification-provenance wording**: noted consistently across `README*`, `CONTRIBUTING*`, `docs/DEVELOPING.md`, `verified_libs/README.md`, `Lib.antt`, and `SafeTensors.antt` that upstream states `proved`'s core rules are Aeneas-verified but has not published the Lean proof; clarified comments on `QuantMath.antt` (`vnni_i32_no_overflow`, `quant_dot_error_step`) and `SliceGuard.antt` (theorems 5–8 are one-way error-soundness implications matching `P1-02a SPEC.spec`); clarified that `second_reading.rs` runs `cargo check` in Gate 2 CI and was verified manually via `cargo +nightly-2026-08-15 test` (`5 passed; 0 failed`); and corrected attribution of `#1446`/`#1452` sibling decoder fixes to PR `#15` + direct-to-`main` commit `8e458abaa`.
- **Cleaned up stale pre-bootstrap and budget wording**: updated `rattlex_bridge.py`, `guarded_rle_demo.c`, `verified_libs/README.md`, `README*`, `vma_128gib_stress.c`, `TRUST_LEDGER.md` (`models/linux_syscalls/` path note), and `.github/ISSUE_TEMPLATE/micro-task.yml` (`5-hour $20` → bounded LOC/time budget).

---

## [v0.1.0] - 2026-12-27

First milestone release of **RattleX** (independent community fork of `anthropics/rattle` at `3237c149`): four hardened proof gates (116 locked files in `SPEC_LOCK.sha256`, 101 guarded tests, dual-kernel AnTT checking, and independent dual-kernel machine-code recheck), the `U0-01` upstream audit baseline, **20 closed upstream AnTT/compiler soundness fixes** (Batch 1 across PRs `#15`, `#28`, `#31`, `#32`) compiled into bit-identical zero-seed cold === incremental compiler [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) (`2f959390…`, `RFC-0006`), RattleX's first **`Tier 2`** machine-code-verified `.rt` program ([`verified_libs/slice_guard/`](./verified_libs/slice_guard/), `5d2d857b…`), and the `v0.1` pre-release front-end differential & mutation gate.

### Corrections for the Release (2026-12-27)
- **Corrected what `slice_guard` promises about system calls.** Its own code makes none, as the theorem says. Its README and two comments said that the executable makes none before its exit, but Rattle's runtime makes a few to start the process.
- **Brought the plans in line with the scope of `v0.1`**: `BLUEPRINT.md`'s graph and the cards of `P1-01`, `P1-02` and `P1-03` still had the heap, NUMA and the `.so` wrapper in `v0.1`. They are for `v0.2`.
- **The README's quickstart runs Gate 4 too**, and `SECURITY.md` covers it.

### `v0.1` Front-End Differential & Crash/Mutation Gate, Gate 4 Crash Hardening, and `KD-008` MREs (2026-12-26/27)
- **Completed the `v0.1` pre-release `.rt` front-end gate with two manual per-milestone scripts (closes Issue `#13`)**:
  - [`scripts/fuzz_slice_guard_frontend.py`](./scripts/fuzz_slice_guard_frontend.py): built-in `--self-test` (verifying silent `SIGSEGV`, silent `exit 139` on both direct `rattle theorem` and `check_verdicts.Prover.step`, planted binary divergence, and broken proof-env detection), `160` code front-end crash/ICE mutations (with `must_refuse` enforcement on `builtin_tail_macro`, `extern_deref_move_dyn`, and `tuple_13_default`), `20` contract/ghost elaborator mutations (`0` crashes, real exit codes, plus explicit acceptance assertion on `deep_parens_128_in_ensures`), `26/26` `rattle object`-compilable semantic/UB/`KD-007` mutations refused with real `rc=1`, plus clean `slice_guard` `2,000` 4-way numeric cases (vs. `rustc` & C `slice_guard.h`) and `100` 3-way raw-byte CLI cases (vs. `rustc`, not C).
  - [`scripts/compare_front_end.py`](./scripts/compare_front_end.py): compares Rattle (`2f959390…`) directly with independent `rustc 1.98.1` across **2,952 programs / 62,267 runs & evaluations (`0` mismatches)** — `1,500` `slice_guard` mutations (`259` accepted by both, `7,383` runs), `3,000` random functions covering precedence/casts/shadowing/labeled loops/`match`/`matches!`/nested `fn`/`macro_rules!` (`2,393` accepted by both, `45,884` runs), `300` variants of a structured-type template covering `struct`/`enum`/`Option`/`Result`/slices/`i64`/bit intrinsics/tuples (`9,000` evals), and a planted `^` → `|` misreading control (`30/69` detected, matching 100% of observable divergences).
- **Hardened Gate 4 against mistaking compiler crashes for refusals**: updated [`scripts/check_verdicts.py`](./scripts/check_verdicts.py) to report non-`1` failure exit codes (`failed with status <rc>, so the compiler crashed or was killed`) and updated [`scripts/gate4_end_to_end.py`](./scripts/gate4_end_to_end.py) so `assert_refused` and `test_compiler_readings_reproducers` fail if the compiler crashed.
- **Set the `v0.1` Batch 1 upstream defect list & maintainer sign-off**: itemized all 20 upstream fixes closed across PRs `#15`, `#28`, and `#31`/`#32` in the [audit log](./docs/audit_logs/2026-12-26-v0-1-frontend-mutation-fuzz.md), explicitly noting deferral & mitigations of `KD-006`, `KD-008`, and `KD-001` to `v0.2`+.
- **Added 6 live-verified `KD-008` MREs under `known_fail/`**: published [`tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md`](./tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md) and 6 reproducers under `docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/` (`Some N`, `Some limit`, `Option` later-arm `Non`, `Result` later-arm `Eror`, and `specs/` patterns using Rust constants/suffixed literals), documenting the exact type-based rule (`directory.rs`/`nearest.rs`/`Prelude.antt`), fixing the relative link, and syncing `BLUEPRINT.md`, `TRUST_LEDGER.md`, `RFC-0006`, `README.md`, and `README.zh-CN.md` (`101/101` guarded tests, `116` locked files, and `a88499978` provenance on the 17-case heap VMA probe).

### Gate 4 Compiler Replaced via RFC-0006 & `KD-007` Closed (2026-12-26)
- **Published [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992)** on commit `af61b0992` (preserved in `main` via merge commit `76bfe88ba`): both the seeded incremental bootstrap (`45m 49s`, peak `10.27 GiB`) and the zero-seed from-source cold bootstrap (`240m 10s`, peak `21.24 GiB`) converged bit-for-bit identically from `image` and `stage2..5` to `build/rattle` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`), alongside `307/307` compiler proofs, `289/289` error tests, `13/13` `antt-facade` suites, and `cat`.
- **Accepted [`rfcs/0006-new-compiler-for-gate-4.md`](./rfcs/0006-new-compiler-for-gate-4.md)** and switched `scripts/check_verdicts.py` to `bootstrap-af61b0992`, activating PR `#28` (12 AnTT fixes) and PR `#31` (5 compiler/stdlib fixes) inside Gate 4 and closing `KD-007` (moved from `known_fail/` to `fixed/`).
- **Expanded Gate 4 end-to-end tests (`scripts/gate4_end_to_end.py`, 6 → 8 guarded tests)**: added live enforcement of all five `KD-007` reproducers and all **289** negative compiler tests in `rattle/tests/errors/`.

### Upstream Baseline Audit (`U0-01`) & `v0.1` Scope Alignment (2026-12-25)
- **Published [`docs/UPSTREAM_AUDIT_BASELINE.md`](./docs/UPSTREAM_AUDIT_BASELINE.md)** (closes `U0-01` / Issue `#12`): machine-counted inventory of all 523 Bazel `proved = False` targets, 12 production stdlib `unproved` modules, non-test LOC breakdown of `antt/kernels/{judge,proved}` and `antt/crates/antt-native/`, production axiom counts, and verified 0 `sorry`/0 `axiom` in `x86-model/`.
- **Updated [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) & docs for 100% factual accuracy**: registered `antt/crates/antt-native/` (`nat`, `char`, `string`) as an explicit TCB boundary, corrected `proved` kernel LOC breakdown (`20,168` non-test LOC across wrapper/Aeneas core/`unsafe` store), clarified 64 MiB Arena pooling as $O(W/S)$ (~64× fewer VMAs, not asymptotic $O(1)$), clarified AVX2 vs. AVX-512 VNNI host coverage and Step 3 (`46m 29s`) vs. total (`51m 17s`) proof timings, synced `GOVERNANCE.md` (`Gates 1–4`), replaced "\$20 / 5-hour" phrasing with objective LOC/verification-time budgets, and aligned [`BLUEPRINT.md`](./BLUEPRINT.md) / `tasks/` so heavy compiler/heap rewrites (`P1-01`, `P1-02b`, `P1-03`) target `v0.2`.

### Contracts That Say Less Than They Read (2026-12-25)
- **Rattle proved contracts that say less than they read**, such as "the result is `Some LIMIT`" of a function that gives another number: `LIMIT` in a pattern is a new variable, and matches anything. The compiler's sources now refuse this for constants, literals and Rust paths in the clauses of `.rt` files, and for a macro's `$name`. `slice_guard` has no such clause. See the [audit log](./docs/audit_logs/2026-12-25-compiler-readings.md).
- **Three more faults of the compiler are fixed**: a macro could change its caller's variables, a crate could implement `DerefMove` where only the library may, and tuples of 13 or more fields had a `Default`, unlike in Rust.
- **Gate 4 has only the last of these fixes yet** (`KD-007`). It uses the compiler of `bootstrap-a88499978` until a new bootstrap and RFC-0006.
- **They come from [Open Rattle](https://github.com/openrattleorg/rattle)**, with the full hashes in [`NOTICE`](./NOTICE): ajvikram (`91cedfdc`, `9e1b56d5`), richard (`f9517548`) and AlxcBTW (`2572a87a`, `dddc9e7e`, `d239616e`).

### Both Kernels Recheck `slice_guard` (2026-12-25)
- **[`slice_guard`](./verified_libs/slice_guard/) is the first program at `Tier 2`.** A new job in CI takes its proofs from Gate 4, and trusts nothing else that the compiler made. On a machine of its own, it has both of AnTT's kernels check all of them, those of the standard library too, and compiles the proved code with the backend that is proved in AnTT. See the [audit log](./docs/audit_logs/2026-12-25-recheck-with-both-kernels.md).
- **New scripts**: [`recheck_verdicts.py`](./scripts/recheck_verdicts.py), and `check_verdicts.py --caches`, which leaves the proofs for it. The work is done by Rattle's own `bootstrap/recheck`, whose claims are now locked.

### Gate 3 Header Hardening (2026-12-25)
- **Closed C23 attribute, `__LINE__` divergence, nested-function, and ELF section/symbol gaps in [`run_c_suites.py`](./scripts/run_c_suites.py)**: Gate 3 now compiles the exact checked expansion (matching with and without sanitizers), builds headers on their own with `-std=c17 -pedantic-errors -Wtrampolines` (removing `__extension__`), and checks the resulting `.o` against a strict ELF section and symbol-type allowlist (`readelf -SW` / `-sW`). See the [audit log](./docs/audit_logs/2026-12-25-gate3-header-hardening.md).
- **Regression tests (`gate3_end_to_end.py`) expanded from 8 to 13**, covering every gap and verified against 11 deliberate weakenings of `run_c_suites.py`.

### Texts That AnTT Misread (2026-12-24)
- **AnTT could take a statement for another one**, and accepted "1 is 0" that way. The kernels can't notice, since they check only what AnTT hands them. No theorem of RattleX was affected. Four such faults were tried here and are closed, with tests in Gate 2. See the [audit log](./docs/audit_logs/2026-12-24-antt-readings.md).
- **Gate 2 refuses notation that is easily misread** in `rattlex_core` and in goals: operators and blocks of their own, `use *`, renamed imports, names such as `x+1`, a `⊥`, `+` or `Path` of their own, and characters that look like others. [`docs/DEVELOPING.md`](./docs/DEVELOPING.md#notation) has the rule. All present texts pass it.
- **Gate 1 sees an axiom behind a name such as `x--y`.** It took the rest of the line for a comment. Gate 2 did refuse such an axiom.
- **The fixes for `antt/` come from [Open Rattle](https://github.com/openrattleorg/rattle)**, another fork of the same upstream. [`NOTICE`](./NOTICE) has the full hashes.
  - manelsen and AlxcBTW: `package` and a block `«package»` are told apart (E302: `c357dcf1`, `47a81ebe`)
  - manelsen: a fixity in a `mutual` block for an operator from outside is refused (R89: `1a2efd7b`, `e1e4bbb8`), and so is one operator with two fixities (E172: `b3b025db`)
  - manelsen and noler-projects: a path that can't be read is an error (E291: `fb3ab8e2`, `814ad811`, `ad594c0a`)
  - Yassir-aykhlf: a check stops if it can't remove old results (C125: `5cb84d30`)
  - Akhtar shah and noler-projects: the kernel `proved` refuses counts of 2^32 or more (`91fbd90c`, `83297308`)
  - Mohammad Movahedi: shared values stay alive while they are written (`82894a16`)
  - Bhanu Prakash Bathini and noler-projects: an archive with two parts of one name is refused (`43780959`), sealed definitions are listed (`5bfe84dd`), and equal sets of reads are equal bytes (`8aa959e5`, `fc5e649e`)
  - Artem MELNYK: a char literal is exactly one char (`e12d9b5c`)
  - minchopa: a bool is written as 0 or 1 (`6331d99e`)

### Tests That Notice Mistakes (2026-12-23)
- **Of 50 mistakes planted in the code that Gate 3 tests, the old tests caught 31. The new ones catch all 50**, and all but the harmless ones of 1,229 more that a script made. See the [audit log](./docs/audit_logs/2026-12-23-planted-mistakes.md).
- **`safetensors` files now have a parser of their own (`KD-004`)**, [`safetensors_header.h`](./runtime/safetensors/safetensors_header.h), with no limit on tensors or names. It takes `__metadata__`, and refuses duplicate names and fields, bytes that belong to no tensor, and tensors that aren't aligned. It agrees with a second reader on 179,000 files, and reads the same tensors as the official library.
- **A wrong `mbind` call no longer passes for a missing feature (`KD-003`)**: the test looks at what is passed to the kernel, and reads back the policy that the kernel took. That showed that the wrapper dropped the last of the 64 nodes, which is fixed.
- **The Python bridge keeps Python's lock during a call (`KD-002`)**, so no other Python code can change a buffer, and builds its library in a private directory. Code that writes to a buffer without the lock, such as `readinto` in another thread, is still the caller's concern.

### First Machine-Code Proof (2026-12-23)
- **[`slice_guard`](./verified_libs/slice_guard/) is RattleX's first program that is proved down to machine code**: for every list of arguments, it ends and its exit status is what the model in `SliceGuard.antt` decides. Status 0 is only for two slices that are aligned, in range and share no byte. One proof kernel has checked it so far, and `Tier 1` and `Tier 2` ask for two, so its tier is still 0.5.
- **Gate 4** proves the standard library and all programs in `verified_libs/` with the bootstrapped compiler, and refuses wrong code, weaker claims, holes and axioms. So `.rt` code may be committed there now. See [RFC-0005](./rfcs/0005-machine-code-gate.md).
- **The C guard is tested against the proved program**: they agree on 6,000 cases, most of them at the edges.

### When a Change Needs an RFC (2026-12-23)
- **`GOVERNANCE.md` now says it itself** ([RFC-0004](./rfcs/0004-when-an-rfc-is-needed.md)): an RFC comes first if a change widens the rules for what counts. New theorems, repairs, and upstream fixes with a reproducer need none, but the last two may not make a gate or a proof kernel accept more. The rule can't be used to change itself.
- **`NORTH_STAR.md` and the manifesto no longer speak of a limit around 64 GiB.** The goals are the same.

### One Set of Rules for Contributors (2026-12-23)
- **`CONTRIBUTING.md` now has one table for all pull requests**: which need an RFC, who updates the lock files, and what a maintainer judges. It used to promise that some merge with no human approval, which `GOVERNANCE.md` rules out during `v0.x`.
- **Templates no longer ask for two maintainers**, since there is one. From `v1.0` on, Track 1 needs two.
- **Measured times**: building `antt` takes 4 to 7 minutes on GitHub's runners, not 1 to 3, and Gate 2 about a minute.
- **The readmes say which tasks can be started today**, and what the others wait for. The heap task texts no longer speak of a fixed limit of 64 GiB.

### Pending Goals, and No More Unchecked Proofs (2026-12-23)
- **A goal can be locked before it is proved**: `Goal.antt` in a task's `goal/` folder says what to prove, `GOALS.lock` locks its meaning, and a contributor writes only `Proof.antt`. The first goal is `ptr_to_slot` (`P1-01c`). See [RFC-0003](./rfcs/0003-pending-goals.md).
- **Proofs that no gate checks are refused**: an `.antt` or `.rt` file outside the checked places used to pass all gates, whatever it said, and four task cards asked for one. No locked theorem was affected.
- **One command checks all proofs**: `scripts/check_proofs.py`, for CI, task scripts and contributors. It fails if `antt` isn't built. The scripts of `P1-01b`, `P1-01c`, `P1-02a` and `P1-03a` could pass without a check of the proofs, and that of `P1-02b` with an empty folder.
- **Arithmetic in a `.spec` doesn't wrap**: RFC-0003 now says so. Read otherwise, the specs of `P1-01c` and `P1-02a` accept sizes that overflow to 0. The models never did.
- **Task cards**: they name the files that exist, and say when a contributor updates the lock files.

### Segment Layout Matches Its Spec (2026-12-23)
- **`SegmentLayout` (`P1-01c`) now states all of `valid_segment`**: a power-of-two block size and an aligned base were missing, and the segment could end at `2^64` itself. See [RFC-0002](./rfcs/0002-segment-layout.md).
- **`slot_ptr_aligned` is new, and `slot_ptr_no_overflow` now gives `< 2^64`**: `rattlex_core` has 40 substantive theorems.
- **The two goals for `ptr_to_slot` are final, and not proved yet.** The RFC shows that they fix every result of the function.

### Four Gate Bypasses Closed (2026-12-23)
- **Hidden words (`SEC-01`)**: Gate 1 no longer takes code after a block comment or a string for a comment, and also refuses Bazel's `unproved = [...]`.
- **Skipped Python tests (`SEC-02`)**: a file that shadows a module, committed bytecode, or tested code that exits can no longer pass for a success.
- **Skipped C tests (`SEC-04`)**: the new `scripts/run_c_suites.py` runs all C suites with one command. A header under test can't end the test, change its macros or reach outside itself. Gate 3 also runs these tests with sanitizers.
- **Unlocked files (`SEC-05`)**: `SPEC_LOCK.sha256` now covers governance and license files, all of `.github/`, `scripts/` and `skills/`, and every `AGENTS.md`, `CLAUDE.md` and `GEMINI.md`. Gate 1 refuses committed symbolic links, bytecode, build output and settings of AI tools.
- See the [audit log](./docs/audit_logs/2026-12-23-gate-bypasses.md) for the attacks, the tests and what isn't covered.

### Corrections to the Public Record (2026-12-23)
- **The compiler's own verdict is conditional, and now says so**: all 307 `//compiler:proved` tests pass, but the verdict of `//compiler/cli/rattle` covers its MIR, not its executable, and assumes 141 axioms about AnTT. This is upstream's design. `TRUST_LEDGER.md` now lists that interface in the TCB.
- **`62.89 GiB` isn't a fixed limit of the upstream heap**: repeated runs show that under `max_map_count = 65,530` any alternating pattern of large blocks can fail after about 65,520 blocks, and that the result varies from run to run.
- **Corrected capacities**: 209 GiB, 280 GiB, 1.12 TiB and 40 GiB are `204.7 GiB`, `273.4 GiB`, `1.07 TiB` and `39.06 GiB`. The [audit record](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#6-corrections-2026-12-23) lists every change, with the new evidence.

### Public Surface Lock (2026-12-23)
- **Closed the reworded-claim bypass of Gate 2 (`SEC-03`)**: `THEOREM_SIGNATURES.lock` now lists all 159 public names of `rattlex_core`, as `antt` itself reports them, and Gate 2 fails if one is added, removed or changed. Each name must also have a locked meaning: it is a locked theorem, or a locked theorem's statement uses it. The older check read source text and had to judge whether a declaration looked like a theorem, so `abbrev pub safe : {P : Type 0} → P → P` passed it. See [`docs/audit_logs/2026-12-23-public-surface-lock.md`](./docs/audit_logs/2026-12-23-public-surface-lock.md).
- **Private lemmas and modules no longer change the lock**: the lock on the number of declarations is gone, since the list of public names does its job. Instead, Gate 2 checks directly that `antt check` accepted everything, and its workflow step no longer hides a failure of `antt check` behind `| tee`.
- **Contributors can lock their own new theorems**: `check_theorem_signatures.py --update --add <theorem>` writes the entry, and a maintainer reviews the statement. No RFC is needed for that. See [`docs/DEVELOPING.md`](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition).
- **Gate 2 no longer relies on `SPEC_LOCK.sha256` alone for its settings**: it refuses a lock that asks for one kernel or for more native extensions.
- **New Gate 2 step**: `scripts/gate2_end_to_end.py` compiles attacks on the public surface with the real `antt` and checks that Gate 2 refuses them.

### Round-2 Red-Team Hardening (2026-12-22)
- **Closed remaining Track-1 / CODEOWNERS gaps (prompt-injection & test-hollowing defense)**: Added `AGENTS.md`, `CLAUDE.md`, `skills/`, `.github/`, `scripts/`, `**/verify_task.sh`, all 6 Gate-3 test suites, `antt/lib/`, `rattle/compiler/`, `rattle/bootstrap.sh`, `rattle/reference/`, and `rattle/bazel/` to both `.github/CODEOWNERS` and `scripts/check_assumptions.py` `PROTECTED_PREFIXES`, and locked AI instructions + Gate-3 test suites in `SPEC_LOCK.sha256` (27 locked files).
- **Eliminated CI filename argument injection (`proof-gate.yml`)**: Switched PR changed-file passing from unquoted `--changed-files $CHANGED` to NUL-delimited stdin (`git diff -z --name-only | check_assumptions.py --changed-files-nul`), made `--update-spec-lock` strictly mutually exclusive with verification flags, and added `--base-ref` `SPEC_LOCK.sha256` delta reporting.
- **Fixed dotfile stripping bug (`check_assumptions.py:408`)**: Replaced `raw.strip().lstrip("./")` (which stripped the leading `.` from `.github/CODEOWNERS`) with loop `removeprefix("./")` plus regression unit tests.
- **Completed `P1-02a` `SliceGuard.antt` validator proofs**: Strengthened `VerifiedSlice` to strict `< 2^64` (`ptr <= UINT64_MAX - byte_len`) and added executable `validate_slice` & `validate_disjoint_pair` with 7 new zero-axiom dual-kernel proofs (`validate_slice_ok_sound`, all 4 error-branch characterizations, `validate_slice_never_overlap`, and `validate_disjoint_pair_ok_sound`, bringing total to **39 substantive theorems + 2 boundary stubs** locked in `THEOREM_SIGNATURES.lock`).

### Proof-Gate & TCB Security Hardening (Track 1)
- **Closed theorem-hollowing bypass (`THEOREM_SIGNATURES.lock` + `scripts/check_theorem_signatures.py`)**: Gate 2 now verifies both the verbatim type statement AND the SHA-256 of every transitively referenced definition/record/datatype printed by `antt-core --kernel both --allow-native-ext nat --show` against `THEOREM_SIGNATURES.lock` (itself SHA-256 locked in `SPEC_LOCK.sha256` and `.github/CODEOWNERS`). Verified via live red-team tests that hollowing `distinct_slots_disjoint` to `base_addr ≡ base_addr` OR weakening `valid_range_bool` fails Gate 2 immediately while pure proof-body refactors still pass.
- **Protected the actual verification kernels & TCB**: Replaced nonexistent `/prover/` in `.github/CODEOWNERS` and `scripts/check_assumptions.py` with `/antt/kernels/`, `/antt/crates/`, `/antt/Cargo.{toml,lock}`, `/antt/rust-toolchain.toml`, `/rattle/logic/`, `/rattle/bootstrap/`, `/x86-model/`, `/THEOREM_SIGNATURES.lock`, and `/scripts/check_theorem_signatures.py`.
- **AnTT Rust test gate on `antt/` changes**: `.github/workflows/proof-gate.yml` now executes AnTT's deserialization & kernel `cargo test` suite whenever `antt/` changes or on binary cache miss.
- **Enforced Gate 3 as a mandatory branch protection check**: Added `Gate 3: Real-Kernel Differential & >128 GiB VMA Stress` to the GitHub `protect-main` Ruleset required checks (4/4: DCO + Gates 1–3) and wired `test_slice_guard.c` + `prototypes/ffi_guard_python_demo/test_adversarial_ffi.py` into Gate 3 CI.

### Formal Proofs & Spec Alignment (`verified_libs/rattlex_core/`)
- **`Bitmap64.antt` (`P1-01b`)**: Added recursive `live_count`, `find_free_below`, and `alloc_slot` definitions with 4 new zero-axiom dual-kernel proofs (`free_decreases_live_count`, `free_preserves_other_slots`, `alloc_slot_sound`, and `alloc_none_iff_full`), closing the missing `SPEC.spec` §§3–4 obligations.
- **`NumaModel.antt` (`P1-03a`)**: Fixed the 1-byte off-by-one boundary (`leb` → `ltb (r.addr + r.len) U64_LIMIT`, rejecting `addr + len == 2^64` in exact lockstep with `SPEC.spec` and `test_numa_kernel_diff.c`), added `u64_limit_range_rejected`, and added the matching `2^64` boundary case to `test_numa_kernel_diff.c` (now 265 cases).
- **Honest theorem vs boundary-stub accounting**: Explicitly separated **32 substantive zero-axiom theorems** from the **2 definitional `refl` boundary-assumption stubs** (`numa_hint_preserves_memory` for `ASM-003`, `readonly_mmap_preserves_view` for `ASM-002`) in `THEOREM_SIGNATURES.lock`, `TRUST_LEDGER.md`, and READMEs.

### Honest Naming, Documentation & Upstream VMA Math
- **Relocated unverified RLE prototype out of `verified_libs/zlib/`**: Moved the C RLE (`RXZ1`) + Python `memoryview` FFI-guard demo to `prototypes/ffi_guard_python_demo/` and `runtime/ffi_guard/guarded_rle_demo.c`, and added `verified_libs/README.md` demarcating verified AnTT modules vs unverified Gate 3 C harnesses.
- **Fixed broken Gate 2 CLI commands**: Replaced non-existent `antt check --project ...` in `README.md`, `README.zh-CN.md`, and `docs/DEVELOPING.md` with the exact working `(cd verified_libs/rattlex_core && ../../antt/target/debug/antt check src)` + `check_theorem_signatures.py` invocation.
- **Accurate upstream `alloc.rt` VMA math**: Updated `vma_128gib_stress.c`, `TRUST_LEDGER.md`, and READMEs to state the audited `rattle/library/heap/src/{size.rt,alloc.rt}` block-size math (`MAPPING_UNIT = 512 KiB`, `MAX_BLOCK = 252 KiB`: ~32 GiB at 512 KiB, ~64 GiB at 1 MiB, ~128 GiB at 2 MiB under `vm.max_map_count = 65,530`).

### Upstream AnTT Deserialization Hardening (`P0-04`, PR `#15`)
- Fixed upstream `anthropics/rattle` AnTT defects `#1446` (5 LEB128 decoders silently wrapping `2^64`/`2^128` to `0`), `#1451` (duplicate header singletons), and `#1452` (JSON `as u32` truncation), backed by regression tests in `antt/crates/` and `tests/soundness_regressions/fixed/P0-04-antt-deser-1446-1451-1452.md`.

---

## [v0.1-alpha] - 2026-12-21

First public alpha milestone establishing RattleX's open-source governance, automated three-gate verification CI, 29 dual-kernel formal theorems, 4 real-hardware/kernel suites, and verified zero-human-review Merge Queue workflow.

### Governance, Manifesto & Compliance (`P0-01`, `P0-02`, `P0-03`)
- Forked `anthropics/rattle` (`3237c149`) with full Apache-2.0 Section 4 compliance (preserved upstream `LICENSE` & `NOTICE`, archived upstream README to `docs/UPSTREAM_RATTLE_README.md`, added independent fork notice and `runtime/LLVM-EXCEPTION.txt`).
- Authored bilingual founding manifesto (`MANIFESTO.md`, `MANIFESTO.en.md`), `NORTH_STAR.md`, `BLUEPRINT.md`, `TRUST_LEDGER.md`, `CONTRIBUTING.md`, `docs/TASK_SLICING_GUIDE.md`, `skills/rattlex/SKILL.md`, and `rfcs/0001-target-machine-interface.md`.
- Created all 9 Phase 1 5-hour zero-discovery micro-task kits (`tasks/P1-01-arena-heap/`, `tasks/P1-02-ffi-guard/`, `tasks/P1-03-numa-hints/`), GitHub PR/Issue templates, and `CODEOWNERS`.
- Activated `protect-main` Ruleset, DCO Bot, and Merge Queue; verified end-to-end Track-2 zero-human-review auto-merge in **PR #1** (`350c8b0`).

### Gate 1: Cryptographic Spec Lock & Assumption Ledger
- Built `scripts/check_assumptions.py` + 12 unit tests (`scripts/test_check_assumptions.py`):
  - Enforces SHA-256 integrity of 17 frozen governance/spec/gate files via `SPEC_LOCK.sha256`;
  - Parses `ACTIVE` assumptions (`ASM-001`–`ASM-005`) from `TRUST_LEDGER.md`;
  - Blocks unregistered `axiom`/`assume`, AnTT `?hole`/`{! !}`, `sorry`/`admit`, `--unproved`, and Bazel `proved = False` in ~50 ms across a 59,151-file repository.

### Gate 2: Dual-Kernel AnTT Formal Verification (29 Zero-Axiom Theorems)
- Wired exact-hash binary caching for `antt` and `antt-core` (~21s total CI, ~2s verification) checking `verified_libs/rattlex_core/` with **`antt-core --kernel both --allow-native-ext nat`** (`judge` + Aeneas-verified `proved` kernel, zero custom axioms):
  - `Bitmap64.antt` (`P1-01b`, 7 theorems): disjointness, u64 bound, `alloc`/`free` round-trip.
  - `SegmentAddr.antt` (`P1-01c`, 3 theorems): aligned segment address bounds, zero wraparound, pairwise disjointness.
  - `SliceGuard.antt` (`P1-02a`, 3 theorems): tainted FFI slice bounds, indexing safety, disjointness symmetry.
  - `NumaModel.antt` (`P1-03a`, 4 theorems): whitelisted Linux `mbind` model and strict memory identity (`ASM-003`).
  - `SafeTensors.antt` (`P2-01` + `P2-03`, 6 theorems): 100 MB header DoS cap, read-only `mmap` pointer & element bounds, disjointness preservation, read-only view invariance (`ASM-002`).
  - `QuantMath.antt` (`P3-01` + `P3-02`, 6 theorems): parameterized `FP32`/`FP16`/`BF16`/`FP8` formats, `FP32 -> BF16` sign & exponent preservation, VNNI quad-MAC bound, 65,536-dim `i32` overflow-freedom, linear error induction, universal symbolic half-step quantization rounding error bound.

### Gate 3: Real-Kernel Differential, Stress & Adversarial Suites
- `runtime/arena_heap/bitmap64.h` + `test_bitmap64.c` (`P1-01a`, merged via PR #1): 5 boundary suites + 10,000-step randomized differential test.
- `models/diff_fuzz/test_numa_kernel_diff.c` (`P1-03b`): 264 real Linux `SYS_mbind` differential cases + 32 MiB byte-for-byte invariance check.
- `runtime/arena_heap/bench/vma_128gib_stress.c` (`P1-01d`): reproduces upstream `alloc.rt` 1.00 VMA/block fragmentation vs RattleX attribute-partitioned 64 MiB Arena pools (128 GiB live / 256 GiB cumulative mixed allocations, peak 1,049 VMAs < 4,096).
- `verified_libs/safetensors/test_safetensors_mmap.c` (`P2-01` + `P2-03`): zero-copy read-only `mmap` loader (`F32`/`BF16`/`F8_E4M3`), kernel `F_SEAL_WRITE` immutability check, and 8/8 malformed file security attacks rejected cleanly.
- `verified_libs/quant_kernels/test_quant_vnni_diff.c` (`P3-01` + `P3-02`): 10,000 `BF16` + 10,000 half-step rounding tests, 65,536-dim `i32` extreme zero-overflow check, and 1,000 random AVX2 / AVX-512-VNNI (`vpdpbusd`) bit-exact dot products.
