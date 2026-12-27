# Unchecked Contract Pattern Forms Still Accepted by `bootstrap-af61b0992` (`KD-008`)

- **RattleX**: `KD-008` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), tracked under [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **Upstream**: [`rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead`](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)
- **Reproducers**: [`docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/`](../../../docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/)
- **Tested compiler**: `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`)

`KD-007` (PR `#31` + [RFC-0006](../../../rfcs/0006-new-compiler-for-gate-4.md)) closed multi-letter all-caps constants (`Some LIMIT`), literals (`1u8`), Rust paths (`u8::MAX`), and macro `$name` bindings in `.rt` contract `elim` (`↦`) patterns (plus `$name` in `let`/`λ`/`do` destructuring patterns). The 10 remaining forms below were live-reproduced against the new `2f959390…` compiler on 2026-12-26/27 and **still prove false-reading contracts**:

| Reproducer | Pattern written | Actual return value | `2f959390…` `rattle theorem` result |
| :--- | :--- | :--- | :--- |
| `single_cap/` | `elim result [ Some N ↦ Unit {0} \| _ ↦ ⊥ ]` (`const N: u8 = 5`) | `Some(7)` | **Proved** (`N` is a single capital, so `matching.rs` treats it as a fresh variable) |
| `lower_const/` | `elim result [ Some limit ↦ Unit {0} \| _ ↦ ⊥ ]` (`const limit: u8 = 5`) | `Some(7)` | **Proved** (`limit` is lowercase, so it binds a fresh variable) |
| `typo_second_arm/` | `elim result [ Some (Some _) ↦ ⊥ \| Non ↦ Unit {0} ]` (`Option<Option<u8>>`) | `Some(None)` | **Proved** (`Option`'s declared AnTT constructors in `Prelude.antt` are lowercase `none`/`some` re-exported `as None`/`Some`, so `Non` and `Nothing` bypass AnTT's capitalized-constructor check in non-first arms and match `Some(None)`) |
| `result_typo_eror/` | `elim result [ Ok (Ok _) ↦ ⊥ \| Eror ↦ Unit {0} ]` (`Result<Result<u8, u8>, u8>`) | `Ok(Err(7))` | **Proved** (`Result` has no nullary/unit constructor in `Prelude.antt`, so `directory.rs`'s `bare_constructor_near` and `all_capitals` checks do not trigger; `Eror` binds a fresh variable matching `Ok(Err(7))`) |
| `spec_rust_const/` | In `specs/Lib.antt`: `elim x [ Some LIMIT ↦ Unit {0} \| _ ↦ ⊥ ]` (`const LIMIT: u8 = 5` in `src/main.rt`) | `Some(7)` | **Proved** (`antt-facade` does not inspect `specs/`, and `LIMIT` is not an in-scope AnTT definition there; if `LIMIT` *is* defined in `specs/Lib.antt`, AnTT itself refuses it) |
| `spec_literal_u8/` | In `specs/Lib.antt`: `elim x [ Some 5u8 ↦ Unit {0} \| _ ↦ ⊥ ]` | `Some(7)` | **Proved** (`5u8` is parsed as an identifier in `specs/Lib.antt` and binds a fresh variable) |
| `let_limit/` | `let (LIMIT, _) = result in LIMIT ≡ result.0` (`const LIMIT: u8 = 5`) | `(8, 9)` | **Proved** (`replay/terms.rs:447` only records snippets containing `↦`, and `replay/matching.rs:31` only checks `BoundBy::Match`, so `let` destructuring patterns are not checked and `LIMIT` binds a fresh variable) |
| `let_literal_u8/` | `let (1u8, _) = result in 1u8 ≡ result.0` | `(8, 9)` | **Proved** (`1u8` is parsed as an identifier in an AnTT `let` pattern and binds a fresh variable) |
| `let_rust_path/` | `let (u8::MAX, _) = result in u8::MAX ≡ result.0` | `(8, 9)` | **Proved** (`u8::MAX` is parsed as a single identifier in an AnTT `let` pattern and binds a fresh variable) |
| `let_enum_path/` | `let (Color::Red, _) = result in Color::Red ≡ result.0` | `(Color::Blue, 9)` | **Proved** (`Color::Red` is parsed as a single identifier in an AnTT `let` pattern and binds a fresh variable; writing `result.0 ≡ types.LIMIT` as a control is refused) |

### Why `let` destructuring patterns bypass `KD-007`

In [`rattle/compiler/antt-facade/src/replay/terms.rs:447-449`](../../../rattle/compiler/antt-facade/src/replay/terms.rs#L447-L449), `Replay` only pushes a contract snippet into `texts_with_cases` when `snippet.text.contains('↦')`, and [`rattle/compiler/antt-facade/src/replay/matching.rs:31`](../../../rattle/compiler/antt-facade/src/replay/matching.rs#L31) only inspects bindings with `it.by == BoundBy::Match`. By contrast, the macro `$name` check in [`rattle/compiler/antt-facade/src/positions.rs:64-85`](../../../rattle/compiler/antt-facade/src/positions.rs#L64-L85) explicitly covers both `patterns_in` (`↦`) and `taken_apart_in` (tuple/record destructuring in `let`, `λ`, and `do`). Because `check_matches` omits destructuring binders, constants, suffixed literals, and Rust/enum paths inside `let (...) = ... in ...` silently bind fresh variables even in `.rt` files.

### Why misspelled constructors depend on type (not arm order alone)

Verified live against `2f959390…` and confirmed in [`antt/crates/antt-elab/src/directory.rs`](../../../antt/crates/antt-elab/src/directory.rs), [`antt/crates/antt-elab/src/nearest.rs`](../../../antt/crates/antt-elab/src/nearest.rs), and [`rattle/logic/generated/src/Prelude.antt`](../../../rattle/logic/generated/src/Prelude.antt):

| Type | First `elim` arm | Later `elim` arm |
| :--- | :--- | :--- |
| Standard-library `Option` (`none`/`some` in `Prelude.antt`) | Refused (`Non`) | **Some pass** (`Non`, `Nothing`) because `none` is declared lowercase (breaking both the 2–3-char capitalized edit check and `all_capitals`); `Nonee` (5 chars, 1 case-folded edit from `none`) is refused |
| Standard-library `Result` (`Ok`/`Err`, both take a field) | Refused (`Eror`) | **Pass** (`Eror`) because `Result` has no bare/unit constructor (`is_bare() == false`), so neither `bare_constructor_near` nor `all_capitals` triggers |
| User enum with capitalized variants and ≥ 1 unit variant (e.g. `enum Color { Red, Green, Blue }`) | Refused (`Gren`) | **Refused** for any unused ≥ 2-char capitalized name (`Gren`, `Grass`), and for lowercase names near a variant (`gren`); unrelated lowercase names (`grass`) bind a variable |
| Field-only user enum with no unit variant (e.g. `enum Wrap { A(u8), B(u8) }`) | Refused (`Baa`) | **Pass** (`Baa`), for the same reason as `Result` (`is_bare() == false`) |

`verified_libs/slice_guard/` does not use any of these patterns. Reviewers of `.rt` contracts and `specs/` must continue checking for them until `v0.2` introduces `--weak-contracts` and further front-end checks.
