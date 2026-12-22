<p align="center">
  <img src="./assets/rattlex-logo.svg" alt="RattleX Logo" width="128" height="128" />
</p>

<h1 align="center">RattleX</h1>

<p align="center">
  <strong>Many Machines. One Contract. Verified by Design.</strong>
</p>

<p align="center">
  <a href="https://github.com/rattlex-org/rattlex/actions/workflows/proof-gate.yml"><img src="https://github.com/rattlex-org/rattlex/actions/workflows/proof-gate.yml/badge.svg" alt="Proof-Gate CI" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-blue.svg" alt="License: Apache-2.0" /></a>
  <a href="https://github.com/rattlex-org/rattlex/releases/tag/v0.1-alpha"><img src="https://img.shields.io/badge/Release-v0.1--alpha-brightgreen.svg" alt="Release: v0.1-alpha" /></a>
  <a href="https://github.com/rattlex-org/rattlex/issues"><img src="https://img.shields.io/badge/PRs-Humans%20%26%20AI%20Agents-E8792A.svg" alt="PRs Welcome: Humans & AI Agents" /></a>
</p>

<p align="center">
  <strong>English</strong> | <a href="./README.zh-CN.md">简体中文</a>
</p>

---

**RattleX** is an independent, proof-gated community fork of Anthropic's open-source research preview [`anthropics/rattle`](https://github.com/anthropics/rattle) (Apache-2.0, baseline `3237c149`).

We preserve Rattle's defining breakthrough—a Rust-like systems language paired with the **AnTT** cubical proof assistant and end-to-end machine-code verification—while focusing relentlessly on the hard contracts needed for **large-memory (>128 GiB), guarded Python/C FFI, zero-copy `safetensors`, and modern low-precision (`FP16`/`BF16`/`FP8` + AVX2/VNNI) compute**, governed by **cryptographic spec locks**, **dual-kernel CI proof checking**, and **5-hour \$20 AI-budget micro-tasks**.

> [!NOTE]
> **Independent Community Fork — Not Affiliated with Anthropic.**
> All RattleX governance, proofs, runtime contracts, and CI gates are community-maintained under Apache-2.0 (+ LLVM-exception for new runtime/verified libraries). Upstream documentation is archived in [`docs/UPSTREAM_RATTLE_README.md`](./docs/UPSTREAM_RATTLE_README.md).

---

## Start Here

| If you are… | Go directly to |
| :--- | :--- |
| **New to RattleX** | Read the [2-Minute Local Quickstart](#try-it-in-2-minutes-no-32-gib-build-server-needed) & [Capability Matrix](#verification--capability-matrix) below |
| **Looking for a first PR (human or AI agent)** | Read [`docs/DEVELOPING.md`](./docs/DEVELOPING.md), pick an open [`5h-ai-budget` issue](https://github.com/rattlex-org/rattlex/issues), and inspect [`tasks/`](./tasks/) (see zero-human sample [PR #1](https://github.com/rattlex-org/rattlex/pull/1)) |
| **Driving an AI coding agent (Claude / Gemini / Codex)** | Point it at [`AGENTS.md`](./AGENTS.md) ([`CLAUDE.md`](./CLAUDE.md) auto-includes it) and [`skills/rattlex/SKILL.md`](./skills/rattlex/SKILL.md) |
| **Auditing our trusted computing base (TCB)** | Inspect [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) (`ASM-001`–`ASM-005`), [`SPEC_LOCK.sha256`](./SPEC_LOCK.sha256), and [`GOVERNANCE.md`](./GOVERNANCE.md) |
| **Exploring roadmap & architecture** | Read [`NORTH_STAR.md`](./NORTH_STAR.md), [`BLUEPRINT.md`](./BLUEPRINT.md), and [`rfcs/0001-target-machine-interface.md`](./rfcs/0001-target-machine-interface.md) |
| **Reading our founding statement** | [`MANIFESTO.en.md`](./MANIFESTO.en.md) · [`MANIFESTO.md`](./MANIFESTO.md) (中文) |

---

## Try It in 2 Minutes (No 32 GiB Build Server Needed)

Full upstream `rattle/bootstrap.sh` requires a 32+ GiB Linux machine, **but you do not need one to run, verify, or contribute to RattleX**. On any standard laptop or x86-64 Linux box:

```bash
git clone https://github.com/rattlex-org/rattlex.git
cd rattlex

# 1. Gate 1 (~0.05s, Python 3 only): verify frozen SPEC_LOCK.sha256 & zero unapproved axioms / ?holes
python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2

# 2. Gate 3 (~2s, gcc on Linux x86-64): run real-kernel >128 GiB VMA, mmap F_SEAL_WRITE, NUMA & AVX2/VNNI suites
gcc -O2 -Wall -Wextra -Werror runtime/arena_heap/bench/vma_128gib_stress.c -o /tmp/t_vma && /tmp/t_vma
gcc -O2 -Wall -Wextra -Werror verified_libs/safetensors/test_safetensors_mmap.c -o /tmp/t_st && /tmp/t_st
gcc -O2 -Wall -Wextra -Werror -mavx2 verified_libs/quant_kernels/test_quant_vnni_diff.c -o /tmp/t_vnni && /tmp/t_vnni
gcc -O2 -Wall -Wextra -Werror models/diff_fuzz/test_numa_kernel_diff.c -o /tmp/t_numa && /tmp/t_numa

# 3. Gate 2 (Rust/Cargo on Linux or macOS): check all 29 formal theorems in verified_libs/rattlex_core/
cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core
antt/target/debug/antt check --project verified_libs/rattlex_core/antt-project.json
```

In CI ([`proof-gate.yml`](./.github/workflows/proof-gate.yml)), Gate 2 additionally re-verifies every theorem through **both** AnTT kernels (`antt-core --kernel both --allow-native-ext nat`: fast `judge` + Aeneas-verified `proved` kernel) in ~21 seconds using exact-hash cached binaries.

---

## Verification & Capability Matrix

We keep our verified claims 100% honest and machine-checkable:

- 🟢 **Verified in CI** — Mechanically checked on every PR & Merge Queue commit
- 🟡 **Reference Harness Verified in CI** — Formal AnTT model proved + C/Linux x86-64 reference suite passing; `.rt` machine-code `verdict` landing next
- 🔵 **Spec & Micro-Task Ready** — Frozen `.spec` + task kit under `tasks/`, open for Track-2 PRs
- 🔴 **Planned** — Scheduled in [`BLUEPRINT.md`](./BLUEPRINT.md)

| Pillar | Governance / AnTT Proof (Gate 1–2) | Real-Kernel / Hardware Suite (Gate 3) | `.rt` Machine-Code `verdict` |
| :--- | :---: | :---: | :---: |
| **Frozen Spec Lock & TCB Ledger** (`SPEC_LOCK.sha256`, `TRUST_LEDGER.md`) | 🟢 17 locked files, 0 violations | 🟢 12/12 scanner unit tests | — |
| **Dual-Kernel AnTT Checking** (`judge` + Aeneas `proved`) | 🟢 29 zero-axiom theorems (~2s) | 🟢 Exact-hash CI binary cache | 🔵 Independent 3rd checker (`P4-01`) |
| **>128 GiB Arena Heap** (`Bitmap64`, `SegmentAddr`, `vma_128gib_stress`) | 🟢 10 theorems (`P1-01b/c`) | 🟡 128 GiB live / 256 GiB cumul., peak 1,049 VMAs | 🔵 Integrate into `rattle/library/heap` |
| **Guarded Python / C `.so` FFI** (`SliceGuard`, `Tainted<T>`) | 🟢 3 theorems (`P1-02a`) | 🔵 Guarded C ABI boundary (`P1-02b/c`) | 🔵 Eliminate `--unproved` infection |
| **NUMA `SYS_mbind` Whitelist** (`NumaModel`, `ASM-003`) | 🟢 4 theorems (`P1-03a`) | 🟡 264 real `SYS_mbind` cases, 32 MiB zero-mutation | 🔵 Wire syscall whitelist into runtime |
| **Zero-Copy Read-Only `mmap` SafeTensors** (`SafeTensors`, `ASM-002`) | 🟢 6 theorems (`P2-01/03`) | 🟡 `F_SEAL_WRITE` EPERM + 8 adversarial blocks | 🔵 Native `.rt` SafeTensors loader |
| **Low-Precision `FP16/BF16/FP8` & AVX2/VNNI** (`QuantMath`) | 🟢 6 theorems (`P3-01/02`, symbolic bounds) | 🟡 65,536-dim `i32` overflow-free + 1k AVX2/VNNI diff | 🔴 Compiler intrinsic lowering |
| **Multi-Architecture Target Interface** (`RFC-0001`: ARM64 / GPU) | 🔵 Contract drafted in `rfcs/0001` | 🔴 Planned (v2.0) | 🔴 Planned (v2.0) |

---

## Good Places to Help (5-Hour \$20 AI-Budget Micro-Tasks)

Every task under [`tasks/`](./tasks/) is intentionally sliced to fit inside a **single 5-hour \$20 AI subscription session** ($\le$ 1,500 LOC context, 50–250 LOC output, < 5s local verification).

**Track-2 PRs** (implementations, AnTT proofs, tests that do not alter `SPEC_LOCK.sha256` / `CODEOWNERS` files) require **zero manual maintainer approval**—once DCO + Gates 1–3 turn green, GitHub's Merge Queue merges them automatically (see live sample [PR #1](https://github.com/rattlex-org/rattlex/pull/1)).

| Focus Area | Needs 32 GiB Rattle Build? | Entry Point |
| :--- | :---: | :--- |
| **Arena Heap Core & Integration (`P1-01`)** | No (C + AnTT) | [`tasks/P1-01-arena-heap/`](./tasks/P1-01-arena-heap/) · [Open Issues](https://github.com/rattlex-org/rattlex/issues) |
| **Guarded FFI & Taint Wrapper (`P1-02`)** | No (C + AnTT) | [`tasks/P1-02-ffi-guard/`](./tasks/P1-02-ffi-guard/) · [Open Issues](https://github.com/rattlex-org/rattlex/issues) |
| **NUMA Differential & Model Proofs (`P1-03`)** | No (C + AnTT) | [`tasks/P1-03-numa-hints/`](./tasks/P1-03-numa-hints/) · [Open Issues](https://github.com/rattlex-org/rattlex/issues) |
| **AnTT Formal Proofs & Zero-Axiom Lemmas** | No (`cargo build -p antt`) | [`verified_libs/rattlex_core/`](./verified_libs/rattlex_core/) |
| **Reproducible Full Compiler Bootstrap (`rattle/`)** | Yes (32+ GiB Linux) | [`BLUEPRINT.md`](./BLUEPRINT.md) · [`rattle/bootstrap.sh`](./rattle/bootstrap.sh) |

> [!TIP]
> **Fork PR Checklist**:
> 1. Sign commits with DCO (`git commit -s`).
> 2. When opening a PR from your fork on GitHub, ensure the **base repository** is **`rattlex-org/rattlex` (`main`)**—not upstream `anthropics/rattle`.
> 3. Track-1 edits (`.spec`, `TRUST_LEDGER.md`, `SPEC_LOCK.sha256`, `models/`, `prover/`) require an RFC under [`rfcs/`](./rfcs/) and core maintainer sign-off.

---

## Verified Core Modules (`verified_libs/rattlex_core/`, 29 Zero-Axiom Theorems)

Every theorem below is checked on every PR by **both** `antt/kernels/judge` and `antt/kernels/proved`:

1. **[`Bitmap64.antt`](./verified_libs/rattlex_core/src/Bitmap64.antt)** (`P1-01b`, 7 theorems): 64-slot slab bitmap disjointness, `u64` bound preservation, and `alloc`/`free` exact round-trip identity.
2. **[`SegmentAddr.antt`](./verified_libs/rattlex_core/src/SegmentAddr.antt)** (`P1-01c`, 3 theorems): Aligned segment virtual-address bounds, zero `u64` wraparound, and pairwise disjoint byte intervals.
3. **[`SliceGuard.antt`](./verified_libs/rattlex_core/src/SliceGuard.antt)** (`P1-02a`, 3 theorems): Tainted FFI slice bounds, zero wraparound, element indexing safety, and disjointness symmetry.
4. **[`NumaModel.antt`](./verified_libs/rattlex_core/src/NumaModel.antt)** (`P1-03a`, 4 theorems): Whitelisted Linux `mbind` transition model proving strict virtual-memory identity across all outcomes (`ASM-003`).
5. **[`SafeTensors.antt`](./verified_libs/rattlex_core/src/SafeTensors.antt)** (`P2-01` + `P2-03`, 6 theorems): 100 MB header DoS cap, zero-copy read-only `mmap` bounds, non-overlapping relative offsets implying disjoint virtual-address intervals, and read-only view invariance (`ASM-002`).
6. **[`QuantMath.antt`](./verified_libs/rattlex_core/src/QuantMath.antt)** (`P3-01` + `P3-02`, 6 theorems): Parameterized `FP32`/`FP16`/`BF16`/`FP8` formats, bit-exact `FP32 -> BF16` sign & exponent preservation, VNNI `vpdpbusd` quad-MAC bound, strict `i32` overflow-freedom up to 65,536 inner dimensions, linear dot-product error induction, and universal symbolic half-step quantization error bounds for all $x \in \mathbb{N}, q > 0$.

---

## Why RattleX? & How It Differs from Upstream

> Read the full founding statement in **[MANIFESTO.en.md](./MANIFESTO.en.md)** ([中文](./MANIFESTO.md)).

Upstream `anthropics/rattle` demonstrated that machine-checked proofs down to machine-code bytes can anchor AI-generated systems software—yet explicitly left the snapshot unmaintained, partially unaudited, and constrained by ~64 GiB VMA fragmentation, all-or-nothing `--unproved` FFI loss, and missing read-only `mmap`/low-precision/VNNI primitives.

We believe technology should empower people rather than gatekeep them. Respecting real technical safety does not justify shifting alignment burdens onto lawful independent developers or concentrating frontier infrastructure inside a few institutions. RattleX chooses independence and full open source—proving through verifiable engineering, even under modest compute and model constraints, that community-built tools can turn individual craft into shared public infrastructure.

| Dimension | Upstream `anthropics/rattle` | **RattleX** |
| :--- | :--- | :--- |
| **Governance & Collaboration** | Unmaintained research snapshot; PRs closed | Community-governed, cryptographic `SPEC_LOCK`, dual-track Proof-Gated CI & Merge Queue |
| **Trust & FFI Model** | Closed island (crossing FFI triggers `--unproved`) | **Tiered Trust (`Verified Core + Guarded Boundary`)**: `Tainted<T>` + verified `.so` guards |
| **Memory & Modern Compute** | ~64 GiB VMA limit; no safe `mmap`/FP8/VNNI | >128 GiB Arena segments, zero-copy read-only `mmap`, `O_DIRECT`, `FP16`/`BF16`/`FP8` & VNNI |
| **Verification Assurance** | Single-kernel check; x86-64 Linux only | Dual-kernel (`judge` + Aeneas `proved`) CI + real-kernel diff suites + `RFC-0001` target interface |

**Everyone contributes to one shared foundation; that foundation serves everyone in return.**

---

## Repository Map & Key Documents

- [`verified_libs/`](./verified_libs/) — Dual-kernel AnTT formal modules (`rattlex_core`), SafeTensors `mmap`, and quantization/VNNI suites
- [`runtime/`](./runtime/) — Large-memory Arena heap (`arena_heap/`) and LLVM-exception runtime code
- [`tasks/`](./tasks/) — Self-contained 5-hour \$20 AI-budget micro-task kits (`NorthStar.spec`, `SPEC.spec`, `CONTEXT.md`, `verify_task.sh`)
- [`models/`](./models/) — Syscall transition models & real-kernel differential fuzz harnesses
- [`rattle/`](./rattle/), [`antt/`](./antt/), [`x86-model/`](./x86-model/) — Upstream compiler, cubical proof assistant, and formal x86-64 model
- Governance & Docs: [`GOVERNANCE.md`](./GOVERNANCE.md) · [`MAINTAINERS.md`](./MAINTAINERS.md) · [`NORTH_STAR.md`](./NORTH_STAR.md) · [`BLUEPRINT.md`](./BLUEPRINT.md) · [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) · [`CONTRIBUTING.md`](./CONTRIBUTING.md) · [`docs/DEVELOPING.md`](./docs/DEVELOPING.md) · [`docs/TASK_SLICING_GUIDE.md`](./docs/TASK_SLICING_GUIDE.md) · [`SUPPORT.md`](./SUPPORT.md) · [`SECURITY.md`](./SECURITY.md) · [`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md) · [`CHANGELOG.md`](./CHANGELOG.md)

---

## License & Attribution

- Main repository: **[Apache License 2.0](./LICENSE)**.
- Newly authored runtime & verified libraries (`runtime/`, `verified_libs/`): **`Apache-2.0 WITH LLVM-exception`** ([`runtime/LLVM-EXCEPTION.txt`](./runtime/LLVM-EXCEPTION.txt)) so downstream binaries—proprietary or GPLv2—link without license conflict.
- Upstream copyright notices, third-party attributions, and non-affiliation disclaimer: **[`NOTICE`](./NOTICE)**.
