# Two Root `pub const` Programs That `bootstrap-af61b0992` Proves Under Misleading Contracts (`KD-008`)

Each folder is a minimal reproducible example (MRE) of a crate-root `pub const` scalar constant written directly inside a pattern (`Some N`, `Some limit`), verified against `bootstrap-af61b0992` (`2f959390…`, accepted) and Gate 1 / Gate 4's `scripts/check_contract_patterns.py` (refused).

The `v0.2` compiler (`RFC-0008`) refuses both programs directly (whereas unreferenced private `const N` / `const limit` in `../2026-12-26-kd008-contract-patterns/{single_cap,lower_const}/` remain guarded by Gate 1 / Gate 4).

- `pub_single_cap/`: crate-root `pub const N: u8 = 5;` matched as `Some N` in `ensures`, which `bootstrap-af61b0992` proves for `Some(7)`.
- `pub_lower_const/`: crate-root `pub const limit: u8 = 5;` matched as `Some limit` in `ensures`, which `bootstrap-af61b0992` proves for `Some(7)`.
