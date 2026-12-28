# Public Audit Log: Contracts That Say Less Than They Read, and Four More Fixes for the Compiler (2026-12-25)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change to `rattle/`: five upstream bug fixes with reproducers. They only refuse more than before, so there is no RFC ([RFC-0004](../../rfcs/0004-when-an-rfc-is-needed.md)).

**The sources are fixed, but Gate 4 still uses the compiler of before.** It takes the one that RattleX released as `bootstrap-a88499978`, until RFC-0006 replaces it. So four of the five faults stay open as [`KD-007`](../../TRUST_LEDGER.md) until then, and a reviewer has to look for them. The fifth is in the standard library, which Gate 4 proves from its sources, so that fix counts at once.

> **2026-12-26/27 follow-up**: [RFC-0006](../../rfcs/0006-new-compiler-for-gate-4.md) replaced the Gate 4 compiler with [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) (`2f959390…`, zero-seed cold === incremental), wired all five evidence programs and all 289 `rattle/tests/errors/` into `scripts/gate4_end_to_end.py`, and closed `KD-007`. The remaining unchecked pattern cases listed below under *What it doesn't cover* (`let`/destructuring patterns in `.rt` contracts such as `let (LIMIT, _) = result in ...`, single-letter capitals like `Some N`, lower-case constants like `Some limit`, misspelled constructors in non-first arms of `Option`/`Result` or field-only enums like `Non`/`Nothing`/`Eror`, and `specs/` patterns referencing Rust constants or suffixed literals) remain openly tracked as **`KD-008`** in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md) with 10 live reproducers documented in [`known_fail/KD-008`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md).

## The problem

Four of them were in upstream's own lists of known bugs, and the second in an issue there (`anthropics/rattle#376`). Each was reproduced here with the compiler of Gate 4 (`b60672d0…`). The programs are in [`evidence/`](./evidence/2026-12-25-compiler-readings/).

| Fault | Example | Before | Now |
| :--- | :--- | :--- | :--- |
| A constant or a literal in a pattern of a contract | `elim result [ Some LIMIT ↦ … \| _ ↦ ⊥ ]` reads as "the result is `Some 5`". The function gives `Some 7`. | Proved | Refused |
| A macro's `$name` where a pair is taken apart | The clause reads as "the first part is 3", which is the macro's argument. The function gives 8. | Proved | Refused |
| Tokens after the name in a `builtin #` rule | A macro of any crate changes a variable of its caller, which it can't name otherwise | Compiled | Refused |
| `DerefMove` for a `&dyn` of one's own trait | Only the library may implement it, since the compiler can leave out calls of such a type's `deref` | Compiled | Refused |
| `Default` for tuples of 13 or more fields | A method call takes another impl than in Rust, and the program gives 1 where Rust gives 2 | 1 | 2 |

**The first is the one that matters most to RattleX.** A contributor's contract could look right in review and say nothing, and the proof would pass. `slice_guard` has no such clause: the fixed compiler accepts it unchanged, and the recheck holds its executable to a claim that is written in AnTT and not in Rattle.

## The fixes

They come from [Open Rattle](https://github.com/openrattleorg/rattle), another fork of the same upstream. [`NOTICE`](../../NOTICE) has the commits and authors, and each fix is a commit of its own here. The first needs two of theirs. The earlier one goes by the words in a pattern, so it refuses some good names and leaves out a constant that is imported. The later one asks AnTT which names a pattern binds.

`--weak-contracts`, which warns of a contract that holds for any result, is left for `v0.2`.

## Checks

These ran on 2 processors and 8 GiB of memory. The compiler `b60672d0…` built the fixed one, which then built itself twice.

- **Both builds of the fixed compiler by itself are the same file**, and so is the one that the old compiler built.
- **All 289 tests of `rattle/tests/errors` pass** with it. With the old compiler and the new library, the two for `builtin #` and `DerefMove` fail.
- **The 176 tests of `antt-facade` pass**, where the first two fixes are.
- **The theorems of all crates whose code changed are proved again** by the fixed compiler: `core`, `expansion` (macros) and `resolve` (names). In `antt`, only a comment changed. The rest of the standard library is proved too.
- **`slice_guard` comes out the same**, byte for byte (`5d2d857b…`), and agrees with `slice_guard.h` on 6,000 cases.
- **Gate 4 accepts the new sources with the compiler that it has now.** Its six attacks are refused as before, and `slice_guard` comes out the same there too.

**That build is no release.** This machine can't get the Rust version that the bootstrap pins, so it used Rust 1.97.0 and a musl library that was built by hand. Its hash (`1d76678d…`) will not be that of the released compiler. A machine with the pinned version has to repeat the bootstrap, and run all 307 tests of the compiler's proofs, before RFC-0006.

## What it doesn't cover

- **Contracts can still mislead in other ways.** The fix looks at names in capitals, at literals and at Rust paths only in `elim` (`↦`) arms of `.rt` clauses (`replay/terms.rs:447`, `replay/matching.rs:31`), not in `let` or `λ` destructuring patterns (live-reproduced for `let (LIMIT, _) = result in ...`, `let (1u8, _)`, `let (u8::MAX, _)`, `let (Color::Red, _)`, and `λ (LIMIT, _). ...`; `do` bindings are inferred to behave similarly from source but not live-tested — contrast with `$name`, which `positions.rs:64-85` checks in `↦` arms and `let`/`λ`/`do` destructuring patterns). A lower-case constant or a single capital also still binds a variable. For misspelled constructors in non-first `elim` arms, behavior depends on the **type**, not merely arm order: user-defined enums with capitalized variants and at least one unit variant (such as `enum Color { Red, Green, Blue }`) have uppercase typos like `Gren` or `Grass` refused in **any** arm (including the 2nd arm) via AnTT's `VariableLikeAConstructor` check; by contrast, standard-library `Option` (whose declared AnTT constructors are lowercase `none`/`some`), `Result` (which has no unit/nullary constructor), and field-only user enums allow non-first-arm typos such as `Non`, `Nothing`, or `Eror` to slip through and bind a variable. Finally, `specs/` files aren't checked by `antt-facade` (see [`KD-008`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md)). [Another list of upstream's](../../rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead) has the rest.
- **The front end has more known bugs.** [Upstream's list](../../rattle/docs/THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end) still has 66 entries.
- **No gate builds the compiler.** What is above was run by hand.
