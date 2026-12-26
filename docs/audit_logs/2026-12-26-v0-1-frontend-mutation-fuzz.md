# Public Audit Log: `v0.1` Targeted `.rt` Frontend Differential & Mutation Fuzz Gate (`slice_guard`, 2026-12-26)

Per [`BLUEPRINT.md`](../../BLUEPRINT.md#三小版本发版前置硬检查项把上游审计压力平摊到每个小版本) Section 3 and [Issue `#13`](https://github.com/rattlex-org/rattlex/issues/13), every `v0.1`–`v0.3` release runs a targeted `.rt` frontend differential and mutation check on the `.rt` modules landed in that phase before cutting the release tag. For `v0.1`, the sole landed RattleX `.rt` program is [`verified_libs/slice_guard/`](../../verified_libs/slice_guard/) (`Tier 2`).

## Environment & Reproduction

- **Compiler**: [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) (`build/rattle` SHA-256 `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`, cold === incremental)
- **Harness**: [`scripts/fuzz_slice_guard_frontend.py`](../../scripts/fuzz_slice_guard_frontend.py)
- **Deterministic seed**: `20261226`
- **Command**:
  ```bash
  python3 -I scripts/fuzz_slice_guard_frontend.py \
    --work ~/.cache/rattlex-verdicts \
    --seed 20261226 \
    --diff-cases 2500
  ```

## Results (`ALL PASS`, 0 crashes / 0 soundness escapes / 0 differential mismatches)

| Phase | Scope | Result | Duration (warm stdlib cache) |
| :--- | :--- | :--- | :---: |
| **Phase 1A: Code Frontend Crash/ICE Fuzzing** | **160 deterministic mutations** of `slice_guard/src/{main,guard}.rt` (30 lexer/invalid-UTF-8/truncation/deep-nesting, 30 parser/macro/attribute, 40 name-resolution/typeck/borrowck/MIR, 60 seeded random line/token mutations) via `rattle interface` and `rattle object --baseline` | **0 crashes, 0 Rust panics/ICEs, 0 timeouts** (`127` refused cleanly with exit `1`; `33` benign or proof-deferred accepted with exit `0`) | 2.4s |
| **Phase 1B: Contract & Ghost Elaborator Fuzzing** | **20 deterministic mutations** inside `ensures`, `requires`, and `ghost` blocks (empty/unbalanced blocks, invalid UTF-8, deep parens/lambdas, unknown operators, huge numerals, `?hole`, `axiom`, `use *`, `«LIMIT»`, `-1`) run through `rattle theorem` (`antt-facade` + AnTT) | **0 crashes, 0 panics/ICEs** (`19` refused cleanly; `1` expected accept: `deep_parens_128_in_ensures`, valid balanced parentheses around the unchanged contract) | 28.5s |
| **Phase 2: Compilable Semantic, UB/Termination & `KD-007` Soundness Mutations** | **26 surgical mutations** (9 `guard.rt` boundary flips, 9 `main.rt` decimal parser/CLI flips, 4 UB/OOB/shift-overflow/div-by-zero/non-termination mutations, 4 `KD-007` misleading contract patterns injected into `slice_guard`: `Ok SAFE`, `Some 0u64`, `Some u64::MAX`, macro `$name`) | **26 / 26 mechanically verified to compile via `rattle object --baseline` (exit `0`, zero syntax/type typos)**, and **26 / 26 cleanly refused by `rattle theorem`** (all 4 `KD-007` attacks matched exact `would match anything in a pattern` diagnostics) | 44.0s |
| **Phase 3: Triple-Differential Execution** | **2,600 fresh-seed inputs** (`2,500` random/boundary 8-`u64` slice pairs + `100` malformed/leading-zero/overflow/non-UTF-8 raw-byte CLI argv cases) comparing proved `slice_guard` verdict binary (`5d2d857b…`) vs. unproved `rattle build` baseline binary vs. C `runtime/ffi_guard/slice_guard.h` | **2,600 / 2,600 exact matches (`0` mismatches)** across all 8 exit codes `0..7` (`0: 234`, `1: 656`, `2: 342`, `3: 336`, `4: 561`, `5: 77`, `6: 297`, `7: 97`) | 10.3s |

## Batch 1 Upstream Defect Burn-Down Summary (`v0.1` Gate)

Together with PR `#28` (12 upstream AnTT soundness fixes), PR `#31` (5 upstream Rattle compiler & stdlib fixes), and PR `#32` (`RFC-0006` switching Gate 4 to `bootstrap-af61b0992` with 5 `KD-007` reproducers and all 289 `rattle/tests/errors/` enforced in CI), Batch 1 upstream burn-down for `v0.1` is closed, closing [Issue `#13`](https://github.com/rattlex-org/rattlex/issues/13).

## Honest Scope Limits (What This Does NOT Claim)

- This is a **targeted, deterministic mutation and triple-differential gate for `slice_guard`**, not exhaustive coverage-guided fuzzing of the entire Rattle compiler.
- Upstream's front-end bug list ([`THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end`](../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end)) still contains 66 open items, and remaining unchecked contract pattern forms (`Some N`, `Some limit`, later-arm misspelled nullary constructors such as `Non`, and `specs/` patterns referencing Rust constants or literals) remain openly tracked as **`KD-008`** in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md) and [`tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md).
