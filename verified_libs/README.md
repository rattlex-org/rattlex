# `verified_libs/` — Verification Scope & Boundary Notice

To avoid any ambiguity between formally verified code and empirical reference/differential harnesses, every subdirectory under `verified_libs/` is explicitly classified below:

| Path | Classification | Mechanically Checked By | Notes |
| :--- | :--- | :--- | :--- |
| `verified_libs/rattlex_core/` | **Formally Verified (AnTT Dual-Kernel, Zero Axioms)** | Gate 2 (`antt check` + `antt-core --kernel both` + `THEOREM_SIGNATURES.lock`) | Pure mathematical models & theorems checked by both `antt/kernels/judge` and Aeneas-verified `antt/kernels/proved`. Definitional `refl` boundary stubs (`ASM-002`/`ASM-003`) are explicitly labeled and separated from substantive proofs. |
| [`verified_libs/slice_guard/`](./slice_guard/) | **Proved Down to Machine Code (Zero Axioms)** | Gate 4 (`scripts/check_verdicts.py`, with the bootstrapped compiler), and its recheck (`scripts/recheck_verdicts.py`, with both kernels and without the compiler) | A program that uses the checks of `SliceGuard.antt`, with a claim for every list of arguments. It is `Tier 2`, and the only one so far. |
| `verified_libs/safetensors/` | **Tests of an Unverified C Parser (Tier 0 / Gate 3)** | Gate 3 (`gcc -Werror`, gcc's sanitizers + Linux kernel execution) | Tests [`runtime/safetensors/safetensors_header.h`](../runtime/safetensors/safetensors_header.h) on a sealed file that is mapped read-only, at the edges of the format's rules, and against a second reader on 179,000 files. An accepted file meets the conditions in `SafeTensors.antt`, but only these tests show that. |
| `verified_libs/quant_kernels/test_quant_vnni_diff.c` | **Unverified C Differential & SIMD Harness (Tier 0 / Gate 3)** | Gate 3 (`gcc -Werror` + x86-64 CPU execution) | Empirically cross-checks `QuantMath.antt` bounds against scalar/AVX2/VNNI implementations. Not yet lowered through `.rt` compiler intrinsics. |

> **Where did the Python/C FFI guard demo move?**
> The unverified C RLE (`RXZ1`) + Python `memoryview` FFI-guard prototype (`P1-02b`/`P1-02c`) was moved out of `verified_libs/zlib/` into [`prototypes/ffi_guard_python_demo/`](../prototypes/ffi_guard_python_demo/) (and `runtime/ffi_guard/guarded_rle_demo.c`) so `verified_libs/` never implies an unverified C demo is verified `zlib`. Real `.rt` `rattle/examples/zlib` guarded bindings will land under `verified_libs/` only after `rattle/bootstrap.sh` compiles and proves the `.rt` target.
