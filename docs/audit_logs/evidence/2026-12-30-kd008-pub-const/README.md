# Two Root `pub const` Programs Refused by `bootstrap-682e71a06` (`KD-008`)

Each folder is a minimal reproducible example (MRE) of a crate-root `pub const` scalar constant written directly inside a pattern (`Some N`, `Some limit`), originally accepted by `bootstrap-af61b0992` (`2f959390…`).

The `v0.2` compiler [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06) (`7793d22c…`, [`RFC-0008`](../../../../rfcs/0008-v0-2-compiler-for-gate-4.md)) directly refuses both programs, and Gate 4 (`scripts/gate4_end_to_end.py`) plus Gate 1 / Gate 4's `scripts/check_contract_patterns.py` both enforce them in CI (whereas unreferenced private `const N` / `const limit` in `../2026-12-26-kd008-contract-patterns/{single_cap,lower_const}/` remain accepted by the compiler and guarded by Gate 1 / Gate 4).

- `pub_single_cap/`: crate-root `pub const N: u8 = 5;` matched as `Some N` in `ensures` — refused by `7793d22c…` (previously proved for `Some(7)` on `2f959390…`).
- `pub_lower_const/`: crate-root `pub const limit: u8 = 5;` matched as `Some limit` in `ensures` — refused by `7793d22c…` (previously proved for `Some(7)` on `2f959390…`).
