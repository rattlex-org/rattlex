# Changelog

All notable changes to **RattleX** (forked from `anthropics/rattle` at commit `3237c149`) are documented here.

---

## [v0.1-alpha] - 2026-12-21

First public alpha milestone establishing RattleX's open-source governance, automated three-gate verification CI, 29 dual-kernel formal theorems, 4 real-hardware/kernel suites, and verified zero-human-review Merge Queue workflow.

### Governance, Manifesto & Compliance (`P0-01`, `P0-02`, `P0-03`)
- Forked `anthropics/rattle` (`3237c149`) with full Apache-2.0 Section 4 compliance (preserved upstream `LICENSE` & `NOTICE`, archived upstream README to `docs/UPSTREAM_RATTLE_README.md`, added independent fork notice and `runtime/LLVM-EXCEPTION.txt`).
- Authored bilingual founding manifesto (`MANIFESTO.md`, `MANIFESTO.en.md`), `NORTH_STAR.md`, `BLUEPRINT.md`, `TRUST_LEDGER.md`, `CONTRIBUTING.md`, `docs/TASK_SLICING_GUIDE.md`, `skills/rattlex/SKILL.md`, and `rfcs/0001-target-machine-interface.md`.
- Created all 9 Phase 1 5-hour zero-discovery micro-task kits (`tasks/P1-01-arena-heap/`, `tasks/P1-02-ffi-guard/`, `tasks/P1-03-numa-hints/`), GitHub PR/Issue templates, and `CODEOWNERS`.
- Activated `protect-main` Ruleset, DCO Bot, and Merge Queue; verified end-to-end Track-2 zero-human-review auto-merge in **PR #1** (`350c8b0`).

### Gate 1: Cryptographic Spec Lock & Assumption Ledger
- Built `scripts/check_assumptions.py` + 12 unit tests (`scripts/test_check_assumptions.py`):
  - Enforces SHA-256 integrity of 17 frozen governance/spec/gate files via `SPEC_LOCK.sha256`;
  - Parses `ACTIVE` assumptions (`ASM-001`–`ASM-005`) from `TRUST_LEDGER.md`;
  - Blocks unregistered `axiom`/`assume`, AnTT `?hole`/`{! !}`, `sorry`/`admit`, `--unproved`, and Bazel `proved = False` in ~50 ms across a 59,151-file repository.

### Gate 2: Dual-Kernel AnTT Formal Verification (29 Zero-Axiom Theorems)
- Wired exact-hash binary caching for `antt` and `antt-core` (~21s total CI, ~2s verification) checking `verified_libs/rattlex_core/` with **`antt-core --kernel both --allow-native-ext nat`** (`judge` + Aeneas-verified `proved` kernel, zero custom axioms):
  - `Bitmap64.antt` (`P1-01b`, 7 theorems): disjointness, u64 bound, `alloc`/`free` round-trip.
  - `SegmentAddr.antt` (`P1-01c`, 3 theorems): aligned segment address bounds, zero wraparound, pairwise disjointness.
  - `SliceGuard.antt` (`P1-02a`, 3 theorems): tainted FFI slice bounds, indexing safety, disjointness symmetry.
  - `NumaModel.antt` (`P1-03a`, 4 theorems): whitelisted Linux `mbind` model and strict memory identity (`ASM-003`).
  - `SafeTensors.antt` (`P2-01` + `P2-03`, 6 theorems): 100 MB header DoS cap, read-only `mmap` pointer & element bounds, disjointness preservation, read-only view invariance (`ASM-002`).
  - `QuantMath.antt` (`P3-01` + `P3-02`, 6 theorems): parameterized `FP32`/`FP16`/`BF16`/`FP8` formats, `FP32 -> BF16` sign & exponent preservation, VNNI quad-MAC bound, 65,536-dim `i32` overflow-freedom, linear error induction, universal symbolic half-step quantization rounding error bound.

### Gate 3: Real-Kernel Differential, Stress & Adversarial Suites
- `runtime/arena_heap/bitmap64.h` + `test_bitmap64.c` (`P1-01a`, merged via PR #1): 5 boundary suites + 10,000-step randomized differential test.
- `models/diff_fuzz/test_numa_kernel_diff.c` (`P1-03b`): 264 real Linux `SYS_mbind` differential cases + 32 MiB byte-for-byte invariance check.
- `runtime/arena_heap/bench/vma_128gib_stress.c` (`P1-01d`): reproduces upstream `alloc.rt` 1.00 VMA/block fragmentation vs RattleX attribute-partitioned 64 MiB Arena pools (128 GiB live / 256 GiB cumulative mixed allocations, peak 1,049 VMAs < 4,096).
- `verified_libs/safetensors/test_safetensors_mmap.c` (`P2-01` + `P2-03`): zero-copy read-only `mmap` loader (`F32`/`BF16`/`F8_E4M3`), kernel `F_SEAL_WRITE` immutability check, and 8/8 malformed file security attacks rejected cleanly.
- `verified_libs/quant_kernels/test_quant_vnni_diff.c` (`P3-01` + `P3-02`): 10,000 `BF16` + 10,000 half-step rounding tests, 65,536-dim `i32` extreme zero-overflow check, and 1,000 random AVX2 / AVX-512-VNNI (`vpdpbusd`) bit-exact dot products.
