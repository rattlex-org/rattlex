# Public Audit Record — Compiler Bootstrap, Compiler Proofs (`307/307` tests), & Real `.rt` Heap VMA Probe (2026-12-22)

> **Corrected on 2026-12-23.** The first version didn't say that the compiler's own verdict is conditional, overstated several capacities, and presented one run's `62.89 GiB` as a fixed limit. [Section 6](#6-corrections-2026-12-23) lists every change. The evidence files of 2026-12-22 are unchanged.

Per [`GOVERNANCE.md`](../../GOVERNANCE.md) (Principle 4, `v0.x` solo-maintainer Bootstrap Phase), this record publishes the complete, independently verifiable evidence for RattleX's first cold bootstrap, incremental bootstrap on `main`, the compiler's proofs (`//compiler:proved` + `//compiler:verdicts`), and real `.rt` `library/heap` VMA measurements.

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
| **Step 3** | `bazel test //compiler:proved //compiler:verdicts` | **307 / 307 tests PASS (`RC=0`)** | `46m 29s` (`2,789s`) | 3,660 Bazel actions; all 307 tests of `//compiler:proved`, and all 20 programs of `//compiler:verdicts` (including `bootstrap`, `rattle`, `verified`, `rattle_format`, `stack_depth`). **3 of those 20 verdicts are conditional, and the compiler's own is one of them**: see below |

- **Resource Telemetry**: Total elapsed **`51m 17s`** (`3,077s`) · Peak Used RAM **`18.67 GiB`** (`19,573,640 KiB`) · Disk after run **`91 GB / 148 GB`** (`64%`, `52 GB` free — confirming upstream's 100 GB disk guidance).
- **Local Static-PIE Smoke Test**: Extracted `build/rattle` (`b60672d0...`) on a separate x86-64 Linux host and confirmed `ELF 64-bit LSB pie executable, x86-64, static-pie linked` executes directly with `--help` exposing `logic`, `contracts`, `theorem`, `typing`, and `verdict`.

### What These Results Cover

- **The compiler's own verdict is conditional.** `//compiler/cli/rattle:rattle` calls AnTT as foreign code. Its verdict covers the compiler's MIR, not its executable, and it assumes **141 axioms**: the contracts of the AnTT functions it calls, which nothing here proves. The log says so itself: "this verdict is conditional: the program's MIR keeps `main`'s contract if these axioms hold", and "No theorem covers the executable".
- **Two test programs have the same condition**, with the same 141 axioms: `//compiler/proving/quote/tests:names.proved` and `//compiler/proving/statements/tests/check:check.proved`. The log prints no condition for the other 17 verdicts.
- **What is proved differs by part.** Upstream proves that the backend's output matches its MIR. For the front end, the prover and the command line, the proofs mostly show safety, and none relates Rattle source to MIR.
- **`build/rattle` isn't made by this verdict.** `bootstrap.sh` builds it with `--unproved`, so trusting that binary also means trusting the bootstrap of Section 2.
- **This is upstream's design, not a RattleX regression.** Upstream describes it in [What the compiler's own proofs say](../../rattle/docs/THREAT_MODEL_DETAILS.md#what-the-compilers-own-proofs-say). It also provides `//compiler/cli/verified`, the compiler without its prover, whose verdict has no such condition.

Anyone can repeat the count on the log in the Release's `rattlex-compiler-proofs-a88499978.tar.gz`:

```bash
# The conditional verdicts. Expected: names.proved, check.proved and rattle
awk '/^INFO: From Checking the verdict of/ {v = $NF} /this verdict is conditional/ {print v}' compiler_proofs_a88499978.log
# Their axioms. Expected: 141
grep '^axiom ' compiler_proofs_a88499978.log | sort -u | wc -l
```

---

## 4. Real `.rt` `library/heap` VMA Probe (`a88499978`, Linux 6.12)

Prior C simulations (`runtime/arena_heap/bench/vma_128gib_stress.c`) modeled `alloc.rt` offline. Using the freshly bootstrapped `build/rattle` (`b60672d0...`) and the real Bazel-compiled `library/{core,os,access,heap,global,alloc,std}` (with zero modifications to `rattle/`), we compiled and executed [`06_heap_vma_probe.rt`](./evidence/2026-12-22-a88499978/06_heap_vma_probe.rt) across 17 scenarios under both Debian 13's default `vm.max_map_count = 1,048,576` and classic Linux's default `vm.max_map_count = 65,530` (full output in [`05_real_rt_heap_vma_probe_a88499978.txt`](./evidence/2026-12-22-a88499978/05_real_rt_heap_vma_probe_a88499978.txt)):

| Scenario (Unzeroed / Zeroed Alternating) | `max_map_count = 1,048,576` | `max_map_count = 65,530` |
| :--- | :--- | :--- |
| **`480 KiB` alt × 140,000** (`64.1 GiB`) | `hit_wall=0`, `vma_delta = 2` (merged) | `hit_wall=0`, `vma_delta = 2` |
| **`1,000 KiB` alt × 140,000** (`133.5 GiB`) | `hit_wall=0`, `vma_delta = 2` (merged) | `hit_wall=0`, `vma_delta = 1` |
| **`480 KiB` + `1,533 KiB` alt × 140,000** | `hit_wall=0`, **`vma_delta = 139,995`** (`1.00 VMA/blk`) | **`hit_wall=1`**: allocation failed after `65,523` blocks (`62.89 GiB`), `vma_peak = 65,531` in this run |
| **`1,533 KiB` / `2 MiB` / `8 MiB` alt × 140,000** | `hit_wall=0`, **`vma_delta = 140,000`** (`1.00 VMA/blk`) | `hit_wall=0` in this run, with `vma_peak = 65,530` (`204.7 GiB` / `273.4 GiB` / `1.07 TiB` allocated). Other runs fail at the limit: see below |
| **`64 MiB` alt × 3,200** (`200 GiB`) | `hit_wall=0`, `vma_delta = 3,200` | (well below `65,530`) |
| **`2 MiB` sliding window 64 + `deallocate` + `release_kept`** (20,000 allocs / `39.06 GiB`) | `hit_wall=0`, `vma_peak = 73`, `vma_after_release = 9` (exact baseline for this order of freeing) | `hit_wall=0`, `vma_peak = 73`, `vma_after_release = 9` |
| **`2 MiB` 4-thread concurrent alt × 140,000** (`273.4 GiB`) | `hit_wall=0`, `vma_delta = 65,583` (~0.47 VMA/blk, linear `O(N)`) | `hit_wall=0`, `vma_delta = 60,250` |

### Key Finding Missed by C Simulations (Frontier-VMA Parity)
In `rattle/compiler/backend/runtime/src/pages.rt` (`advise_on_huge_pages`), Rattle executes `mmap` first and then calls `madvise(MADV_NOHUGEPAGE)` for `>= 1,532 KiB` zeroed blocks while ignoring `madvise` failure. When a process reaches `vm.max_map_count = 65,530`, the outcome depends on the flags of the **last VMA at that moment**:
- If the frontier VMA at the limit carries `VM_NOHUGEPAGE` (as in `D3`: `480 KiB + 1,533 KiB`), the next plain `mmap` cannot merge into it and **fails with `ENOMEM`**.
- If the frontier VMA happens to be plain (as in `D4/D5/D6`), the next `mmap` merges into it first and the subsequent `madvise(MADV_NOHUGEPAGE)` silently fails with `-ENOMEM`, accidentally allowing further merges at `65,530` live VMAs.

### Whether an Allocation Fails Varies from Run to Run (Added 2026-12-23)

The unmodified probe was run again on another machine (Linux 6.18), 20 times per scenario, at the classic limit and at one above it. Each cell counts the runs in which an allocation failed (full output in [`01_heap_rerun.txt`](./evidence/2026-12-23-heap-rerun/01_heap_rerun.txt)):

| Scenario (Alternating, × 140,000) | On 2026-12-22, `65,530` (1 run) | Rerun, `65,530` | Rerun, `65,531` | Allocated when it failed |
| :--- | :---: | :---: | :---: | :---: |
| `480 KiB` + `1,533 KiB` | failed | 4 of 20 | 16 of 20 | `62.89 GiB` |
| `1,533 KiB` | passed | 18 of 20 | 4 of 20 | `95.79 GiB` |
| `2 MiB` | passed | 20 of 20 | 0 of 20 | `127.97 GiB` |
| `8 MiB` | passed | 20 of 20 | 0 of 20 | `511.88 GiB` |

- **What is stable**: every such pattern uses one mapping per block, and reaches the limit after about 65,520 blocks. From there, an allocation can fail.
- **What isn't**: whether it does fail. Raising the limit by one reverses most results. The same program can also fail in one run and pass in the next, since Linux randomizes its addresses. With that randomization off (`setarch -R`), all 10 runs of each scenario agreed.
- **So `62.89 GiB` is one scenario's capacity at the limit, not a threshold of the heap.** Larger blocks reach the same number of mappings at a larger capacity.
- **Freeing gives mappings back only in some orders.** Sliding-window freeing returned to the baseline in all 5 runs. Freeing every second one of 140,000 `480 KiB` blocks instead raised the count from 13 mappings to the limit in all 5 runs, and in 4 of them the heap then failed to allocate a second `3.75 MiB` block ([`02_free_every_second_block.rt`](./evidence/2026-12-23-heap-rerun/02_free_every_second_block.rt)).

**Roadmap Calibration**: Upstream `library/heap` works well under sliding-window freeing and with `max_map_count = 1,048,576`, the default of the Debian 13 host above. Retained alternating blocks of `>= 1,532 KiB` take one mapping each (`O(N)`), so under `max_map_count = 65,530` allocation can fail after about 65,520 of them. RattleX therefore prioritizes **`SliceGuard.rt`** as our first end-to-end `.rt` machine-code `verdict` before deciding in `v0.2` on minimal patches vs. 64 MiB attribute-partitioned Arena pooling ($O(W/S)$ mappings, ~64× fewer VMAs) + NUMA locality.

---

## 5. Independent Verification Commands

Auditors can verify the in-tree text evidence and Release assets directly:

```bash
# 1. Verify in-tree evidence hashes
(cd docs/audit_logs/evidence/2026-12-22-a88499978 && grep -E '^[0-9a-f]{64}  0' SHA256SUMS.txt | sha256sum -c)
(cd docs/audit_logs/evidence/2026-12-23-heap-rerun && sha256sum -c SHA256SUMS.txt)

# 2. Download the 44 MB a88499978 incremental archive & 45 KB proof log archive from Release bootstrap-a88499978, verify SHA-256, and run a 40-minute seeded reproduction (~9 GiB RAM)
sha256sum rattlex-bootstrap-inc-a88499978.tar.gz rattlex-compiler-proofs-a88499978.tar.gz
tar -xzf rattlex-bootstrap-inc-a88499978.tar.gz build/rattle
sha256sum build/rattle   # expected: b60672d0bc654f29e964e549c9766d07a33ba55ccc137c56ed0d574c39768ceb
cd rattle && ./bootstrap.sh ../build/rattle
```

---

## 6. Corrections (2026-12-23)

| Place | Before | Now | Why |
| :--- | :--- | :--- | :--- |
| Title, Section 3 | "Self-Proofs (`307/307`)", with no condition | 307 tests pass; 3 of the 20 verdicts, the compiler's own among them, are conditional on 141 axioms and stop at MIR | The log states the condition, and this record left it out |
| Section 3, Step 3 | `tracer` listed among the 20 verdicts | Removed | A test in `//compiler:proved` checks the tracer's verdict, so it isn't one of the 20 |
| Section 4, `1,533 KiB` / `2 MiB` / `8 MiB` | 209 GiB / 280 GiB / 1.12 TiB | `204.7 GiB` / `273.4 GiB` / `1.07 TiB` | The probe prints MiB, which had been divided by 1,000 instead of 1,024 |
| Section 4, sliding window | `40 GiB` | `39.06 GiB` | The same mistake |
| Section 4, key finding | A hard failure at `62.89 GiB` for one pair of sizes, and none for the others | Any of these patterns can fail at the limit, and the result changes from run to run | The first version drew this from one run of each scenario |
| Section 4, freeing | "zero VMA leak" | True of sliding-window freeing; freeing every second block raises the count to the limit | Only one order of freeing had been measured |

No measurement of 2026-12-22 was changed or withdrawn: its evidence files keep their hashes.
