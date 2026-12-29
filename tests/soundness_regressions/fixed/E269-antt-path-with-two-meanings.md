# E269: One Path That Means Two Operators in AnTT (Fixed in Gate 2 / Recheck)

- **RattleX**: `KD-006` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), and [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **AnTT's own record**: row E269 of [`soundness-record.md`](../../../antt/docs/soundness-record.md)
- **Origin of the fix**: Open Rattle commits `b1e3fe658`, `c286a99f5` (merged in `13bc932b3`), and `7df0bb047` by `manelsen` (see [`NOTICE`](../../../NOTICE))
- **Status**: Fixed in `antt/` on 2026-12-28 (Gate 2 and Gate 4 Recheck immediately use the patched `antt`; Gate 4's embedded compiler will adopt it in the `v0.2` bootstrap, `RFC-0008`)

`facade` passes on a module and a type, both named `Sum`, and both with an operator `◌+◌`. Then `facade.Sum.+` between two terms is the module's operator, and `facade.Sum.◌+◌` in front of them is the type's. So of two statements that should mean the same, one is proved and the other is false:

```bash
ANTT="$PWD/antt/target/debug/antt"  # from the root of the repository
dir="$(mktemp -d)" && cd "$dir" && mkdir base facade
echo '{"name": "base", "src": "."}' > base/antt-project.json
echo '{"name": "facade", "src": ".", "mounts": {"base": "../base"}}' > facade/antt-project.json
echo '{"name": "app", "src": "src", "mounts": {"base": "base", "facade": "facade"}}' > antt-project.json
printf 'pub mod Data\npub mod Sum\n' > base/Lib.antt
cat > base/Data.antt <<'EOF'
infixl 6 ◌+◌
pub data Sum : Type 0 where
  zero : Sum
  ◌+◌ : Sum → Sum → Sum
EOF
cat > base/Sum.antt <<'EOF'
from base.Data use Sum, zero

infixl 6 ◌+◌
abbrev pub ◌+◌ : Sum → Sum → Sum
x + y = zero
EOF
printf 'pub use base.Sum\npub from base.Data use Sum\n' > facade/Lib.antt
mkdir src && echo 'mod Use' > src/Lib.antt
cat > src/Use.antt <<'EOF'
from base.Data use Sum, zero

infix-form : Path Sum (zero facade.Sum.+ zero) zero
infix-form = λ i. zero

prefix-form : Path Sum (facade.Sum.◌+◌ zero zero) zero
prefix-form = λ i. zero
EOF
"$ANTT" check src --no-cache
```

Before the fix, `antt` accepted `infix-form` and refused only `prefix-form`. With the fix, `antt` refuses `infix-form` with `Finding::CoveredModuleOperator` (`covered-module-operator`), verified by `test_e269_covered_module_operator_is_refused` in [`scripts/gate2_end_to_end.py`](../../../scripts/gate2_end_to_end.py) and `antt/crates/antt-elab/tests/shared_type_module_operator.rs`.

## What it means for RattleX

The kernels were never at fault (they check what AnTT hands them). With this fix, `antt` rejects the ambiguous infix path directly rather than silently reading the module operator while prefix form reads the type's member. `rattlex_core` and pending goals continue to disallow qualified paths in Gate 2 ([`check_notation.py`](../../../scripts/check_notation.py)).
