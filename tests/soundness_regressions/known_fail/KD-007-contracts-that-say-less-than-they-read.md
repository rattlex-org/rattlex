# Contracts That Say Less Than They Read, and More Faults of the Compiler in Gate 4

- **RattleX**: `KD-007`, and [`#13`](https://github.com/rattlex-org/rattlex/issues/13) (`U1-02`)
- **Upstream**: on the lists of [contracts that mislead](../../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) and of [bugs in the front end](../../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) before this change, but for `dollar`, which is `anthropics/rattle#376`
- **Origin of the fixes**: [`NOTICE`](../../../NOTICE)
- **Details**: the [audit log](../../../docs/audit_logs/2026-12-25-compiler-readings.md)

**The sources are fixed. This stays here because Gate 4 uses a compiler from before,** `b60672d0…`, which still accepts the programs in [`evidence/`](../../../docs/audit_logs/evidence/2026-12-25-compiler-readings/):

| Program | What this compiler does | What the fixed one does |
| :--- | :--- | :--- |
| `limit`, `limit_imported` | Proves "the result is `Some 5`" of a function that gives `Some 7` | Refuses the pattern |
| `dollar` | Proves "the first part is 3" of a function that gives 8 | Refuses the pattern |
| `macro_tail.rt` | Lets a macro change its caller's variable: the program ends with 2 and not 1 | Refuses the macro |
| `deref_dyn.rt` | Accepts an impl that only the library may have | Refuses the impl |

A fifth, `tuple_default.rt`, was a fault of the standard library. Gate 4 proves that from its sources, so it is closed already.

RFC-0006 will replace the compiler. Then Gate 4 can run these programs as tests, and this file moves to `fixed/`.
