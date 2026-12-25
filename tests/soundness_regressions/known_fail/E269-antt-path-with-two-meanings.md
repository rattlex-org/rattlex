# E269: One Path That Means Two Operators in AnTT (Open)

- **RattleX**: `KD-006` in [`TRUST_LEDGER.md`](../../../TRUST_LEDGER.md), and [`#11`](https://github.com/rattlex-org/rattlex/issues/11) (`P0-04`)
- **AnTT's own record**: row E269 of [`soundness-record.md`](../../../antt/docs/soundness-record.md), with no fix in Open Rattle either
- **Confirmed** on 2026-12-24, with the fixes of [that day](../../../docs/audit_logs/2026-12-24-antt-readings.md)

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

`antt` accepts `infix-form`. It refuses `prefix-form`, since `zero + zero` isn't `zero` there, and only warns that the path has two meanings.

## What it means for RattleX

The kernels aren't at fault: they check what AnTT hands them. But a reviewer can take the one statement for the other. `rattlex_core` and the goals have no such paths, and Gate 2 refuses them ([`check_notation.py`](../../../scripts/check_notation.py)).
