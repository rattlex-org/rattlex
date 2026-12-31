# Unchecked Contract Pattern Forms (`KD-008`: 8/10 + Root `pub const` Closed in `bootstrap-682e71a06`, 2/10 Guarded by Gate 1/4)

- **RattleX**: `KD-008` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), tracked under [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **Upstream**: [`rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead`](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)
- **Reproducers**: [`docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/`](../../../docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/) (10 original cases) and [`docs/audit_logs/evidence/2026-12-30-kd008-pub-const/`](../../../docs/audit_logs/evidence/2026-12-30-kd008-pub-const/) (2 crate-root `pub const` cases)
- **Tested compilers**:
  - `v0.1` (`bootstrap-af61b0992`, `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`): accepted all 10 + 2 cases
  - `v0.2` (`bootstrap-682e71a06`, `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625`, [RFC-0008](../../../rfcs/0008-v0-2-compiler-for-gate-4.md)): **refuses 8 of 10 + both root `pub const` cases directly**; the 2 unreferenced private-constant cases (`single_cap/`, `lower_const/`) remain accepted by the compiler and are blocked by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`)

`KD-007` (PR `#31` + [RFC-0006](../../../rfcs/0006-new-compiler-for-gate-4.md)) closed multi-letter all-caps constants (`Some LIMIT`), literals (`1u8`), Rust paths (`u8::MAX`), and macro `$name` bindings in `.rt` contract `elim` (`↦`) patterns (plus `$name` in `let`/`λ`/`do` destructuring patterns). [RFC-0008](../../../rfcs/0008-v0-2-compiler-for-gate-4.md) extended `antt-elab` and `antt-facade` (pure Rust, zero `.rt` or `antt/kernels/proved/` changes) to directly close 8 of the 10 remaining `KD-008` forms plus crate-root `pub const` scalars/arrays, while Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`) enforces all 12 cases and the remaining §2.2 boundaries across `verified_libs/`, `specs/`, `claims/`, and `proofs/`:

| Reproducer | Pattern written | Actual return value | `2f959390…` (`v0.1`) | `7793d22c…` (`v0.2`) | Gate 1/4 (`check_contract_patterns.py`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `single_cap/` | `elim result [ Some N ↦ Unit {0} \| _ ↦ ⊥ ]` (private `const N: u8 = 5`) | `Some(7)` | Proved | **Still proved** (private constant not emitted into `types`) | **Refused** |
| `lower_const/` | `elim result [ Some limit ↦ Unit {0} \| _ ↦ ⊥ ]` (private `const limit: u8 = 5`) | `Some(7)` | Proved | **Still proved** (private constant not emitted into `types`) | **Refused** |
| `pub_single_cap/` | `elim result [ Some N ↦ Unit {0} \| _ ↦ ⊥ ]` (`pub const N: u8 = 5`) | `Some(7)` | Proved | **Refused** (`Project::share_roots`) | **Refused** |
| `pub_lower_const/` | `elim result [ Some limit ↦ Unit {0} \| _ ↦ ⊥ ]` (`pub const limit: u8 = 5`) | `Some(7)` | Proved | **Refused** (`Project::share_roots`) | **Refused** |
| `typo_second_arm/` | `elim result [ Some (Some _) ↦ ⊥ \| Non ↦ Unit {0} ]` (`Option<Option<u8>>`) | `Some(None)` | Proved | **Refused** (`strict_capital_patterns`) | **Refused** |
| `result_typo_eror/` | `elim result [ Ok (Ok _) ↦ ⊥ \| Eror ↦ Unit {0} ]` (`Result<Result<u8, u8>, u8>`) | `Ok(Err(7))` | Proved | **Refused** (`strict_capital_patterns`) | **Refused** |
| `spec_rust_const/` | In `specs/Lib.antt`: `elim x [ Some LIMIT ↦ Unit {0} \| _ ↦ ⊥ ]` (`const LIMIT: u8 = 5`) | `Some(7)` | Proved | **Refused** (`check_file_pattern`) | **Refused** |
| `spec_literal_u8/` | In `specs/Lib.antt`: `elim x [ Some 5u8 ↦ Unit {0} \| _ ↦ ⊥ ]` | `Some(7)` | Proved | **Refused** (`check_file_pattern`) | **Refused** |
| `let_limit/` | `let (LIMIT, _) = result in LIMIT ≡ result.0` (`const LIMIT: u8 = 5`) | `(8, 9)` | Proved | **Refused** (`BoundBy::Let`) | **Refused** |
| `let_literal_u8/` | `let (1u8, _) = result in 1u8 ≡ result.0` | `(8, 9)` | Proved | **Refused** (`BoundBy::Let`) | **Refused** |
| `let_rust_path/` | `let (u8::MAX, _) = result in u8::MAX ≡ result.0` | `(8, 9)` | Proved | **Refused** (`BoundBy::Let`) | **Refused** |
| `let_enum_path/` | `let (Color::Red, _) = result in Color::Red ≡ result.0` | `(Color::Blue, 9)` | Proved | **Refused** (`BoundBy::Let`) | **Refused** |

### Why 2 of 10 remain open in the compiler (RFC-0008 §2.2)

- **Unreferenced private scalar constants (`single_cap/`, `lower_const/`)**: `rattle/compiler/proving/prover/src/constants/scalars.rt` intentionally omits unreferenced private constants from `Rattle.<crate>.types` for incremental cache stability. Exporting them into `antt-facade` would require modifying proved `.rt` compiler code and adding a 142nd FFI axiom, so `RFC-0008` leaves these two cases (together with submodule constants, library second-step private functions/closures, hyphenated/comparison/primed pattern tokens such as `LIMIT-1`/`x=5`/`LIMIT'`, and standalone `claims/` files) enforced by Gate 1 / Gate 4's `scripts/check_contract_patterns.py`.
- **Lowercase constructor typos (e.g., `eror` on `Result`)**: Syntactically indistinguishable from ordinary lowercase pattern variables; both the compiler and `check_contract_patterns.py` accept them, so human reviewers must still read contracts carefully.

### Historical root cause in `bootstrap-af61b0992`

In `bootstrap-af61b0992`, `Replay` only recorded contract snippets containing `↦` and checked `BoundBy::Match` (missing `let`/`λ`/`do`), `antt-facade` did not check crate-owned `.antt` files (`specs/`, `lemmas/`, `proofs/`), and `antt-elab`'s `all_capitals` check skipped `Option` (whose `Prelude.antt` constructors are lowercase `none`/`some`) and field-only enums without unit variants (`Result`, `Wrap { A(u8), B(u8) }`). All three are now fixed in `bootstrap-682e71a06` (`RFC-0008`).
