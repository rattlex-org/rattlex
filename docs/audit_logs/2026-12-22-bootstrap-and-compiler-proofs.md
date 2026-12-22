# Public Audit Record — Compiler Bootstrap, Self-Proofs (`307/307`), & Real `.rt` Heap VMA Probe (2026-12-22)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md) (Principle 4, `v0.x` solo-maintainer Bootstrap Phase), this record publishes the complete, independently verifiable evidence for RattleX's first cold bootstrap, incremental bootstrap on `main`, full compiler self-proof verification (`//compiler:proved` + `//compiler:verdicts`), and real `.rt` `library/heap` VMA measurements.

- **Lightweight text evidence & SHA-256 manifest committed in-tree**: [`docs/audit_logs/evidence/2026-12-22-a88499978/`](./evidence/2026-12-22-a88499978/)
- **Full binary archives & unabridged logs (44 MB / 69 MB / 45 KB / 84 KB)**: GitHub Pre-Release [`bootstrap-a88499978`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-a88499978)

---

## 1. Machine & Toolchain Environment

| Parameter | Value |
| :--- | :--- |
| **Host** | GCP Compute Engine `n2-custom-12-65536` (`us-central1-c`, deleted after artifact harvest) |
| **CPU / RAM / Disk** | 12 vCPU Intel Xeon (`AVX2` verified) · 62 GiB RAM · 150 GB Balanced Persistent Disk |
| **OS / Kernel** | Debian 13 · `Linux 6.12.121+deb13-cloud-amd64 #1 SMP PREEMPT_DYNAMIC x86_64` |
| **Rust Toolchain** | `nightly-2026-08-15-x86_64-unknown-linux-gnu` + `x86_64-unknown-linux-musl` (pinned by `antt/rust-toolchain.toml`) |
| **Bazel / GCC** | `bazel 9.3.1` (via GPG-verified Bazelisk) · `gcc (Debian 14.2.0-19) 14.2.0` |

---

## 2. Reproducible Compiler Bootstraps (`Stage 4 === Stage 5`)

| Dimension | Cold Bootstrap (`6d4bbcbae`) | Incremental Bootstrap (`a88499978`) |
| :--- | :--- | :--- |
| **Git Commit** | `6d4bbcbae` (includes first `P0-04` AnTT fixes) | `a88499978409f9139ec0da1006889b8b4e056633` (clean tree, includes `8e458abaa` 4-site `antt/` security fixes + Round-3 CI hardening) |
| **Command** | `./bootstrap.sh` (from source, zero prebuilt Rattle binary) | `./bootstrap.sh ~/seed_rattle_6d4bbcbae` |
| **Seed Binary** | None (full source bootstrap via AnTT) | `b3ca61e7dd5938bb5157ce130fb6f507fb4a5f29d00d31fc44000b109415ddcb` |
| **Total Elapsed** | **`204m 59s`** (`12,299s`) | **`40m 49s`** (`2,449s`, **5.0x faster**) |
| **Peak Used RAM** | **`20.33 GiB`** (`20,816 MiB`, 12-core parallel Stage 1; single-process max RSS `7.29 GiB`) | **`8.76 GiB`** (`9,188,348 KiB` — reproducible on any 16 GiB dev box) |
| **Per-Stage Breakdown** | S0 `14m46s` (`9.33 GiB`) · S1 `132m59s` (`20.33 GiB`) · S2 `42m33s` (`9.78 GiB`) · S3 `9m28s` (`1.68 GiB`) · S4 `3m17s` (`2.24 GiB`) · S5 `1m56s` (`2.44 GiB`) | S0 `4m02s` · **S1 `9s`** · S2 `21m52s` · S3 `9m27s` · S4 `3m15s` · S5 `2m03s` |
| **Fixed Point** | **`Stages 4 and 5 are equal`** (`Exit code: 0`) | **`Stages 4 and 5 are equal`** (`Exit code: 0`) |
| **`build/rattle` SHA-256** | `b3ca61e7dd5938bb5157ce130fb6f507fb4a5f29d00d31fc44000b109415ddcb` (`106.69 MiB`, static-pie ELF) | **`b60672d0bc654f29e964e549c9766d07a33ba55ccc137c56ed0d574c39768ceb`** (`106.70 MiB`, static-pie ELF) |

### Why the Two `build/rattle` Hashes Differ & Trusting-Trust Boundary
- Between `6d4bbcbae` and `a88499978`, `rattle/` and `x86-model/` had **zero changes**, while `8e458abaa` patched four additional deserialization decoders in `antt/`. Two of those (`antt-formats/src/rows.rs` `Object::takes`/`Rows::from` and `parts/index.rs:marks_of`, wired through `antt-elab`) are compiled into the `image` binary embedded inside `build/rattle`, producing the new deterministic fixed point `b60672d0...`.
- **Transparency note (seed trust)**: The incremental build on `a88499978` trusts the `6d4bbcbae` cold seed (`b3ca61e7...`) built from source on the same machine three hours earlier. Before cutting any non-alpha release tag (`v0.1` / `v0.2`), RattleX will run a clean from-source cold bootstrap directly on the release commit to verify bit-identical convergence with zero seed trust.

---

## 3. Compiler Own Proofs, Verdicts & Real Program Execution (`a88499978`)

Bootstrap alone (`Stage 4 === Stage 5`) checks deterministic self-compilation with `--unproved`; it does **not** check the compiler's own proofs. Immediately after bootstrapping `a88499978` (`Git dirty: 0 files`, `build/rattle` `b60672d0...`), we ran the full Bazel proof and verification suite from scratch (`--define checked=off`, default):

| Step | Command | Result | Elapsed | Verified Scope |
| :--- | :--- | :---: | :---: | :--- |
| **Step 1** | `echo hello \| bazel run //tests/programs/cat` | **PASS (`RC=0`)** | `4m 44s` (`284s`) | Proved program logic, full standard library, and `cat` machine-code verdict; executed binary and verified `stdout=[hello]` |
| **Step 2** | `bazel test //library/heap/tests/stress:all //library/heap/tests/zeros:all //library/heap/tests/trim:all` | **6 / 6 PASS (`RC=0`)** | `3s` | Real `.rt` multi-threaded heap stress, zeroing, and trim baseline + test suites |
| **Step 3** | `bazel test //compiler:proved //compiler:verdicts` | **307 / 307 PASS (`RC=0`)** | `46m 29s` (`2,789s`) | 3,660 Bazel actions; all 307 compiler proof tests and all 20 `//compiler:verdicts` (including `bootstrap`, `rattle`, `verified`, `rattle_format`, `stack_depth`, `tracer`) |

- **Resource Telemetry**: Total elapsed **`51m 17s`** (`3,077s`) · Peak Used RAM **`18.67 GiB`** (`19,573,640 KiB`) · Disk after run **`91 GB / 148 GB`** (`64%`, `52 GB` free — confirming upstream's 100 GB disk guidance).
- **Local Static-PIE Smoke Test**: Extracted `build/rattle` (`b60672d0...`) on a separate x86-64 Linux host and confirmed `ELF 64-bit LSB pie executable, x86-64, static-pie linked` executes directly with `--help` exposing `logic`, `contracts`, `theorem`, `typing`, and `verdict`.

---

## 4. Real `.rt` `library/heap` VMA Probe (`a88499978`, Linux 6.12)

Prior C simulations (`runtime/arena_heap/bench/vma_128gib_stress.c`) modeled `alloc.rt` offline. Using the freshly bootstrapped `build/rattle` (`b60672d0...`) and the real Bazel-compiled `library/{core,os,access,heap,global,alloc,std}` (with zero modifications to `rattle/`), we compiled and executed [`06_heap_vma_probe.rt`](./evidence/2026-12-22-a88499978/06_heap_vma_probe.rt) across 17 scenarios under both Debian 13's default `vm.max_map_count = 1,048,576` and classic Linux's default `vm.max_map_count = 65,530` (full output in [`05_real_rt_heap_vma_probe_a88499978.txt`](./evidence/2026-12-22-a88499978/05_real_rt_heap_vma_probe_a88499978.txt)):

| Scenario (Unzeroed / Zeroed Alternating) | `max_map_count = 1,048,576` | `max_map_count = 65,530` |
| :--- | :--- | :--- |
| **`480 KiB` alt × 140,000** (`64.1 GiB`) | `hit_wall=0`, `vma_delta = 2` (merged) | `hit_wall=0`, `vma_delta = 2` |
| **`1,000 KiB` alt × 140,000** (`133.5 GiB`) | `hit_wall=0`, `vma_delta = 2` (merged) | `hit_wall=0`, `vma_delta = 1` |
| **`480 KiB` + `1,533 KiB` alt × 140,000** | `hit_wall=0`, **`vma_delta = 139,995`** (`1.00 VMA/blk`) | **`hit_wall=1` HARD OOM** at **`65,523` blocks (`62.89 GiB`)**, `vma_peak = 65,531` |
| **`1,533 KiB` / `2 MiB` / `8 MiB` alt × 140,000** | `hit_wall=0`, **`vma_delta = 140,000`** (`1.00 VMA/blk`) | `hit_wall=0`, capped at `vma_peak = 65,530` (209 GiB / 280 GiB / 1.12 TiB; see parity note) |
| **`64 MiB` alt × 3,200** (`200 GiB`) | `hit_wall=0`, `vma_delta = 3,200` | (well below `65,530`) |
| **`2 MiB` sliding window 64 + `deallocate` + `release_kept`** (20,000 allocs / `40 GiB`) | `hit_wall=0`, `vma_peak = 73`, `vma_after_release = 9` (exact baseline; **zero VMA leak**) | `hit_wall=0`, `vma_peak = 73`, `vma_after_release = 9` |
| **`2 MiB` 4-thread concurrent alt × 140,000** (`273.4 GiB`) | `hit_wall=0`, `vma_delta = 65,583` (~0.47 VMA/blk, linear `O(N)`) | `hit_wall=0`, `vma_delta = 60,250` |

### Key Finding Missed by C Simulations (Frontier-VMA Parity)
In `rattle/compiler/backend/runtime/src/pages.rt` (`advise_on_huge_pages`), Rattle executes `mmap` first and then calls `madvise(MADV_NOHUGEPAGE)` for `>= 1,532 KiB` zeroed blocks while ignoring `madvise` failure. When a process reaches `vm.max_map_count = 65,530`, behavior bifurcates on **frontier-VMA flag parity**:
- If the frontier VMA at the limit carries `VM_NOHUGEPAGE` (observed in `D3`: `480 KiB + 1,533 KiB`), the next plain `mmap` cannot merge into it and **immediately fails with `ENOMEM` (`hit_wall = 1` at `62.89 GiB`)**.
- If the frontier VMA happens to be plain (observed in `D4/D5/D6`), the next `mmap` merges into it first and the subsequent `madvise(MADV_NOHUGEPAGE)` silently fails with `-ENOMEM`, accidentally allowing further merges at `65,530` live VMAs.

**Roadmap Calibration**: Upstream `library/heap` works well under sliding-window free (zero VMA leak) and modern `max_map_count = 1,048,576`, while exhibiting genuine `O(N)` VMA fragmentation (`1 VMA/block`) for retained `>= 1,532 KiB` alternating blocks and fragile frontier-parity OOM at `62.89 GiB` under `max_map_count = 65,530`. RattleX therefore prioritizes **`SliceGuard.rt`** as our first end-to-end `.rt` machine-code `verdict` before deciding on minimal patches vs. fixed-slab Arena pooling for deterministic `O(1)` VMA + NUMA locality.

---

## 5. Independent Verification Commands

Auditors can verify the in-tree text evidence and Release assets directly:

```bash
# 1. Verify in-tree evidence hashes
(cd docs/audit_logs/evidence/2026-12-22-a88499978 && grep -E '^[0-9a-f]{64}  0' SHA256SUMS.txt | sha256sum -c)

# 2. Download the 44 MB a88499978 incremental archive & 45 KB proof log archive from Release bootstrap-a88499978, verify SHA-256, and run a 40-minute seeded reproduction (~9 GiB RAM)
sha256sum rattlex-bootstrap-inc-a88499978.tar.gz rattlex-compiler-proofs-a88499978.tar.gz
tar -xzf rattlex-bootstrap-inc-a88499978.tar.gz build/rattle
sha256sum build/rattle   # expected: b60672d0bc654f29e964e549c9766d07a33ba55ccc137c56ed0d574c39768ceb
cd rattle && ./bootstrap.sh ../build/rattle
```
