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
  <a href="https://github.com/rattlex-org/rattlex/releases/tag/v0.2.0"><img src="https://img.shields.io/badge/Release-v0.2.0-brightgreen.svg" alt="Release: v0.2.0" /></a>
  <a href="https://github.com/rattlex-org/rattlex/issues"><img src="https://img.shields.io/badge/PRs-Humans%20%26%20AI%20Agents-E8792A.svg" alt="PRs Welcome: Humans & AI Agents" /></a>
</p>

<p align="center">
  <strong>English</strong> | <a href="./README.zh-CN.md">简体中文</a>
</p>

---

**RattleX** is an independent, proof-gated community fork of Anthropic's open-source research preview [`anthropics/rattle`](https://github.com/anthropics/rattle) (Apache-2.0, baseline `3237c149`).

We preserve Rattle's defining breakthrough—a Rust-like systems language paired with the **AnTT** cubical proof assistant and end-to-end machine-code verification—while focusing relentlessly on the hard contracts needed for **large-memory (>128 GiB), guarded Python/C FFI, zero-copy `safetensors`, and modern low-precision (`FP16`/`BF16`/`FP8` + AVX2/VNNI) compute**, governed by **cryptographic spec locks**, **dual-kernel CI proof checking**, and **bounded micro-tasks ($\le$ 1,500 LOC context, `< 5 s` local verify)**.

> [!NOTE]
> **Independent Community Fork — Not Affiliated with Anthropic.**
> All RattleX governance, proofs, runtime contracts, and CI gates are community-maintained under Apache-2.0 (+ LLVM-exception for new runtime/verified libraries). Upstream documentation is archived in [`docs/UPSTREAM_RATTLE_README.md`](./docs/UPSTREAM_RATTLE_README.md).

---

## Start Here

| If you are… | Go directly to |
| :--- | :--- |
| **New to RattleX** | Read the [2-Minute Local Quickstart](#try-it-locally-no-heavy-build-server-needed) & [Capability Matrix](#verification--capability-matrix) below |
| **Looking for a first PR (human or AI agent)** | Read [`docs/DEVELOPING.md`](./docs/DEVELOPING.md), then take [`P1-01c`](./tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md) or another task from [Good Places to Help](#good-places-to-help) |
| **Driving an AI coding agent (Claude / Gemini / Codex)** | Point it at [`AGENTS.md`](./AGENTS.md) ([`CLAUDE.md`](./CLAUDE.md) auto-includes it) and [`skills/rattlex/SKILL.md`](./skills/rattlex/SKILL.md) |
| **Auditing our trusted computing base (TCB)** | Inspect [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) (`ASM-001`–`ASM-005`), [`SPEC_LOCK.sha256`](./SPEC_LOCK.sha256), [`GOVERNANCE.md`](./GOVERNANCE.md), and [`docs/audit_logs/`](./docs/audit_logs/) |
| **Exploring roadmap & architecture** | Read [`NORTH_STAR.md`](./NORTH_STAR.md), [`BLUEPRINT.md`](./BLUEPRINT.md), and [`rfcs/0001-target-machine-interface.md`](./rfcs/0001-target-machine-interface.md) |
| **Reading our founding statement** | [`MANIFESTO.en.md`](./MANIFESTO.en.md) · [`MANIFESTO.md`](./MANIFESTO.md) (中文) |

---

## Try It Locally (No Heavy Build Server Needed)

A full from-source `rattle/bootstrap.sh` takes **~3.4–4.3 hours** on 12 cores (measured peak **`20.28 GiB`** RAM on `682e71a06`; **`48m 37s` / `9.97 GiB`** RAM using a seeded build — both converge bit-for-bit identically in Release [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)), **and you do not even need a compiler build to verify or contribute to RattleX**. On any standard laptop or x86-64 Linux box:

```bash
git clone https://github.com/rattlex-org/rattlex.git
cd rattlex

# 1. Gate 1 (~0.05s, isolated Python 3): verify frozen SPEC_LOCK.sha256, zero .cargo/config* & strict Tier-2 assumptions
python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2

# 2. Gate 3 (~20s, gcc + isolated Python 3 on Linux x86-64): real-kernel bitmap64, VMA stress, mmap F_SEAL_WRITE, NUMA, Guarded FFI & AVX2/VNNI suites
python3 -I scripts/run_c_suites.py
python3 -I scripts/run_unittest_guarded.py --root-dir prototypes/ffi_guard_python_demo --min-tests 13 test_adversarial_ffi.py
python3 -I scripts/run_unittest_guarded.py --root-dir verified_libs/safetensors --min-tests 5 test_safetensors_parser.py

# 3. Gate 2 (Linux or macOS + Rust/Cargo): check all AnTT proofs with both kernels, against the locked theorems and pending goals
#    The build takes about 5 minutes on 4 cores, and the check less than a minute
cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core
python3 -I scripts/check_proofs.py

# 4. Gate 4 (Linux x86-64, 8 GiB of memory, gcc): prove the programs of verified_libs/ down to machine code, and test them
#    It downloads the bootstrapped compiler. The first run takes about 20 minutes on 2 cores, and later ones less than a minute
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```

In CI ([`proof-gate.yml`](./.github/workflows/proof-gate.yml)), Gate 2 checks every theorem through **both** AnTT kernels (`antt-core --kernel both --allow-native-ext nat`: fast `judge` + `proved`, whose core rules upstream states are Aeneas-verified though the Lean proof is unpublished) AND locks every theorem statement plus its transitively referenced definitions against [`THEOREM_SIGNATURES.lock`](./THEOREM_SIGNATURES.lock) (blocking silent theorem hollowing) in about a minute, with exact-hash cached binaries. When `antt/` is modified, Gate 2 also runs AnTT's Rust deserialization & kernel test suites (`cargo test`).

---

## Verification & Capability Matrix

We keep our verified claims 100% honest and machine-checkable:

- 🟢 **Verified in CI** — Mechanically checked on every PR & Merge Queue commit
- 🟡 **Reference Harness Verified in CI** — Formal AnTT model proved + C/Linux x86-64 reference suite passing; `.rt` machine-code `verdict` landing next
- 🔵 **Spec & Micro-Task Ready** — Frozen `.spec` + task kit under `tasks/`, open for Track-2 PRs
- 🔴 **Planned** — Scheduled in [`BLUEPRINT.md`](./BLUEPRINT.md)

| Pillar | Governance / AnTT Proof (Gate 1–2) | Real-Kernel / Hardware Suite (Gate 3) | `.rt` Machine-Code `verdict` |
| :--- | :---: | :---: | :---: |
| **Frozen Spec & Signature Lock** (`SPEC_LOCK.sha256`, `THEOREM_SIGNATURES.lock`, Default-Deny `CODEOWNERS`) | 🟢 147 locked files + Default-Deny + every public name locked with its meaning (`333`) | 🟢 137/137 guarded scanner, symlink `.cargo`, RCE & anti-hollowing tests | — |
| **Dual-Kernel AnTT Checking** (`judge` + `proved`; upstream states `proved` core rules are Aeneas-verified, Lean proof unpublished) | 🟢 **47 substantive theorems** + 2 boundary stubs (0 axioms; Tier 0.5 models) | 🟢 Exact-hash CI cache + `cargo test` on `antt/` diffs (incl. `books.rs`/`rows.rs` fixes) | 🔵 Independent 3rd checker (`P4-01`) |
| **Compiler Bootstrap & Proofs** (`rattle/`, `682e71a06`) | 🟢 Cold === Incremental bit-identical (`7793d22c...`, [`RFC-0008`](./rfcs/0008-v0-2-compiler-for-gate-4.md)) | 🟢 `//tests/programs/cat` + `13/13` `antt-facade` + `simplify_test` + **289/289** `rattle/tests/errors` (enforced in Gate 4) + `4,092/4,095` `bazel test --define checked=off //...` (`long_tuples` fixed in PR `#47`, 6/6 verified) + 17-case real `.rt` VMA probe (run on `a88499978`) | 🟢 **307/307** `//compiler:proved` + `//compiler:verdicts` PASS (`51m 58s`, `19.61 GiB`). The compiler's own verdict is conditional: it covers its MIR, not its executable, and [assumes 141 axioms](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover) about AnTT |
| **>128 GiB Arena Heap** (`Bitmap64`, `SegmentAddr`, `vma_128gib_stress`) | 🟢 15 theorems (`P1-01b/c`, Tier 0.5) | 🟢 Real `.rt` `library/heap` VMA probe (one mapping per alternating `>= 1.50 MiB` block, so allocation [can fail after ~65,520 blocks](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#whether-an-allocation-fails-varies-from-run-to-run-added-2026-12-23) at `max_map_count=65,530`) + C `test_bitmap64.c` | 🔵 Not started (Issue `#3`) |
| **Guarded Python / C `.so` FFI** (`SliceGuard`, `Tainted<T>`) | 🟢 10 theorems (`P1-02a`, Tier 0.5) | 🟡 C `slice_guard.h` + Python RLE (`RXZ1`) prototype | 🟢 **First verdict: [`slice_guard`](./verified_libs/slice_guard/)**, a program that is proved for every input, checked again by both kernels without the compiler, and also tests the C guard (Gate 4, `Tier 2`). Next: the `.so` wrapper |
| **NUMA `SYS_mbind` Whitelist** (`NumaModel`, `ASM-003`) | 🟢 5 theorems (`P1-03a`, strict `< 2^64`) + 1 `ASM-003` stub | 🟡 278 cases on a real kernel, each policy read back, 32 MiB zero-mutation | 🔵 Wire syscall whitelist into runtime |
| **Zero-Copy Read-Only `mmap` SafeTensors** (`SafeTensors`, `SafeTensorsHeader`, `ASM-002`) | 🟢 11 theorems (`P2-01/03`) + 1 `ASM-002` stub | 🟡 C parser agrees with a second reader on 179,000 files; `F_SEAL_WRITE` EPERM | 🟢 **[`safetensors_check`](./verified_libs/safetensors_check/)**, a program that says whether a file's header is good, proved for every input and checked again by both kernels (Gate 4, `Tier 2`). It reads its input, and maps nothing. Next: the loader |
| **Low-Precision `FP16/BF16/FP8` & AVX2/VNNI** (`QuantMath`) | 🟢 6 theorems (`P3-01/02`, symbolic bounds) | 🟡 C harness: 65,536-dim `i32` overflow-free + 1k AVX2/VNNI diff | 🔴 Compiler intrinsic lowering |
| **Multi-Architecture Target Interface** (`RFC-0001`: ARM64 / GPU) | 🔵 Contract drafted in `rfcs/0001` | 🔴 Planned (v2.0) | 🔴 Planned (v2.0) |

> **Honest Scope Reminder**: The RattleX compiler itself (`682e71a06`, `7793d22c...`) has passed bit-identical zero-seed cold and seeded incremental bootstrap (`Stage 4 === Stage 5`), all **307** `//compiler:proved` tests, and all **289** `rattle/tests/errors/` tests (see [`RFC-0008`](./rfcs/0008-v0-2-compiler-for-gate-4.md)). By upstream's design, the compiler's own verdict stops at MIR and [assumes 141 axioms](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover) about the AnTT functions it calls, so no theorem covers the `build/rattle` executable. Each of these bootstrap and 307-proof runs was made on the audit machine, and CI doesn't repeat them. Also, only two RattleX programs have a machine-code `verdict` so far, [`slice_guard`](./verified_libs/slice_guard/) and [`safetensors_check`](./verified_libs/safetensors_check/), and they are also the only ones at `Tier 2`: both of AnTT's kernels have [checked them again](./docs/DEVELOPING.md#the-recheck-with-both-kernels) without trusting the compiler. RattleX's other AnTT proofs, in `verified_libs/rattlex_core/`, are still standalone `Tier 0.5` mathematical models, and the C/Python suites in Gate 3 are unverified reference/differential prototypes. Remaining open defects (including the 2 remaining compiler-side `KD-008` private-constant forms guarded by Gate 1/4) are tracked in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md). RattleX is not yet a production verified library.

---

## Good Places to Help

Tasks under [`tasks/`](./tasks/) are cut into bounded atomic micro-tasks ($\le$ 1,500 LOC of context, 50–250 LOC of output, and `< 5 s` local verification).

| Task | Can you start today? | Needs the Rattle compiler? | Start here |
| :--- | :--- | :---: | :--- |
| **Look up a slot by its address (`P1-01c`)** | **Yes.** The goal is locked, and the answer is one AnTT file of about 80 lines | No | [Task card](./tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md) |
| **New theorems about the models** | Yes, any time | No | [`docs/DEVELOPING.md`, section 6](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition) |
| **Reproducing the bootstrap** | Yes, with 32 GiB of memory (`682e71a06`: cold `20.28 GiB` in `4h15m`, seeded `9.97 GiB` in `49m`) | It builds it | [RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md) · [Audit log](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md) |
| **A mistake that Gate 3 misses** | Yes, any time: make one in a tested C header, and see whether a test fails | No | [`docs/DEVELOPING.md`, Gate 3](./docs/DEVELOPING.md#gate-3--real-kernel-cpu-differential--guarded-ffi-suites-20s-on-linux-x86-64) |
| **Another program that is proved down to machine code** | Yes, with 8 GiB of memory: ask in [Discussions](https://github.com/rattlex-org/rattlex/discussions) first what it should claim | It downloads it | [`verified_libs/slice_guard/`](./verified_libs/slice_guard/) |
| **Heap, direct I/O, 8-bit floats, VNNI kernels** | Not yet: each issue says what it waits for | Mostly | [#3](https://github.com/rattlex-org/rattlex/issues/3) · [#6](https://github.com/rattlex-org/rattlex/issues/6) · [#7](https://github.com/rattlex-org/rattlex/issues/7) · [#8](https://github.com/rattlex-org/rattlex/issues/8) |

During `v0.x`, a maintainer reviews and approves every pull request after DCO and Gates 1–4 pass. Nothing merges on its own.

> [!TIP]
> **Before you open a pull request from a fork**:
> 1. Sign commits with DCO (`git commit -s`).
> 2. Make sure that the **base repository** is **`rattlex-org/rattlex` (`main`)**, not upstream `anthropics/rattle`.
> 3. Look up in [`CONTRIBUTING.md`](./CONTRIBUTING.md#1-which-rules-apply-to-your-pull-request) whether your change needs an RFC first. Code, proofs and new theorems don't.

---

## Verified Core Modules (`verified_libs/rattlex_core/`, 47 Substantive Zero-Axiom Theorems + 2 Boundary Stubs)

Every item below is checked on every PR by **both** `antt/kernels/judge` and `antt/kernels/proved`, and cryptographically pinned (statement + transitively referenced definitions) in [`THEOREM_SIGNATURES.lock`](./THEOREM_SIGNATURES.lock):

1. **[`Bitmap64.antt`](./verified_libs/rattlex_core/src/Bitmap64.antt)** (`P1-01b`, 11 theorems): 64-slot slab bitmap disjointness, `u64` bound preservation, `alloc`/`free` round-trip, recursive `live_count` decrement on free (`free_preserves_other_slots`), `alloc_slot` soundness, and full exhaustiveness (`alloc_none_iff_full`).
2. **[`SegmentAddr.antt`](./verified_libs/rattlex_core/src/SegmentAddr.antt)** (`P1-01c`, 4 theorems): Segment address bounds, zero `u64` wraparound, slot alignment, and pairwise disjoint byte intervals, for the layouts that `P1-01c SPEC.spec` allows ([RFC-0002](./rfcs/0002-segment-layout.md)). The lookup `ptr_to_slot` is still to be proved.
3. **[`SliceGuard.antt`](./verified_libs/rattlex_core/src/SliceGuard.antt)** (`P1-02a`, 10 theorems): Strict `< 2^64` tainted-slice bounds, element indexing safety, disjointness symmetry, plus executable `validate_slice` & `validate_disjoint_pair` validators with full `Ok`/error-branch soundness proofs matching `P1-02a SPEC.spec`.
4. **[`NumaModel.antt`](./verified_libs/rattlex_core/src/NumaModel.antt)** (`P1-03a`, 5 substantive theorems + 1 definitional `ASM-003` stub): Whitelisted Linux `mbind` transition model rejecting invalid/unaligned ranges and page sizes that aren't powers of two (`is_power_of_two_exact`), strict `addr + len >= 2^64` rejection (`u64_limit_range_rejected`), zero-mask rejection, and valid forwarding (`numa_hint_preserves_memory` is a definitional `refl` model stub backed empirically by Gate 3).
5. **[`SafeTensors.antt`](./verified_libs/rattlex_core/src/SafeTensors.antt)** (`P2-01` + `P2-03`, 5 substantive theorems + 1 definitional `ASM-002` stub): 100 MB header DoS cap, zero-copy read-only `mmap` pointer & element bounds, and non-overlapping relative offsets implying disjoint virtual-address intervals (`readonly_mmap_preserves_view` is a definitional `refl` model stub backed empirically by Gate 3 `F_SEAL_WRITE`).
6. **[`SafeTensorsHeader.antt`](./verified_libs/rattlex_core/src/SafeTensorsHeader.antt)** (`P2-03a`, 6 theorems): the grammar of a `safetensors` header and the rules for its tensors, as [`SPEC.spec`](./tasks/P2-03-safetensors/P2-03a-header-check/SPEC.spec) has them, and a reader that takes one byte at a time. The reader accepts just the files that the rules allow (`accepted_passes`, `passed_is_accepted`), and nothing after a refused start helps (`never_accepted`). The program [`safetensors_check`](./verified_libs/safetensors_check/) is proved against it ([RFC-0007](./rfcs/0007-safetensors-header-check.md)).
7. **[`QuantMath.antt`](./verified_libs/rattlex_core/src/QuantMath.antt)** (`P3-01` + `P3-02`, 6 theorems): Parameterized `FP32`/`FP16`/`BF16`/`FP8` formats, bit-exact `FP32 -> BF16` sign & exponent preservation, VNNI `vpdpbusd` quad-MAC bound, arithmetic `i32` (`< 2^31`) bound given an accumulator $\le k \times 130,560$ up to $k = 16,384$ (65,536 INT8 dims; full dot-product model planned for `v0.3`), single-step linear error induction, and universal symbolic half-step quantization error bounds for all $x \in \mathbb{N}, q > 0$.

---

## Why RattleX? & How It Differs from Upstream

> Read the full founding statement in **[MANIFESTO.en.md](./MANIFESTO.en.md)** ([中文](./MANIFESTO.md)).

Upstream `anthropics/rattle` demonstrated that machine-checked proofs down to machine-code bytes can anchor AI-generated systems software—yet explicitly left the snapshot unmaintained, partially unaudited, and subject to `O(N)` VMA fragmentation on retained alternating zeroed/uninitialized large blocks (`alloc.rt` `LEAST_DECLINING = 1,532 KiB ≈ 1.50 MiB`; measured on the real `.rt` `library/heap`: one mapping per such block, so under the classic `vm.max_map_count = 65,530` allocation can fail after about 65,520 blocks, for example at `62.89 GiB` with `480 KiB` + `1,533 KiB` blocks and at about `512 GiB` with `8 MiB` blocks), all-or-nothing `--unproved` FFI exports, and missing `rattle/library/os` / `std` bindings for safe read-only `mmap`, `O_DIRECT`, and compiler-level low-precision types (while upstream `x86-model/` already models `mbind`, `mmap`, `VPDPBUSD`, `BF16`, `FP16`, and `FP8`).

We believe technology should empower people rather than gatekeep them. Respecting real technical safety does not justify shifting alignment burdens onto lawful independent developers or concentrating frontier infrastructure inside a few institutions. RattleX chooses independence and full open source—proving through verifiable engineering, even under modest compute and model constraints, that community-built tools can turn individual craft into shared public infrastructure.

| Dimension | Upstream `anthropics/rattle` | **RattleX (Roadmap & Current Status)** |
| :--- | :--- | :--- |
| **Governance & Collaboration** | Unmaintained research snapshot; PRs closed | Community-governed, cryptographic `SPEC_LOCK` + `THEOREM_SIGNATURES.lock`, Default-Deny `CODEOWNERS` & Proof-Gated CI |
| **Trust & FFI Model** | Closed island (`.so` FFI requires `proved = False`) | **Tiered Trust (`Verified Core + Guarded Boundary`)**: `SliceGuard` in AnTT, a first program with a machine-code `verdict`, and a C/Python prototype of the boundary |
| **Memory & Modern Compute** | `O(N)` VMA fragmentation on retained `>= 1.50 MiB` alternating blocks (allocation can fail after ~65,520 blocks under `max_map_count = 65,530`); `os`/`std` lacks safe `mmap`/`O_DIRECT` & MIR `fp8`/`bf16` | Attribute-partitioned 64 MiB Arena pooling ($O(W/S)$ mappings, ~64× fewer VMAs) + NUMA locality (`v0.3`+), read-only `mmap` SafeTensors (prototype), `O_DIRECT` (`P2-02`), & VNNI/low-precision wiring on upstream `x86-model` |
| **Verification Assurance** | Single-kernel check; x86-64 Linux only | Dual-kernel (`judge` + `proved`, upstream Lean proof unpublished) + signature-locked CI + real-kernel diff suites + `RFC-0001` target interface |

**Everyone contributes to one shared foundation; that foundation serves everyone in return.**

---

## Repository Map & Key Documents

- [`verified_libs/`](./verified_libs/) — Dual-kernel AnTT formal modules (`rattlex_core/`), programs proved down to machine code (`slice_guard/`, `safetensors_check/`), and Gate 3 C differential harnesses (see [`verified_libs/README.md`](./verified_libs/README.md))
- [`prototypes/`](./prototypes/) — Unverified experimental prototypes (e.g. `ffi_guard_python_demo/` RLE + Python `memoryview` bridge exercising `slice_guard.h`; real `.rt` `zlib` bindings are scheduled for `v0.3` or later)
- [`runtime/`](./runtime/) — Large-memory Arena heap (`arena_heap/`), Guarded FFI C headers (`ffi_guard/`), and LLVM-exception runtime code
- [`tasks/`](./tasks/) — Self-contained bounded micro-task kits ($\le$ 1,500 LOC context, `< 5 s` local verify; `NorthStar.spec`, `SPEC.spec`, `CONTEXT.md`, `verify_task.sh`)
- [`docs/UPSTREAM_AUDIT_BASELINE.md`](./docs/UPSTREAM_AUDIT_BASELINE.md) — Machine-counted `U0-01` baseline audit of upstream `rattle/`, `antt/`, and `x86-model/`
- [`models/`](./models/) — Syscall transition models & real-kernel differential fuzz harnesses
- [`rattle/`](./rattle/), [`antt/`](./antt/), [`x86-model/`](./x86-model/) — Upstream compiler, cubical proof assistant, and formal x86-64 model
- Governance & Docs: [`GOVERNANCE.md`](./GOVERNANCE.md) · [`MAINTAINERS.md`](./MAINTAINERS.md) · [`NORTH_STAR.md`](./NORTH_STAR.md) · [`BLUEPRINT.md`](./BLUEPRINT.md) · [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) · [`CONTRIBUTING.md`](./CONTRIBUTING.md) · [`docs/DEVELOPING.md`](./docs/DEVELOPING.md) · [`docs/TASK_SLICING_GUIDE.md`](./docs/TASK_SLICING_GUIDE.md) · [`SUPPORT.md`](./SUPPORT.md) · [`SECURITY.md`](./SECURITY.md) · [`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md) · [`CHANGELOG.md`](./CHANGELOG.md)

---

## License & Attribution

- Main repository: **[Apache License 2.0](./LICENSE)**.
- Newly authored runtime & verified libraries (`runtime/`, `verified_libs/`): **`Apache-2.0 WITH LLVM-exception`** ([`runtime/LLVM-EXCEPTION.txt`](./runtime/LLVM-EXCEPTION.txt)) so downstream binaries—proprietary or GPLv2—link without license conflict.
- Upstream copyright notices, third-party attributions, and non-affiliation disclaimer: **[`NOTICE`](./NOTICE)**.
