# Ten Programs That `bootstrap-af61b0992` (`2f959390…`) Still Proves Under Misleading Contracts (`KD-008`)

Each folder is a minimal reproducible example (MRE) live-verified against `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`) on 2026-12-26/27 (the four `let_…` ones on 2026-12-27, after the release of `v0.1.0`) for [`KD-008`](../../../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md). None of them is a proof for RattleX. Gate 4's tests (`gate4_end_to_end.py`) check that the compiler still accepts all ten, so they fail once a new compiler refuses one. Then `KD-008` needs an update.

- `single_cap/`: single-letter uppercase constant `Some N` proves for `Some(7)`.
- `lower_const/`: lowercase constant `Some limit` proves for `Some(7)`.
- `typo_second_arm/`: misspelled constructor `Non` in a non-first `elim` arm on standard-library `Option` proves for `Some(None)` (likewise `Nothing`; because `Option`'s declared AnTT constructors are lowercase `none`/`some`, whereas user-defined enums with capitalized unit variants such as `enum Color { Red, Green, Blue }` refuse `Gren` and `Grass` in any arm, including the 2nd arm).
- `result_typo_eror/`: misspelled constructor `Eror` in a non-first `elim` arm on standard-library `Result` proves for `Ok(Err(7))` (because `Result` has no unit/nullary constructor, so AnTT's `bare_constructor_near` and `all_capitals` checks do not trigger; the same applies to field-only user enums).
- `spec_rust_const/`: `Some LIMIT` inside `specs/Lib.antt` (where `const LIMIT: u8 = 5` is in `src/main.rt`, not in scope as an AnTT definition) proves for `Some(7)`.
- `spec_literal_u8/`: `Some 5u8` inside `specs/Lib.antt` proves for `Some(7)`.
- `let_limit/`: `let (LIMIT, _) = result in LIMIT ≡ result.0` proves for `(8, 9)`, where `const LIMIT: u8 = 5`. The compiler checks the patterns of an `elim`, but not those of a `let`, so `LIMIT` binds a fresh variable and the contract says that `result.0` equals itself. The same holds for the tuple pattern of a λ, as in `let f : ℕ × ℕ → Type 0 = λ (LIMIT , _). LIMIT ≡ result.0 in f result`.
- `let_literal_u8/`: the same with `1u8`.
- `let_rust_path/`: the same with `u8::MAX`.
- `let_enum_path/`: the same with `Color::Red`, which proves for `(Color::Blue, 9)`.
