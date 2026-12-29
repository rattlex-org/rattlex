# Audit Log: Second Batch of Seven Open Rattle AnTT Soundness Fixes

- **Date**: 2026-12-28 (updated 2026-12-29)
- **Baseline**: `v0.1.1` (`ef052cdb84f345cb582238f6ed0514f18671fa4d`)
- **Governance basis**: `GOVERNANCE.md` Principle 1 (verbatim Open Rattle attribution in `NOTICE`, `CHANGELOG.md`, and Apache-2.0 §4(b) file headers) & "When a Change Needs an RFC" -> Defect Fix #3 (Channel B fixes with reproducers; no RFC required).

## 1. Seven Fixes Imported

Each fix has a commit of its own, with the author, the date and the `Assisted-by` lines of the original. Where one joins several commits of Open Rattle, the date is that of the first. One commit of RattleX follows, with the documents. [`NOTICE`](../../NOTICE) lists all 21 commits (16 code commits plus 5 documentation/record commits):

| Fix | Area | Open Rattle Commits (Author) | Summary |
| :--- | :--- | :--- | :--- |
| **R101** | `antt-elab` (`scope/imports.rs`) | `dafec5cd2` (`manelsen`) | Requires a constructor's own declared name when importing through a type name. |
| **R111** | `antt-elab` (`scope/glob.rs`, `late_lines.rs`) | `216abe260`, `b9cc4b323` (`manelsen`) | Refuses a use path below the header whose first segment is shadowed by a glob row named like a library, as in the header. A line with an empty list brings nothing, and still goes by the glob's name. |
| **R131** | `antt-elab` (`scope/imports.rs`, `means.rs`) | `68af66f81`, `4d0149975` (`manelsen`) | Refuses unapplied mounted libraries behind applied module names. Modules inside such a library aren't covered, see section 3. |
| **E288** | `antt-elab` (`project.rs`) + `antt` CLI tests | `9e8d8637e`, `387be3645` (`manelsen`) | Refuses loading modules located beneath a second `antt-project.json` below a source root (including symlinked roots). |
| **E307** | `antt-elab` (`scope/decls.rs`) | `8400ea6c2` (`noler-projects`) | Stops `open … use *` in records from lending names declared or imported further down in the block. |
| **E269** | `antt-elab` (`scope/`, `matter/scope.rs`) | `b1e3fe658`, `c286a99f5` (merged `13bc932b3`), `7df0bb047` (`manelsen`) | Refuses infix module operators hidden behind a same-named type's member operator (including mounted libraries); moves [`E269`](../../tests/soundness_regressions/fixed/E269-antt-path-with-two-meanings.md) from `known_fail/` to `fixed/`. |
| **E280 / E281** | `antt-elab` (`fixity/barred.rs`, `lookup.rs`, `scope/`) | `f962c367b`, `8e68a10ea`, `233368354`, `61e2e2b7c`, `750c63efb` (`manelsen`) | Tracks barred operators across local, glob, `where`, and `mutual` scopes so texts are refused rather than silently re-read under another operator, built-in connective, or barred fixity. |

- **Intentionally omitted (`wire.rs`, `1126d99d5`)**: `antt/kernels/proved/kernel/src/wire.rs` belongs to the kernel crate translated by Charon/Aeneas and proved in Lean upstream (`antt/docs/kernel/proved.md`). Because overlong wire numbers already triggered an overflow panic (failing closed rather than accepting anything invalid), the maintainer decided to omit `wire.rs` from this batch so `antt/kernels/proved/{kernel,store,wide}/` remains byte-identical to upstream.
- **Explicitly deferred to `v0.3`**: `E190` (code conflict against `v0.1.1`; remains open in `antt/docs/soundness-record.md` and tracked in `TRUST_LEDGER.md`).
- **Error-code documentation**: Regenerated with `python3 antt/tools/codes-page/codes.py --write` (`Scope-a-c.md`, `Scope-d-l.md`) and verified with `codes.py --check`.
- **Scope of effect**: Takes effect immediately for **Gate 2** (`check_proofs.py`) and **Gate 4 Recheck** (`recheck_verdicts.py`). Gate 4's embedded compiler (`bootstrap-af61b0992`) will adopt these fixes in the upcoming `v0.2` bootstrap (`RFC-0008`).

## 2. Local Verification (Linux `7.0.0-48-generic`, `rustc 1.98.1`)

- **Gate 1**: `74/74` unit tests PASS (`2.709 s`); `check_assumptions.py --strict-tier2` PASS (`0` violations; `SPEC_LOCK.sha256` updated, 133 entries).
- **AnTT Rust suites** (`CARGO_PROFILE_DEV_OVERFLOW_CHECKS=true`, `--locked`):
  - `antt-bytes`, `antt-text`, `antt-tree`, `antt-values`, `antt-formats`, `antt-judge`, `antt-proved`: all PASS;
  - `antt-elab --lib`: **`6,347 passed; 0 failed; 43 ignored`** (including `blocks_scope`, `the_catalog_of_codes_has_what_the_tables_have`, and `tests::fixity::` `25 passed; 0 failed; 1 ignored`);
  - All 21 `antt-elab` integration test targets (5 existing + 16 new for `R101`, `R111`, `R131`, `E269`, `E280`/`E281`, `syntax_beside_an_operator`): all PASS;
  - `antt` CLI tests (`cli_project_of_the_working_directory` 13/13, `cli_source_alias` 1/1): all PASS;
  - `RUSTFLAGS="--cfg antt_second_reading" cargo check --locked -p antt-elab`: PASS.
- **Gate 2**:
  - `scripts/check_proofs.py`: PASS (`40 substantive theorems + 2 definitional boundary stubs`, 163 public names, both kernels `judge` + `proved`, zero axioms);
  - `scripts/gate2_end_to_end.py`: **`16/16` PASS** (`84.583 s`), including `test_e269_covered_module_operator_is_refused` and `test_the_second_batch_of_fixes`. The latter has a text for each of R101, R111, R131, E280, E281, E288 and E307. Verified that `v0.1.1`'s `antt` accepts all seven.
- **Gate 4 Recheck** (`scripts/recheck_verdicts.py` on `slice_guard`):
  - Passed on the r1 build (identical `antt-elab` and `antt-cli`, differing only in the now-reverted `wire.rs` commit; produced `slice_guard` SHA-256 `5b111f861d81899d6fe19d556c5a48b64e4395a50ec9c28f246dc80c2afaef63` and matched `slice_guard.h` on 16 examples + 6,000 cases). Not re-run locally after reverting `wire.rs` (`antt/kernels/proved/{kernel,store,wide}/` is now byte-identical to `v0.1.1`); CI runs Gate 4 Recheck on push.

## 3. What the Fixes Don't Cover

- **R131 is fixed for the library's root alone.** Behind `use lib.P zero as Q`, with a library mounted at `lib.P.seen`, `Q.seen.v` is refused now. `Q.seen.Sub.w` isn't, though `Sub` takes an instance that nobody gave, and AnTT looks one up at the place of use. Ordinary modules two steps below `Q` behave the same, with and without the fix. That is row E267 of the [record](../../antt/docs/soundness-record.md), which is still open. Gate 2 allows no such paths in `rattlex_core` and in pending goals.
- **Most rows stay open on purpose.** Of these faults, the record closes only E288 and E307. The others wait until somebody has tried to break their fixes. So its totals are now six open ways to a false statement and 61 open rows in which a text means something else than it says.
- **`antt/kernels/proved/{kernel,store,wide}/` is unchanged.** `wire.rs` (`1126d99d5`) was intentionally omitted per maintainer decision so the Lean-verified kernel crates stay byte-identical to upstream.
