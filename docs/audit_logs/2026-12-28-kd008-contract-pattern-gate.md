# Audit Log: Gate 1 / Gate 2 / Gate 4 Checks Refusing `KD-008` Misleading Contract Patterns

- **Date**: 2026-12-28 (updated 2026-12-29)
- **Baseline**: `v0.1.1` (`ef052cdb84f345cb582238f6ed0514f18671fa4d`)
- **Governance basis**: `GOVERNANCE.md` ("When a Change Needs an RFC" -> Repair #2: closing a hole in a gate requires no RFC and leaves a public record in `docs/audit_logs/`).

## 1. Gap Addressed

The `v0.1.1` Gate 4 compiler (`bootstrap-af61b0992`) accepts misleading pattern binders documented in [`KD-008`](../../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md):

1. Single-letter uppercase constants (`Some N`) and lowercase constants (`Some limit`, including `use ... as` aliases) in `elim` arms;
2. Misspelled constructors in non-first arms of `Option`/`Result` and field-only enums (`Non`, `Eror`, `Nothing`), or variants from a different enum (`Error` in a `Result` match);
3. Constants, suffixed/negative/char literals, and Rust/enum paths in `let`, `λ`, `do`, and `(LIMIT : ℕ) × ...` quantifier binders, as well as contracts inside `ghost` fields, `canceled`, `prove!`, `requires*`, and `ensures*`;
4. Unscoped constants and Rust-style literals inside `specs/*.antt` (including indented `where` and `mod` blocks), `proofs/Guarantee.antt`, and `rattle/bootstrap/recheck/claims/*.antt`, which `rattle/compiler/antt-facade/` does not inspect.

In addition, in `verified_libs/rattlex_core/` and pending `Goal.antt` files, `antt check` prints a warning (`warning: this pattern binds a variable ...`) for constructor-like, definition-like, or dear-type pattern variables while still exiting `0`, so Gate 2 previously ignored that warning.

Because `rattle/bootstrap/recheck/claims/` and `proofs/Guarantee.antt` cite `specs/` directly, keeping gate-level coverage over `specs/` and `claims/` remains necessary even after the planned `v0.2` compiler fix closes `.rt` contracts inside `antt-facade`.

## 2. Mechanism Added

### Word-Level and Match-Family Scanner (`scripts/check_contract_patterns.py`)

In AnTT and Rattle contracts, an unrecognized word or Rust-style literal is refused everywhere except where it binds a variable. Rather than enumerating every syntactic pattern position, [`scripts/check_contract_patterns.py`](../../scripts/check_contract_patterns.py) scans every unqualified AnTT word across all `.rt` AnTT clauses, `specs/**/*.antt`, `proofs/Guarantee.antt`, and `rattle/bootstrap/recheck/claims/*.antt`:

- **Clause extraction** mirrors `Finder::pass` in `rattle/compiler/syntax/expand/src/antt_text.rt` (`requires`/`requires*`, `ensures`/`ensures*`, `always`, `canceled`, `panics_only_if`, `spec`, `total_if`, `for "..."`, `ghost`, `ghost name :`, `ghost name =`, `prove!`, and `= { ... }`) using AnTT's own brace/comment/literal rules to locate matching `}`.
- **AnTT lexing** mirrors `antt/crates/antt-elab/src/token.rs` (nested `{- ... -}` block comments, `--` line comments only after delimiters/whitespace other than `«`, single-line `"..."` strings, `b'...'` byte literals, and no `//` comments).
- **Word rules** refuse:
  - Rust-only syntax (`::` paths, macro `$name`, char literals `'a'`, negative integer tokens `-1`, and suffixed numeric literals such as `1u8`, `5u8`, `0x10u8`, `-1i32`);
  - crate `const`/`static` names, imported `rattle/library/` constants, and `use ... as` aliases of them (ignoring raw pointer types such as `*const T:`);
  - words that join a mark to a name or a number, such as `&LIMIT`, `limit+1`, `+5`, and unary `-LIMIT`/`-limit`, each of which is one new name for AnTT (while keeping AnTT operators such as `+ℤ`/`-ℤ` and interior hyphens such as `header-State`);
  - the bare name of one of the program's variants outside the pattern of an arm, where it can only be a variable (excluding AnTT built-ins such as `Unit`/`Type`);
  - uppercase words (`Lu`) not declared or imported in scope (nor AnTT built-ins), with Prelude loaded from `rattle/logic/generated/src/Prelude.antt` (excluding its type-parameter binders `T`/`E`).
- **Match-family check** refuses any `[ ... ↦ ... ]` match block whose unqualified uppercase arm heads do not belong to a single constructor family (`Option`, `Result`, `Ordering`, `Poll`, or one enum/`data` declaration of the program).
- **Qualified names** (`Option.Some`, `Option.Non`, `Allowed.panics`) are left to AnTT, which looks them up and rejects unknown constructors directly.

Wired into:
- **Gate 1** ([`scripts/check_assumptions.py`](../../scripts/check_assumptions.py))
- **Gate 4** ([`scripts/check_verdicts.py`](../../scripts/check_verdicts.py))
- **Gate 4 Recheck** ([`scripts/recheck_verdicts.py`](../../scripts/recheck_verdicts.py))

### Gate 2 Warning Refusal (`scripts/check_proofs.py`)

[`scripts/check_proofs.py`](../../scripts/check_proofs.py) now fails Gate 2 if `antt check` emits `: warning: this pattern binds a variable` (covering constructor-like, definition-like, and dear-type pattern warnings in `antt-elab/src/report.rs`) for any file in `verified_libs/rattlex_core/` or any pending `Goal.antt` (skipping contributor `src/Proof.antt`).

## 3. Remaining Boundaries (Open Until Compiler Fix)

This gate check is a text-level defense, not a full elaborator. The following cases remain open at the text layer and stay tracked under `KD-008` (`High`) in `TRUST_LEDGER.md` until `rattle/compiler/antt-facade/` is fixed and replaced via the `v0.2` bootstrap RFC (`RFC-0008`):

- **Macro-generated Rust constants** (e.g., `macro_rules!` expanding to `const limit: u8 = 5;`): the scanner does not expand Rust macros.
- **Another enum's variant nested inside a valid constructor** (e.g., `elim result [ Some Missing ↦ ... | _ ↦ ... ]` when the crate also defines `enum Kind { Missing, Found }`): `Missing` is a valid constructor of `Kind` and stands inside `Some`, not as the top-level arm head.
- **A variant or constant in small letters that is misspelled**, such as `nothing` for a variant `Nothing` of another enum: a word in small letters that names nothing is what a variable looks like.
- **Unspaced hyphenated expressions** such as `limit-1` or `1-limit`: AnTT legitimately uses hyphens inside generated and user identifiers (e.g., `header-State`, `field-0`, `vregs-MAX_VREGS`), so banning interior hyphens at the text layer would produce broad false alarms.
- **Style trade-off**: undeclared uppercase type/predicate variables in scanned contracts or specs are refused unless bound explicitly (e.g., `{A : Type 0}`).
- **Planned post-`v0.2` upgrade for `specs/`**: rather than extending text heuristics further, `.rt` contracts will be closed inside `rattle/compiler/antt-facade/` in `v0.2`, and `specs/` can later query `antt tokens` directly (as `scripts/check_notation.py` does) so AnTT itself reports where every name is bound.

`gate4_end_to_end.py` keeps `test_kd_008_is_still_open` (proving the released compiler still accepts all ten reproducers) alongside `test_kd_008_gate_refuses_all_ten_reproducers` (proving the gate refuses all ten plus injected patterns in `slice_guard`).

## 4. What Was Tested

- **Known `KD-008` reproducers**: all 10 cases under `docs/audit_logs/evidence/2026-12-26-kd008-contract-patterns/` refused.
- **Adversarial false-contract suite** (16 additional cases proved by the `v0.1.1` compiler): 14 refused (`ghost_field`, `canceled`, `prove_macro`, `spec_module`, `spec_mod_params`, `rt_byte_quote`, `spec_byte_quote`, `rt_byte_bracket`, `spec_byte_bracket`, `spec_slashes`, `other_enum`, `other_enum_result`, `import_as`, `quantifier`); the remaining 2 (`macro_const`, `other_enum_inner`) are documented in Section 3 above. Valid controls (`ghost_field_lambda`, `Option.Some`, `slice_guard`, and the `safetensors_check` prototype) pass with 0 findings and 0 crashes; `Option.Non` is left to the compiler, which rejects it.
- **A second round of such contracts**, after the check was rewritten: the compiler proved 13 new ones that the rewritten check let through, plus 3 unary-minus probes (`-LIMIT` in `specs/`, `-limit` in `.rt` and `specs/`). Fifteen are refused now: an import inside a `mod` block that hid the rest of the block, a line such as `LIMIT ↦ let n : ℕ = …` that counted as the declaration of `LIMIT`, a mark joined to a name (`&LIMIT`, `*limit`, `limit|more`, `limit+1`, `+5`, `-LIMIT`, `-limit`), and a variant's bare name in a `let` or a quantifier. The remaining lowercase-variant case (`low_variant`) and unspaced hyphenated expressions (`limit-1`, `1-limit`) are documented in Section 3.
- **Upstream corpus smoke test**: scanned all 2,118 crates/programs under `rattle/` with 0 crashes (and verified zero false positives on `enum Kind { Unit, Type }` / `Kind.«Type»`, `slice_guard`, and the `safetensors_check` prototype).
- **Gate 1**: unit tests (`94/94`, `test_check_contract_patterns.py` + 7 existing suites) and `check_assumptions.py --strict-tier2` (`SPEC_LOCK.sha256` updated).
- **Gate 2**: `check_proofs.py` and `gate2_end_to_end.py` (`15/15`, including injecting a constructor-like pattern warning into `QuantMath.antt` against the real `antt`).
- **Gate 4**: `check_verdicts.py` and `gate4_end_to_end.py` (`12/12`, including all 289 `rattle/tests/errors/`, 5 `KD-007` reproducers, and 10 `KD-008` reproducers).
