# Unchecked Contract Pattern Forms Still Accepted by `bootstrap-af61b0992` (`KD-008`)

- **RattleX**: `KD-008` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), tracked under [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **Upstream**: [`rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead`](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)
- **Reproducers**: [`docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/`](../../../docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/)
- **Tested compiler**: `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`)

`KD-007` (PR `#31` + [RFC-0006](../../../rfcs/0006-new-compiler-for-gate-4.md)) closed multi-letter all-caps constants (`Some LIMIT`), literals (`1u8`), Rust paths (`u8::MAX`), and macro `$name` bindings in `.rt` contract patterns. The remaining forms below were live-reproduced against the new `2f959390…` compiler on 2026-12-26 and **still prove false-reading contracts**:

| Reproducer | Pattern written | Actual return value | `2f959390…` `rattle theorem` result |
| :--- | :--- | :--- | :--- |
| `single_cap/` | `elim result [ Some N ↦ Unit {0} \| _ ↦ ⊥ ]` (`const N: u8 = 5`) | `Some(7)` | **Proved** (`N` is a single capital, so `matching.rs` treats it as a fresh variable) |
| `lower_const/` | `elim result [ Some limit ↦ Unit {0} \| _ ↦ ⊥ ]` (`const limit: u8 = 5`) | `Some(7)` | **Proved** (`limit` is lowercase, so it binds a fresh variable) |
| `typo_second_arm/` | `elim result [ Some (Some _) ↦ ⊥ \| Non ↦ Unit {0} ]` | `Some(None)` | **Proved** (`Non` in a non-first arm binds a fresh variable matching `Some(None)` too; note that first-arm misspelled constructors such as `Gren` or `Grass` **are** refused by AnTT) |
| `spec_rust_const/` | In `specs/Lib.antt`: `elim x [ Some LIMIT ↦ Unit {0} \| _ ↦ ⊥ ]` (`const LIMIT: u8 = 5` in `src/main.rt`) | `Some(7)` | **Proved** (`antt-facade` does not inspect `specs/`, and `LIMIT` is not an in-scope AnTT definition there; if `LIMIT` *is* defined in `specs/Lib.antt`, AnTT itself refuses it) |
| `spec_literal_u8/` | In `specs/Lib.antt`: `elim x [ Some 5u8 ↦ Unit {0} \| _ ↦ ⊥ ]` | `Some(7)` | **Proved** (`5u8` is parsed as an identifier in `specs/Lib.antt` and binds a fresh variable) |

`verified_libs/slice_guard/` does not use any of these patterns. Reviewers of `.rt` contracts and `specs/` must continue checking for them until `v0.2` introduces `--weak-contracts` and further front-end checks.
