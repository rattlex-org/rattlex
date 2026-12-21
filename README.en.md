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
  <a href="./CHANGELOG.md"><img src="https://img.shields.io/badge/Release-v0.1--alpha-brightgreen.svg" alt="Release: v0.1-alpha" /></a>
</p>

<p align="center">
  <a href="./README.md">中文</a> | <strong>English</strong>
</p>

---

**RattleX** is an independent, community-maintained fork of Anthropic's open-source research preview [`anthropics/rattle`](https://github.com/anthropics/rattle) (Apache-2.0, baseline commit `3237c149`).

We preserve Rattle's core technical breakthrough—a Rust-like systems language paired with the AnTT cubical proof assistant, end-to-end verification down to machine-code bytes, and fast agent-friendly feedback loops—while systematically evolving it from an unmaintained, single-process research snapshot into an **auditable, large-memory, modern-quantization-capable, ecosystem-interoperable, multi-architecture verified systems language**.

---

## Why RattleX?

> Read the full manifesto in **[MANIFESTO.en.md](./MANIFESTO.en.md)** ([中文](./MANIFESTO.md)).

Rattle introduced an important architecture for an era where LLMs generate software faster than humans and unit tests can verify it. However, upstream explicitly leaves it **unmaintained**, **partially unaudited**, and **overly narrow in scope** (e.g., ~64 GiB VMA fragmentation in large-block allocation, proof loss across Python/C `.so` boundaries, and missing minimal-safe `mmap`/low-precision/VNNI primitives).

As commercial labs increasingly restrict how independent developers access frontier intelligence and training infrastructure, the open-source community must own durable, neutral, high-assurance tooling of its own. Everything in RattleX is 100% open source, governed by frozen specifications, machine-checked proofs, and real-hardware differential tests:

**Everyone contributes to one shared foundation; that foundation serves everyone in return.**

---

## Current Status & Honest Boundaries (`v0.1-alpha`)

We state explicitly what is already proven and tested today versus what remains ahead:

| Area | Live & Passing Today (`v0.1-alpha`) | Next Milestone (`v0.1` / `v1.0`) |
| :--- | :--- | :--- |
| **Governance & Merge Pipeline** | **Gate 1** (`SPEC_LOCK.sha256` cryptographic hash lock over 17 frozen specs/gates + assumption & AnTT `?hole` scanner, **15s**), **DCO**, `CODEOWNERS`, and **Merge Queue** — live-tested via zero-human-approval sample [PR #1](https://github.com/rattlex-org/rattlex/pull/1) | Remove temporary Phase 0 admin bypass once additional core maintainers onboard |
| **Dual-Kernel AnTT Proofs** | **Gate 2** runs `antt check` + **`antt-core --kernel both`** (fast `judge` + Aeneas-verified `proved` kernel, **zero custom axioms**) on **29 formal theorems across 6 modules** (`Bitmap64`, `SegmentAddr`, `SliceGuard`, `NumaModel`, `SafeTensors`, `QuantMath`) in **~2s** using exact-hash cached binaries (**21s** total job) | Build a third independent checker in a separate implementation (`P4-01`) |
| **Real-Kernel & CPU Benchmarks** | **Gate 3** runs **4 zero-warning real Linux/x86-64 suites** (**17s**): 264 `SYS_mbind` differential cases (32 MiB zero-mutation), >128 GiB live / 256 GiB cumulative VMA stress (peak 1,049 VMAs vs upstream 1.00 VMA/block), zero-copy read-only `mmap` `safetensors` + kernel `F_SEAL_WRITE` + 8 adversarial attacks, and 65,536-dim `i32` overflow-freedom + 1,000 AVX2/VNNI bit-exact dot products | Gate 3 harnesses currently validate standalone C reference implementations; next step is bootstrapping `rattle/build/rattle` on a 32+ GiB RAM Linux builder and landing verified `.rt` machine-code verdicts for `rattle/library/heap/src/alloc.rt`, `ffi_guard`, and `safetensors` |

---

## Verified Core Modules (`verified_libs/rattlex_core/`, 29 Zero-Axiom Theorems)

All 29 theorems are checked on every PR and Merge Queue commit by **both** `antt/kernels/judge` and `antt/kernels/proved`:

1. **[`Bitmap64.antt`](./verified_libs/rattlex_core/src/Bitmap64.antt)** (`P1-01b`, 7 theorems): 64-slot slab bitmap disjointness, u64 bound preservation, and `alloc`/`free` exact round-trip identity.
2. **[`SegmentAddr.antt`](./verified_libs/rattlex_core/src/SegmentAddr.antt)** (`P1-01c`, 3 theorems): Aligned segment virtual-address bounds, zero u64 wraparound, and pairwise disjoint byte intervals.
3. **[`SliceGuard.antt`](./verified_libs/rattlex_core/src/SliceGuard.antt)** (`P1-02a`, 3 theorems): Tainted FFI slice bounds, zero wraparound, element indexing safety, and disjointness symmetry.
4. **[`NumaModel.antt`](./verified_libs/rattlex_core/src/NumaModel.antt)** (`P1-03a`, 4 theorems): Whitelisted Linux `mbind` transition model proving strict virtual-memory identity across all outcomes (`ASM-003`).
5. **[`SafeTensors.antt`](./verified_libs/rattlex_core/src/SafeTensors.antt)** (`P2-01` + `P2-03`, 6 theorems): 100 MB header DoS cap, zero-copy read-only `mmap` pointer/element bounds, non-overlapping relative offsets implying disjoint virtual-address intervals, and read-only view invariance (`ASM-002`).
6. **[`QuantMath.antt`](./verified_libs/rattlex_core/src/QuantMath.antt)** (`P3-01` + `P3-02`, 6 theorems): Parameterized `FP32`/`FP16`/`BF16`/`FP8` formats, bit-exact `FP32 -> BF16` sign & exponent preservation, VNNI `vpdpbusd` quad-MAC bound, strict `i32` overflow-freedom up to 65,536 inner dimensions, linear dot-product error induction, and universal symbolic half-step quantization error bounds for all $x \in \mathbb{N}, q > 0$.

---

## Contributing (Humans & AI Agents)

We design every open micro-task in [`tasks/`](./tasks/) to fit inside a **single 5-hour \$20 AI subscription window** ($\le$ 1,500 LOC context, 50–250 LOC output, < 5s local verification):

- **Track 2 PRs (Implementations, Proofs, Tests)** that do not touch `SPEC_LOCK.sha256` / `CODEOWNERS` paths require **zero manual Code Owner approval**—passing DCO + Gates 1–3 routes straight into the Merge Queue (see sample [PR #1](https://github.com/rattlex-org/rattlex/pull/1)).
- **Track 1 PRs (`.spec`, `TRUST_LEDGER.md`, `SPEC_LOCK.sha256`, `models/`, `prover/`)** require an RFC under [`rfcs/`](./rfcs/) and core maintainer review.
- **Note for fork PRs**: When opening a PR in GitHub's UI, make sure the **base repository** is set to **`rattlex-org/rattlex`** (`main`), not upstream `anthropics/rattle`.

Key documents: [MANIFESTO.en.md](./MANIFESTO.en.md) · [NORTH_STAR.md](./NORTH_STAR.md) · [BLUEPRINT.md](./BLUEPRINT.md) · [TRUST_LEDGER.md](./TRUST_LEDGER.md) · [CONTRIBUTING.md](./CONTRIBUTING.md) · [docs/TASK_SLICING_GUIDE.md](./docs/TASK_SLICING_GUIDE.md) · [rfcs/0001-target-machine-interface.md](./rfcs/0001-target-machine-interface.md) · [docs/UPSTREAM_RATTLE_README.md](./docs/UPSTREAM_RATTLE_README.md)

---

## License & Attribution

- Main repository: **[Apache License 2.0](./LICENSE)**.
- Newly authored runtime and verified-library code under `runtime/` and `verified_libs/`: **`Apache-2.0 WITH LLVM-exception`** ([LLVM-EXCEPTION.txt](./runtime/LLVM-EXCEPTION.txt)).
- Upstream attributions, third-party notices, and non-affiliation statement: **[NOTICE](./NOTICE)**.
