# Ten `KD-008` Contract-Pattern Reproducers (`bootstrap-af61b0992` vs. `bootstrap-682e71a06`)

Each folder is a minimal reproducible example (MRE) originally live-verified as accepted by `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`) on 2026-12-26/27 for [`KD-008`](../../../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md). None of them is a proof for RattleX.

With the `v0.2` compiler [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06) (`7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625`, [`RFC-0008`](../../../../rfcs/0008-v0-2-compiler-for-gate-4.md)), the compiler directly **refuses 8 of the 10 cases** below, while the **2 unreferenced private-constant cases** (`single_cap/`, `lower_const/`) remain accepted by the compiler and are blocked by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`). Gate 4's tests (`gate4_end_to_end.py`) enforce both halves (8 refused by compiler, 2 still open in compiler, and all 10 refused by the gate check) and fail if a future compiler closes either remaining case so `KD-008` stays up to date.

- `single_cap/`: single-letter uppercase private constant `Some N` (`const N: u8 = 5`, unreferenced via `types.N`) — **still accepted by `7793d22c…`**, refused by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`). (Crate-root `pub const N` is refused by `7793d22c…`; see `../2026-12-30-kd008-pub-const/pub_single_cap/`.)
- `lower_const/`: lowercase private constant `Some limit` (`const limit: u8 = 5`, unreferenced via `types.limit`) — **still accepted by `7793d22c…`**, refused by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`). (Crate-root `pub const limit` is refused by `7793d22c…`; see `../2026-12-30-kd008-pub-const/pub_lower_const/`.)
- `typo_second_arm/`: misspelled constructor `Non` in a non-first `elim` arm on standard-library `Option` — **refused by `7793d22c…`** (previously proved for `Some(None)` on `2f959390…`).
- `result_typo_eror/`: misspelled constructor `Eror` in a non-first `elim` arm on standard-library `Result` — **refused by `7793d22c…`** (previously proved for `Ok(Err(7))` on `2f959390…`).
- `spec_rust_const/`: `Some LIMIT` inside `specs/Lib.antt` — **refused by `7793d22c…`** (previously proved for `Some(7)` on `2f959390…`).
- `spec_literal_u8/`: `Some 5u8` inside `specs/Lib.antt` — **refused by `7793d22c…`** (previously proved for `Some(7)` on `2f959390…`).
- `let_limit/`: `let (LIMIT, _) = result in LIMIT ≡ result.0` — **refused by `7793d22c…`** (previously proved for `(8, 9)` on `2f959390…`).
- `let_literal_u8/`: `let (1u8, _) = result in 1u8 ≡ result.0` — **refused by `7793d22c…`** (previously proved for `(8, 9)` on `2f959390…`).
- `let_rust_path/`: `let (u8::MAX, _) = result in u8::MAX ≡ result.0` — **refused by `7793d22c…`** (previously proved for `(8, 9)` on `2f959390…`).
- `let_enum_path/`: `let (Color::Red, _) = result in Color::Red ≡ result.0` — **refused by `7793d22c…`** (previously proved for `(Color::Blue, 9)` on `2f959390…`).
