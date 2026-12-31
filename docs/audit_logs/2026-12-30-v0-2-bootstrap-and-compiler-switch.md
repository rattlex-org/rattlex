# `v0.2` Compiler Bootstrap & Gate 4 Switch Audit Record (`bootstrap-682e71a06`)

- **Date**: 2026-12-30
- **Immutable bootstrap source commit**: `682e71a06fbcc443c6fa96ba49cb56e3ea04edc4` (preserved in `main` via merge commit; never rebased after bootstrap)
- **RFC**: [`rfcs/0008-v0-2-compiler-for-gate-4.md`](../../rfcs/0008-v0-2-compiler-for-gate-4.md)
- **Release**: [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)
- **Previous compiler**: `bootstrap-af61b0992` (`2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944`, [RFC-0006](../../rfcs/0006-new-compiler-for-gate-4.md))

---

## 1. Cloud Environment

All cloud bootstrap and Bazel verification steps ran on a single ephemeral GCP VM (`rattlex-v02-bootstrap`, `n2-custom-12-65536`, `us-central1-c`), which was deleted immediately after local SHA-256 verification of all harvested artifacts:

- **CPU**: 12 vCPU `Intel(R) Xeon(R) CPU @ 2.80GHz` (`avx2`, `avx512f`, `avx512_vnni`)
- **Memory**: 62 GiB RAM, 0 swap
- **Disk**: 217 GiB SSD
- **OS / Kernel**: Debian 13 (`Linux 6.12.121+deb13-cloud-amd64`)
- **Toolchain**: `gcc 14.2.0`, `bazel 9.3.1`, `rustc 1.99.0-nightly (d453bdd8f 2026-08-14)` (from `antt/rust-toolchain.toml`)

---

## 2. Bit-Identical Incremental & Zero-Seed Cold Bootstrap Hashes

Before running `07_cold_bootstrap`, all caches and prebuilt compilers (`~/.cache/bazel`, `~/rattlex/rattle/build`, `~/rattlex/antt/target`, `~/seed`) were deleted and verified absent (`5.6 GiB / 217 GiB` disk used), and `git rev-parse HEAD` + `git status --porcelain` confirmed clean commit `682e71a06fbcc443c6fa96ba49cb56e3ea04edc4`.

Every single binary from Stage 2 through Stage 5, `build/rattle`, and `image` matched byte-for-byte between the seeded incremental build (`48m 37s`, peak `9.97 GiB`, seed `2f959390…`) and the zero-seed cold build (`255m 02s`, peak `20.28 GiB`, `cmp` exit 0, `diff -u` empty):

| Artifact | Incremental SHA-256 | Zero-Seed Cold SHA-256 | Match |
| :--- | :--- | :--- | :---: |
| `build/rattle` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | Exact (`cmp` = 0) |
| `build/stage4/rattle` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | Exact |
| `build/stage5/rattle` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` | Exact |
| `build/stage2/rattle` | `60e9fd81403da1dfb5f1aced8a26e16f86641a80e4be6e5c9e54ef879330211f` | `60e9fd81403da1dfb5f1aced8a26e16f86641a80e4be6e5c9e54ef879330211f` | Exact |
| `build/stage3/rattle` | `1ff1990ec12d999c3acf664b66565df957b2efed5a0c8eeef176bb81ceb93ad5` | `1ff1990ec12d999c3acf664b66565df957b2efed5a0c8eeef176bb81ceb93ad5` | Exact |
| `build/cargo/.../image` | `258bdc9d3462344ab5b9b717e37f68087e303560a8108ea41b5e78ac6421771b` | `258bdc9d3462344ab5b9b717e37f68087e303560a8108ea41b5e78ac6421771b` | Exact |

Archive SHA-256 checksums verified locally after download:
- `rattlex-bootstrap-cold-682e71a06.tar.gz`: `7efc7965f1648441bf77c75431dbe80e0351d91d535fe4274e10a8ce209da982`
- `rattlex-bootstrap-inc-682e71a06.tar.gz`: `8a7ed8ff249e4b3b2974b9a4cc0618b5eec14aba90b5aa59c3e10dcf18f46d60`
- `rattlex-v02-cloud-logs-682e71a06.tar.gz`: `ee9734dcbe5a38067feff42d8039a097a4f127ac318b02eac9d5331d468cc275`

---

## 3. Cloud Step-by-Step Verification Summary

| Step | Command / Scope | Result | Elapsed | Peak RAM | Notes |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `00_setup` | Toolchain & repo clone at `682e71a06` | PASS | `0m 53s` | `2.17 GiB` | Clean checkout verified |
| `01_inc_bootstrap` | `./bootstrap.sh ~/seed/rattle` (`2f959390…`) | PASS | `48m 37s` | `9.97 GiB` | `Stage 4 === Stage 5 === 7793d22c…` |
| `02_facade` | `bazel test //compiler/antt-facade/...` | PASS (13/13) | `7m 10s` | `9.56 GiB` | All 13 Rust integration test suites pass |
| `03_kd008_and_gate4` | `KD-008` (8+2) + root `pub const` (2) + `KD-007` (3) + `slice_guard` Gate 4 | PASS | `15m 00s` | `9.98 GiB` | `slice_guard` verdict `5d2d857b…`; note: cloud wrapper omitted `--caches` when invoking `recheck_verdicts.py`, so dual-kernel recheck was run locally in full (Section 4) |
| `04_simplify_and_cat` | `simplify_test` + `//tests/programs/cat` | PASS | `10m 37s` | `22.61 GiB` | Verifies the 33 `CV`/`HV` → `cv`/`hv` lemma renames |
| `05_proved_and_errors` | `//compiler:proved`, `//compiler:verdicts`, `//tests/errors/...` | PASS (307/307; 289/289) | `51m 58s` | `19.61 GiB` | `//compiler:proved` `2906.0s` (307/307), `//compiler:verdicts` `208.8s`, `//tests/errors/...` `3.6s` (289/289) |
| `06_all_tests` | `bazel test --define checked=off //...` | **4,092 / 4,095 PASS** | `149m 06s` | `17.66 GiB` | Only 3 failures, all under `//tests/language/long_tuples` (`long_tuples.baseline_test`, `long_tuples_interpreter_test`, `long_tuples_test`), caused by pre-existing PR `#31` (`de832370d`) removing `Default` on >12-tuples (`main.rt:189`). Zero `KD-008` regressions |
| `07_cold_bootstrap` | Zero-cache `./bootstrap.sh` (no seed) | **PASS** | `255m 02s` | `20.28 GiB` | All 6 binaries bit-for-bit identical to `01_inc_bootstrap` (`7793d22c…`) |
| `08_long_tuples_retest` | Separate copy + `long_tuples_test.patch` + `bazel test --define checked=off //tests/language/long_tuples/...` using cold-bootstrapped `build/rattle` | **PASS (6/6)** | `7m 07s` | `17.27 GiB` | All 3 `long_tuples` targets and all 3 `long_tuples/proved` targets pass (`exit 33` / exact `stdout` match); fix merged in PR `#47` (`53dd78527`) |

---

## 4. Local End-to-End Verification with New Compiler (`7793d22c…`)

After harvesting `rattle-682e71a06` (`7793d22c…`) and deleting the cloud VM, full local verification was run on a 12-core Linux `7.0.0-48-generic` workstation on the merged `fix/kd008-compiler-t3` branch combining `682e71a06` + `origin/main` (`53dd78527`, including `safetensors_check` and PR `#47`) + the RFC-0008 switch changes:

0. **Archive Extraction Check (`check_verdicts.download_compiler`)**:
   - Verified both `rattlex-bootstrap-cold-682e71a06.tar.gz` and `rattlex-bootstrap-inc-682e71a06.tar.gz` contain exact member path `build/rattle` (no leading `./`), and `check_verdicts.download_compiler` extracts `build/rattle` with SHA-256 `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` on both archives.
1. **Gate 1 & Gate 3**:
   - Gate 1 (`check_assumptions.py --strict-tier2` with PR-diff check against `53dd78527`): **PASS** (`0` violations, `147` locked files in `SPEC_LOCK.sha256`, `94/94` script unit tests, `0` contract-pattern hits).
   - Gate 3 (`run_c_suites.py --sanitize`, FFI guard, `safetensors`, `gate3_end_to_end.py`): **PASS** (`11/11` C suites, `13/13` FFI, `5/5` safetensors, `14/14` Gate 3 E2E).
2. **Gate 2 (T3 `antt` + `antt-core`)**:
   - `check_proofs.py`: **PASS** (47 substantive theorems + 2 boundary stubs, 333 public names, both kernels, 0 axioms)
   - `gate2_end_to_end.py`: **16/16 PASS** (including all second-batch AnTT fixes)
3. **Gate 4 (`check_verdicts.py --compiler rattle-682e71a06 --caches ...`)**:
   - `safetensors_check`: **PASS**, verdict SHA-256 `36861dfba27bdc0f009c763c302e26dcb01273699f8e3ce6f841a68e4d3a383c` (60 examples + 6,000 files `[(0, 1614), (1, 4386)]`) — bit-identical to `bootstrap-af61b0992`
   - `slice_guard`: **PASS**, verdict SHA-256 `5d2d857b99a7a7901058d52f4dfe64d03dc4b3749b3f46cb33bd75a3b981c03c` (16 examples + 6,000 cases) — bit-identical to `bootstrap-af61b0992`
4. **Gate 4 End-to-End (`gate4_end_to_end.py`, `--min-tests 13`)**:
   - **13/13 PASS**: all attacks on `slice_guard`, all 5 `KD-007` reproducers + `tuple_default`, **8/10 `KD-008` + 2/2 root `pub const` directly refused by `7793d22c…`** with per-case diagnostic regex assertions (`would match anything in a pattern` / `this pattern binds a variable spelled like a constructor`, non-crash, and no missing-proof errors), **2/10 private-constant cases** confirmed still open in compiler, **12/12 + 3 injected patterns** refused by `check_contract_patterns.py`, and **289/289 `rattle/tests/errors/`** exact stderr match.
5. **Independent Dual-Kernel Recheck (`recheck_verdicts.py`, `judge` + `proved` + AnTT-proved backend, zero trust in compiler)**:
   - `safetensors_check`: **PASS**, rechecked executable SHA-256 `cef3564965d343d2565e8136872870abe2ce230dd5f3cc6fc2065e71dbdaf6ab` (`0` uncompiled functions; 60 examples + 6,000 files)
   - `slice_guard`: **PASS**, rechecked executable SHA-256 `5b111f861d81899d6fe19d556c5a48b64e4395a50ec9c28f246dc80c2afaef63` (`0` uncompiled functions; 16 examples + 6,000 cases)

---

## 5. What Remains Unchanged / Scope Boundaries

- The compiler's own verdict (`//compiler/cli/rattle`) remains conditional on 141 FFI axioms for AnTT and stops at MIR (no theorem covers `build/rattle` itself).
- `antt/kernels/proved/` is byte-for-byte unchanged relative to `v0.1.1`.
- Zero `.rt` compiler modules were modified (`141` FFI axioms unchanged).
- Unreferenced private constants (`single_cap/`, `lower_const/`) and RFC-0008 §2.2 boundaries remain enforced by Gate 1 / Gate 4 (`scripts/check_contract_patterns.py`).
