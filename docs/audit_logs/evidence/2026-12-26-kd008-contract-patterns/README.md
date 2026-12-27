# Six Programs That `bootstrap-af61b0992` (`2f959390…`) Still Proves Under Misleading Contracts (`KD-008`)

Each folder is a minimal reproducible example (MRE) live-verified against `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`) on 2026-12-26/27 for [`KD-008`](../../../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md). None of them is a proof for RattleX, and no gate checks this folder.

- `single_cap/`: single-letter uppercase constant `Some N` proves for `Some(7)`.
- `lower_const/`: lowercase constant `Some limit` proves for `Some(7)`.
- `typo_second_arm/`: misspelled constructor `Non` in a non-first `elim` arm on standard-library `Option` proves for `Some(None)` (likewise `Nothing`; because `Option`'s declared AnTT constructors are lowercase `none`/`some`, whereas user-defined enums with capitalized unit variants such as `enum Color { Red, Green, Blue }` refuse `Gren` and `Grass` in any arm, including the 2nd arm).
- `result_typo_eror/`: misspelled constructor `Eror` in a non-first `elim` arm on standard-library `Result` proves for `Ok(Err(7))` (because `Result` has no unit/nullary constructor, so AnTT's `bare_constructor_near` and `all_capitals` checks do not trigger; the same applies to field-only user enums).
- `spec_rust_const/`: `Some LIMIT` inside `specs/Lib.antt` (where `const LIMIT: u8 = 5` is in `src/main.rt`, not in scope as an AnTT definition) proves for `Some(7)`.
- `spec_literal_u8/`: `Some 5u8` inside `specs/Lib.antt` proves for `Some(7)`.
