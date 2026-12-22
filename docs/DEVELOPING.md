# RattleX Developer & Proof Contributor Handbook (`docs/DEVELOPING.md`)

> *Goal: go from `git clone` to running all local verification gates and landing your first Track-2 PR in under 15 minutes—on a normal laptop, without a 32 GiB build server.*

---

## 1. Prerequisites by Workflow

| What you want to work on | OS / Hardware Needed | Tools Needed |
| :--- | :--- | :--- |
| **Gate 1 (Specs / Docs / Governance / Scanner)** | Any Linux / macOS / WSL2 | `python3` (3.9+) |
| **Gate 2 (AnTT Formal Proofs in `verified_libs/rattlex_core/`)** | Any Linux / macOS (8+ GiB RAM) | Rust (`cargo`, `rustc`) |
| **Gate 3 (C Reference & Kernel Differential Suites)** | Linux x86-64 (4+ GiB RAM) | `gcc` (C11, `-mavx2` for VNNI suite) |
| **Full Upstream Compiler Bootstrap (`rattle/bootstrap.sh`)** | Linux x86-64 (12+ cores, 32+ GiB RAM, 100+ GB disk) | Bazel, Rust, Lean 4 (see `rattle/bootstrap.sh`) |

---

## 2. Running All Three Gates Locally

### Gate 1 — Frozen `SPEC_LOCK.sha256` & Assumption/Hole Scan (~0.05s)
```bash
python3 scripts/check_assumptions.py \
  --ledger TRUST_LEDGER.md \
  --spec-lock SPEC_LOCK.sha256 \
  --root . \
  --strict-tier2

# Run the scanner's own unit test suite (12 tests)
python3 -m unittest discover -s scripts -p "test_*.py" -v
```

### Gate 2 — Dual-Kernel AnTT Formal Verification (`judge` + Aeneas `proved`)
Build `antt` and `antt-core` once (takes ~1–3 min depending on CPU; incremental rebuilds are instant):
```bash
cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core

# Type-check all modules in verified_libs/rattlex_core/
antt/target/debug/antt check --project verified_libs/rattlex_core/antt-project.json

# Dual-kernel recheck a specific theorem (fast `judge` + Aeneas-verified `proved` kernel)
antt/target/debug/antt-core \
  --kernel both \
  --allow-native-ext nat \
  --show vnni_quad_mac_bound \
  verified_libs/rattlex_core/antt-project.json
```
> **Exact-hash CI note**: `.github/workflows/proof-gate.yml` runs `antt-core --kernel both` on every exported theorem in `verified_libs/rattlex_core/src/*.antt` and rejects any custom axiom or `?hole`.

### Gate 3 — Real-Kernel & CPU Differential Suites (~2s on Linux x86-64)
```bash
gcc -O2 -Wall -Wextra -Werror models/diff_fuzz/test_numa_kernel_diff.c -o /tmp/t_numa && /tmp/t_numa
gcc -O2 -Wall -Wextra -Werror runtime/arena_heap/bench/vma_128gib_stress.c -o /tmp/t_vma && /tmp/t_vma
gcc -O2 -Wall -Wextra -Werror verified_libs/safetensors/test_safetensors_mmap.c -o /tmp/t_st && /tmp/t_st
gcc -O2 -Wall -Wextra -Werror -mavx2 verified_libs/quant_kernels/test_quant_vnni_diff.c -o /tmp/t_vnni && /tmp/t_vnni
```

---

## 3. 5-Minute Walkthrough: Break & Fix Your First AnTT Proof

Want to verify that Gate 2 truly catches broken math (not just syntax)?
1. Open [`verified_libs/rattlex_core/src/Bitmap64.antt`](../verified_libs/rattlex_core/src/Bitmap64.antt).
2. Temporarily change a proof body to `?` (an AnTT hole) or alter a numeric bound by `1`.
3. Run Gate 1 (`check_assumptions.py`) — it immediately flags the `?` hole in ~50 ms.
4. Run Gate 2 (`antt check --project verified_libs/rattlex_core/antt-project.json`) — the elaborator rejects the invalid bound immediately.
5. Run `git checkout -- verified_libs/rattlex_core/src/Bitmap64.antt` and confirm both gates return green.

---

## 4. Common AnTT Pitfalls & Tips

1. **Implicit Argument Inference (`CannotInfer`)**:
   When combining arithmetic lemmas like `mul-le-mul` with `omega`, reduced literals (e.g., `255 * 128` reducing to `32640`) can prevent unification of implicit arguments `{n₂}` and `{m₂}`. Pass them explicitly:
   ```text
   mul-le-mul {n₁ = u0} {m₁ = s0} {n₂ = 255} {m₂ = 128} omega omega
   ```
   *(See `verified_libs/rattlex_core/src/QuantMath.antt` for a working example.)*
2. **Never Edit `SPEC_LOCK.sha256` in a Track-2 PR**:
   Track-2 PRs must leave all 17 locked files untouched so they qualify for zero-human Merge Queue auto-merge.
3. **Always Run Task-Local `verify_task.sh`**:
   Every micro-task kit under [`tasks/`](../tasks/) contains `NorthStar.spec`, `SPEC.spec`, `CONTEXT.md`, and `verify_task.sh`. Run its `verify_task.sh` before pushing.

---

## 5. Opening Your First Track-2 PR (Step by Step)

```bash
# 1. Fork https://github.com/rattlex-org/rattlex and clone your fork
git checkout -b feat/p1-02a-slice-guard

# 2. Implement & verify locally (Gates 1–3)
python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2

# 3. Commit with DCO sign-off (-s is mandatory!)
git commit -s -m "feat(P1-02a): implement verified TaintedSlice guard and boundary tests"
git push -u origin feat/p1-02a-slice-guard
```

When opening the PR on GitHub, **double-check that the Base Repository is `rattlex-org/rattlex` (`main`)** (not upstream `anthropics/rattle`). Once **DCO** and **Gates 1–3** pass, your PR enters the **Merge Queue** and lands automatically.
