# Contracts That Say Less Than They Read, and More Faults of the Compiler in Gate 4

- **RattleX**: `KD-007` (Closed via [RFC-0006](../../../rfcs/0006-new-compiler-for-gate-4.md)), PR `#31`, and [`#13`](https://github.com/rattlex-org/rattlex/issues/13) (`U1-02`)
- **Upstream**: on the lists of [contracts that mislead](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) and of [bugs in the front end](../../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) before PR `#31`, except `dollar`, which is `anthropics/rattle#376`
- **Origin of the fixes**: [`NOTICE`](../../../NOTICE) lists all six Open Rattle commits and authors
- **Details**: the [audit log](../../../docs/audit_logs/2026-12-25-compiler-readings.md) and [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992)

**Closed.** Commit `af61b0992` (containing PR `#28` and PR `#31`) passed a full single-shot incremental + zero-seed cold bootstrap (`build/rattle` SHA-256 `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`, bit-identical across `image` and `stage2..5`), `307/307` compiler proof tests, `289/289` error tests, and `13/13` `antt-facade` test suites. RFC-0006 switched Gate 4 to this compiler and wired all five reproducers in [`evidence/`](../../../docs/audit_logs/evidence/2026-12-25-compiler-readings/) plus all 289 tests of `rattle/tests/errors/` into [`scripts/gate4_end_to_end.py`](../../../scripts/gate4_end_to_end.py).

| Program | Old compiler (`b60672d0…`) | New compiler (`2f959390…`) enforced in Gate 4 |
| :--- | :--- | :--- |
| `limit`, `limit_imported` | Proved "the result is `Some 5`" of a function that gives `Some 7` | Refused (`test_compiler_readings_reproducers`) |
| `dollar` | Proved "the first part is 3" of a function that gives 8 | Refused (`test_compiler_readings_reproducers`) |
| `macro_tail.rt` | Let a macro change its caller's variable (`exit 2` instead of `1`) | Refused (`test_compiler_readings_reproducers`) |
| `deref_dyn.rt` | Accepted an external `impl DerefMove` for `&dyn` | Refused (`test_compiler_readings_reproducers`) |
| `tuple_default.rt` | Returned `1` instead of Rust's `2` for 13-element tuples | Returns `2` (`test_compiler_readings_reproducers`) |

Remaining unchecked contract pattern forms (single-letter capitals such as `Some N`, lower-case constants such as `Some limit`, misspelled constructors in non-first arms of `Option`/`Result` or field-only enums such as `Non`/`Nothing`/`Eror`, and `specs/` patterns referencing Rust constants or suffixed literals) stay openly tracked as **`KD-008`** in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md) with live MREs in [`known_fail/KD-008-unchecked-contract-patterns.md`](../known_fail/KD-008-unchecked-contract-patterns.md).
