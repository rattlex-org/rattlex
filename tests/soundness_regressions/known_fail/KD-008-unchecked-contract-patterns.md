# Unchecked Contract Pattern Forms Still Accepted by `bootstrap-af61b0992` (`KD-008`)

- **RattleX**: `KD-008` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), tracked under [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **Upstream**: [`rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead`](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)
- **Reproducers**: [`docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/`](../../../docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/)
- **Tested compiler**: `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`)

`KD-007` (PR `#31` + [RFC-0006](../../../rfcs/0006-new-compiler-for-gate-4.md)) closed multi-letter all-caps constants (`Some LIMIT`), literals (`1u8`), Rust paths (`u8::MAX`), and macro `$name` bindings in `.rt` contract patterns. The remaining forms below were live-reproduced against the new `2f959390…` compiler on 2026-12-26/27 and **still prove false-reading contracts**:

| Reproducer | Pattern written | Actual return value | `2f959390…` `rattle theorem` result |
| :--- | :--- | :--- | :--- |
| `single_cap/` | `elim result [ Some N ↦ Unit {0} \| _ ↦ ⊥ ]` (`const N: u8 = 5`) | `Some(7)` | **Proved** (`N` is a single capital, so `matching.rs` treats it as a fresh variable) |
| `lower_const/` | `elim result [ Some limit ↦ Unit {0} \| _ ↦ ⊥ ]` (`const limit: u8 = 5`) | `Some(7)` | **Proved** (`limit` is lowercase, so it binds a fresh variable) |
| `typo_second_arm/` | `elim result [ Some (Some _) ↦ ⊥ \| Non ↦ Unit {0} ]` (`Option<Option<u8>>`) | `Some(None)` | **Proved** (`Option`'s declared AnTT constructors in `Prelude.antt` are lowercase `none`/`some` re-exported `as None`/`Some`, so `Non` and `Nothing` bypass AnTT's capitalized-constructor check in non-first arms and match `Some(None)`) |
| `result_typo_eror/` | `elim result [ Ok (Ok _) ↦ ⊥ \| Eror ↦ Unit {0} ]` (`Result<Result<u8, u8>, u8>`) | `Ok(Err(7))` | **Proved** (`Result` has no nullary/unit constructor in `Prelude.antt`, so `directory.rs`'s `bare_constructor_near` and `all_capitals` checks do not trigger; `Eror` binds a fresh variable matching `Ok(Err(7))`) |
| `spec_rust_const/` | In `specs/Lib.antt`: `elim x [ Some LIMIT ↦ Unit {0} \| _ ↦ ⊥ ]` (`const LIMIT: u8 = 5` in `src/main.rt`) | `Some(7)` | **Proved** (`antt-facade` does not inspect `specs/`, and `LIMIT` is not an in-scope AnTT definition there; if `LIMIT` *is* defined in `specs/Lib.antt`, AnTT itself refuses it) |
| `spec_literal_u8/` | In `specs/Lib.antt`: `elim x [ Some 5u8 ↦ Unit {0} \| _ ↦ ⊥ ]` | `Some(7)` | **Proved** (`5u8` is parsed as an identifier in `specs/Lib.antt` and binds a fresh variable) |

### Why misspelled constructors depend on type (not arm order alone)

Verified live against `2f959390…` and confirmed in [`antt/crates/antt-elab/src/directory.rs`](../../../antt/crates/antt-elab/src/directory.rs) and [`rattle/logic/generated/src/Prelude.antt`](../../../rattle/logic/generated/src/Prelude.antt):

- **First `elim` arm (any type)**: AnTT always requires a constructor applied to patterns in the first arm, so bare typos (`Gren`, `Non`, `Eror`) in the 1st arm are refused.
- **User-defined enums with capitalized variants and at least one unit variant** (e.g., `enum Color { Red, Green, Blue }`): unused ≥2-character capitalized misspelled names (such as `Gren` or `Grass`) are **refused in ANY arm, including the 2nd arm**, because AnTT emits `VariableLikeAConstructor` (`all_capitals` + `bare_constructor_near`), which `antt-facade` promotes to a hard error.
- **Standard-library `Option` and `Result`, and field-only user enums** (e.g., `enum Wrap { A(u8), B(u8) }`): in non-first arms, misspelled names like `Non`, `Nothing` (`Option`, declared lowercase `none`/`some`), `Eror` (`Result`, no unit variant), and `Baa` (`Wrap`, no unit variant) do **not** trigger `VariableLikeAConstructor` and silently bind a fresh catch-all variable.

`verified_libs/slice_guard/` does not use any of these patterns. Reviewers of `.rt` contracts and `specs/` must continue checking for them until `v0.2` introduces `--weak-contracts` and further front-end checks.
