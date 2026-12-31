# RattleX Developer & Proof Contributor Handbook (`docs/DEVELOPING.md`)

> *Goal: go from `git clone` to running the first three gates on a normal laptop, without a 32 GiB build server. With 4 cores that takes about 15 minutes, most of it one build of `antt`. Gate 4 is for Rattle code only.*

---

## 1. Prerequisites by Workflow

| What you want to work on | OS / Hardware Needed | Tools Needed |
| :--- | :--- | :--- |
| **Gate 1 (Specs / Docs / Governance / Scanner)** | Any Linux / macOS / WSL2 | `python3` (3.9+) |
| **Gate 2 (AnTT Formal Proofs in `verified_libs/rattlex_core/`)** | Any Linux / macOS (8+ GiB RAM) | Rust (`cargo`, `rustc`) |
| **Gate 3 (C Reference & Kernel Differential Suites)** | Linux x86-64 (4+ GiB RAM) | `gcc` (C11, `-mavx2` for VNNI suite) |
| **Gate 4 (Rattle Programs in `verified_libs/`)** | Linux x86-64 (8 GiB RAM, 6 GB disk) | `gcc`. The script downloads the Rattle compiler |
| **Full Upstream Compiler Bootstrap (`rattle/bootstrap.sh`)** | Linux x86-64 + AVX2 (8–16+ cores, 32–64+ GiB RAM, 100+ GB disk) | Rust (`rustup` + `x86_64-unknown-linux-musl`), GNU tools, `gcc`, Bazelisk (for `bazel test`) |

---

<a id="2-running-all-three-gates-locally"></a>

## 2. Running the Gates Locally

### Gate 1 — Frozen `SPEC_LOCK.sha256` & Assumption/Hole Scan (~1s)
```bash
python3 scripts/check_assumptions.py \
  --ledger TRUST_LEDGER.md \
  --spec-lock SPEC_LOCK.sha256 \
  --root . \
  --strict-tier2

# Run the unit tests of the gate scripts
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 94 \
  test_check_assumptions.py test_check_contract_patterns.py test_check_notation.py test_check_proofs.py \
  test_check_theorem_signatures.py test_check_verdicts.py test_recheck_verdicts.py test_run_unittest_guarded.py
```
- **If it flags a word in a comment**: a comment that also holds a quotation mark, or the start or end of a block comment, counts as code. Reword it.
- **If you change a locked file**, such as anything in `scripts/`, `skills/` or `.github/`, or `GOVERNANCE.md`, that is a Track-1 change. Update the lock with `python3 scripts/check_assumptions.py --update-spec-lock SPEC_LOCK.sha256 --root .`

### Gate 2 — Dual-Kernel AnTT Verification + Frozen Theorem Signature Lock (`judge` + `proved`)
Build `antt` and `antt-core` once. That takes 4 to 7 minutes on the 4 cores of GitHub's runners, and 10 to 20 on 2 cores. You only need to repeat it when `antt/` changes:
```bash
cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core

# Then, in about 7 s: check rattlex_core and the pending goals with antt and both kernels (judge and proved,
# whose core rules upstream states were verified via Aeneas with the Lean proof unpublished), and hold every
# theorem and definition to THEOREM_SIGNATURES.lock and GOALS.lock
python3 -I scripts/check_proofs.py
```
> **Public surface lock**: the lock also lists every public name of `rattlex_core`, as `antt` itself reports them, and Gate 2 fails if one is added, removed or changed. Each name also needs a locked meaning: it is a locked theorem, or a locked theorem's statement uses it. Comments, proofs, private lemmas and the order of declarations are free to change. To add something public, see [section 6](#6-adding-a-theorem-or-a-public-definition).

After a change to the check itself, also run its tests against the real `antt` (about 90 s):
```bash
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 16 gate2_end_to_end.py
```

> **Exact-hash CI note**: `.github/workflows/proof-gate.yml` runs `antt-core --kernel both` against `THEOREM_SIGNATURES.lock` (itself SHA-256 locked in `SPEC_LOCK.sha256`), rejecting any custom axiom, `?hole`, weakened theorem statement, or mutated referenced definition. When `antt/` files change, Gate 2 also runs AnTT's Rust unit test suite (`cargo test`).

### Gate 3 — Real-Kernel, CPU Differential & Guarded FFI Suites (~20s on Linux x86-64)
```bash
python3 -I scripts/run_c_suites.py             # all C suites, or name some: bitmap64 slice_guard numa ...
python3 -I scripts/run_c_suites.py --sanitize  # as CI runs it, with gcc's sanitizers (needs libasan and libubsan)
python3 -I scripts/run_unittest_guarded.py --root-dir prototypes/ffi_guard_python_demo --min-tests 13 test_adversarial_ffi.py
python3 -I scripts/run_unittest_guarded.py --root-dir verified_libs/safetensors --min-tests 5 test_safetensors_parser.py
```

Some containers don't allow `mbind` or file seals. The `numa` and `safetensors` suites then skip what needs them, and say so. CI sets `RATTLEX_REQUIRE_KERNEL=1`, which makes them fail instead.

The tests are locked, but the headers that they test, `bitmap64.h`, `slice_guard.h` and `safetensors_header.h`, are for you to change. Such a header:
- includes only `<limits.h>`, `<stdbool.h>`, `<stddef.h>` and `<stdint.h>`, and calls nothing outside it;
- expands to the exact same text with and without sanitizers, and with and without the test (the checked expansion is what gets compiled, and it has to stay the same when gcc expands it again);
- compiles on its own under strict `-std=c17 -pedantic-errors -Wtrampolines` (no attributes in any spelling, no GNU extensions or nested functions, no `__extension__`, assembly or pragmas);
- produces only allowlisted ELF sections and symbols (`static` `rx_*` functions in `.text`, `static` `rx_*` objects in `.rodata`/`.data`/`.bss`, a non-executable `.note.GNU-stack`, and no `IFUNC` or custom/init sections);
- defines only macros that are constants, whose names begin with `RX_` or `RATTLEX_`.

Because a header still runs in the same process as its test, static checks cannot fully stop deliberate in-process forgery on their own; header changes therefore remain subject to human code review (`CODEOWNERS`).

To see whether the tests notice mistakes, make one: turn a `<` into `<=`, or leave out a check. If the header is then wrong and all tests still pass, please open an issue with that change.

After a change to `run_c_suites.py` itself, also run its tests:
```bash
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 14 gate3_end_to_end.py
```

> **If you change a model of hardware or of Linux**, in `x86-model/`, `rattle/logic/linux/` or `models/`: a proof shows only that code agrees with the model, and not that the model agrees with a real CPU or kernel. So the pull request also needs tests that compare the two on a real machine.

### Gate 4 — Rattle Programs Proved Down to Machine Code
Only a change to `rattle/`, `verified_libs/`, `runtime/ffi_guard/`, the evidence for `KD-007` or `KD-008` in `docs/audit_logs/evidence/`, or the gates themselves needs this one:
```bash
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```
It downloads the compiler that RattleX bootstrapped, checks its hash, and has it prove the standard library, which takes about 20 minutes on 2 cores. That is kept in the folder that you name, so later runs take less than a minute. Then it proves each program, and after all of them runs each program's own test. [RFC-0005](../rfcs/0005-machine-code-gate.md) and [RFC-0008](../rfcs/0008-v0-2-compiler-for-gate-4.md) say what such a proof covers.

The library's theorems leave out 12 modules, all named `unproved`. A program that needs one at run time gets no verdict. But the proofs of other library code may rest on their contracts, or on that of a function in an `extern` block, and nothing proves those. So the script lists both and refuses any others, and `SPEC_LOCK.sha256` locks their files. An unproved module has to stay in its locked file. If you add one, say in the pull request why it can't be proved.

After a change to `check_verdicts.py` itself, also run its tests (which include all 289 tests in `rattle/tests/errors/`, the five reproducers of `KD-007`, eight of ten `KD-008` reproducers plus two crate-root `pub const` reproducers refused by the compiler, and the remaining two unreferenced private-constant `KD-008` reproducers refused by the gate check):
```bash
RATTLEX_VERDICTS=~/.cache/rattlex-verdicts python3 -I scripts/run_unittest_guarded.py \
  --root-dir scripts --min-tests 13 gate4_end_to_end.py
```

> **Rule for future compiler fixes**: Because `gate4_end_to_end.py` runs all `rattle/tests/errors/` against the currently released Gate 4 compiler, a future PR that fixes `rattle/compiler/` and adds new tests under `rattle/tests/errors/` will fail Gate 4 until the compiler is replaced. Pair the source fix and the RFC compiler switch in the same PR (bootstrap and publish `bootstrap-<short>` from the fix commit on the PR branch, then push the RFC + `scripts/check_verdicts.py` update commit onto the same PR and merge with a merge commit), or keep the new reproducer in `docs/audit_logs/evidence/` until the compiler-switch PR moves it into `rattle/tests/errors/`.

#### The Recheck with Both Kernels

Gate 4 trusts the compiler, whose own kernel checks the proofs. The recheck doesn't: it takes only the proofs from it, and has both of AnTT's kernels check all of them. Then it compiles the proved code with the small backend, which is proved in AnTT. In CI this is a job of its own, on a machine that the compiler never ran on. To run it, with `antt` built as for Gate 2:

```bash
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts --caches /tmp/proofs  # a new folder, 4 GB
python3 -I scripts/recheck_verdicts.py --caches /tmp/proofs
```

The first command starts anew if `--work` has only been used without `--caches`. The second takes about 25 minutes for each program on 2 cores, and up to 6 GiB of memory. On one machine this can't rule out a hostile compiler, which could have changed `antt` too. It does rule out one with mistakes.

### Before a Release

No proof covers the front end: a theorem is about the program that it made of the text. So [`BLUEPRINT.md`](../BLUEPRINT.md) asks for these three before each release from `v0.1` to `v0.3`. CI doesn't run them. They need `rustc` 1.85 or later, and take 5 to 15 minutes each on 2 cores:

```bash
python3 -I scripts/compare_front_end.py --work ~/.cache/rattlex-verdicts                 # with rustc, on mutated and random programs
python3 -I scripts/fuzz_slice_guard_frontend.py --work ~/.cache/rattlex-verdicts         # crashes, and wrong versions of slice_guard
python3 -I scripts/fuzz_safetensors_check_frontend.py --work ~/.cache/rattlex-verdicts   # the same for safetensors_check, and its branches
```

Give each a new `--seed` for a release, or it finds nothing that it didn't find before.

The last one also lists the branches of `safetensors_check` that its test never takes. If you change the program and it names a new one, add an example to `test_program.py`. If nothing can take the branch, say why in `NEVER_TAKEN`.

**If anything in `rattle/library/` or `rattle/compiler/` has changed since the last release**, also run all of upstream's tests once, with the compiler of the new release. CI runs only those in `rattle/tests/errors/`. Upstream says that this takes about 90 minutes on 12 cores, 32 GiB of memory and 100 GB of disk (on `682e71a06`, 12 cores took 149 minutes and peaked at 17.66 GiB), so it fits in with a bootstrap. In `rattle/`:

```bash
bazel test --define checked=off //...
```

Name each test that fails or doesn't build in the release's record, with the reason. One that is out of date gets mended first.

---

## 3. 5-Minute Walkthrough: Break & Fix Your First AnTT Proof

Want to verify that Gate 2 truly catches both broken proofs AND hollowed-out theorem statements?
1. Open [`verified_libs/rattlex_core/src/SegmentAddr.antt`](../verified_libs/rattlex_core/src/SegmentAddr.antt).
2. Temporarily replace `distinct_slots_disjoint`'s conclusion with a trivial tautology (`s.base_addr ≡ s.base_addr` with body `refl`), OR introduce a `?todo` hole.
3. Run Gate 1 (`check_assumptions.py`) — any `?todo` hole fails immediately in ~50 ms.
4. Run Gate 2 (`python3 -I scripts/check_proofs.py`) — even though the hollowed tautology typechecks in AnTT, the signature lock rejects it with a unified diff against `THEOREM_SIGNATURES.lock`!
5. Run `git checkout -- verified_libs/rattlex_core/src/SegmentAddr.antt` and confirm both gates return green.

---

## 4. Common AnTT Pitfalls & Tips

1. **Implicit Argument Inference (`CannotInfer`)**:
   When combining arithmetic lemmas like `mul-le-mul` with `omega`, reduced literals (e.g., `255 * 128` reducing to `32640`) can prevent unification of implicit arguments `{n₂}` and `{m₂}`. Pass them explicitly:
   ```text
   mul-le-mul {n₁ = u0} {m₁ = s0} {n₂ = 255} {m₂ = 128} omega omega
   ```
   *(See `verified_libs/rattlex_core/src/QuantMath.antt` for a working example.)*
2. **Update a Lock File Only If Your Change Calls for It**:
   Code, proofs and private lemmas leave `SPEC_LOCK.sha256` and `THEOREM_SIGNATURES.lock` alone, and a new public theorem or definition updates both: see [section 6](#6-adding-a-theorem-or-a-public-definition). If a gate asks for a new lock and your change is neither, you probably changed something that you didn't mean to.
3. **Always Run Task-Local `verify_task.sh`**:
   Every micro-task kit under [`tasks/`](../tasks/) contains `NorthStar.spec`, `SPEC.spec`, `CONTEXT.md`, and `verify_task.sh`. Run its `verify_task.sh` before pushing.

---

## 5. Opening Your First Pull Request (Step by Step)

```bash
# 1. Fork https://github.com/rattlex-org/rattlex and clone your fork
git checkout -b feat/p1-01c-ptr-to-slot

# 2. Do the task, here P1-01c, and run its check. It includes Gate 1, and Gate 2 for a proof
./tasks/P1-01-arena-heap/P1-01c-segment-addr/verify_task.sh

# 3. Commit with DCO sign-off (-s is mandatory!)
git commit -s -m "feat(P1-01c): prove ptr_to_slot"
git push -u origin feat/p1-01c-ptr-to-slot
```

When opening the PR on GitHub, **double-check that the Base Repository is `rattlex-org/rattlex` (`main`)** (not upstream `anthropics/rattle`). Once **DCO** and **Gates 1–4** pass, a maintainer reviews it, approves it and adds it to the **merge queue**. [`CONTRIBUTING.md`](../CONTRIBUTING.md#1-which-rules-apply-to-your-pull-request) says which changes need an RFC first.

---

## 6. Adding a Theorem or a Public Definition

What a change to `verified_libs/rattlex_core/` needs:

| Change | Lock files | What the maintainer reviews |
| :--- | :--- | :--- |
| Proofs, comments, private lemmas, private modules | Untouched | No statement, since none changes |
| A new public theorem | You update them | The statement |
| A new public definition or type | You update them, with a theorem whose statement uses it | Both |
| A change to a locked statement, or to a definition that one uses | Updated after an RFC | The RFC, as [`CONTRIBUTING.md`](../CONTRIBUTING.md) describes |

A public definition needs a theorem because the lock covers a definition only through the statements that use it.

### Notation

AnTT is known to read some notation otherwise than its rules say, so a text can state something else than it seems to. Gate 2 therefore refuses that notation, and some more that misleads readers, in `rattlex_core` and in the `Goal.antt` of a pending goal:

- Import by name at the top, as in `from native.Nat use mod-lt, ◌+◌`: no `use *`, no `as`, no arguments for a module, and no paths such as `std.Path.refl` further down.
- No operators of your own, `infix` lines, `«names»`, `open`, `mutual`, `mod` or `module` blocks, parameters of a module, or block comments.
- No names of your own that look like a term, such as `x+1`, `size-1` or `n-m`: in AnTT, each of these is a single name.
- No meaning of your own for a sign, for a name that needs no import (`⊥`, `Path`, `Unit`), or for a name that you import. This holds for variables too: `λ ⊥. ⊥` is refused.
- Only the symbols that [`check_notation.py`](../scripts/check_notation.py) lists. If a proof needs another one, ask in your PR.

`Proof.antt` and the proofs of programs may use everything that AnTT accepts.

### For contributors

1. Write the theorem, for example in `QuantMath.antt`:
   ```antt
   pub bf16_fits_in_fp32 : total_bits BF16 < total_bits FP32
   bf16_fits_in_fp32 = omega
   ```
2. Have `antt` check the library into a new cache. It must accept everything.
   ```bash
   CACHE_DIR="$(mktemp -d)"
   (cd verified_libs/rattlex_core && ANTT_CACHE_DIR="${CACHE_DIR}" ../../antt/target/debug/antt check src)
   ```
3. Lock the theorem by its whole name, then refresh the hash of the lock. Repeat `--add` for each new theorem.
   ```bash
   python3 scripts/check_theorem_signatures.py --cache-dir "${CACHE_DIR}" --update \
     --add rattlex_core.QuantMath.bf16_fits_in_fp32
   python3 scripts/check_assumptions.py --update-spec-lock SPEC_LOCK.sha256 --root .
   ```
4. Read the `[REVIEW]` lines of the first command. A new theorem gives `NEW LOCKED THEOREM` and `UNLISTED PUBLIC NAME`. If a line says `CHANGED`, your edit reached something that was already locked: undo that part, or start an RFC for it.
5. Run Gates 1 and 2 again. Both must pass now.
6. Open the PR, tick Track 1 in the template, and paste the `[REVIEW]` lines into it. If another PR changes the lock first, rebase and repeat steps 2 to 5.

### For the reviewing maintainer

The kernels have checked the proof, so you don't need to read it. Read the diff of `THEOREM_SIGNATURES.lock`:

- Except for `substantive_count`, it should only add lines. A removed line means that a locked entry changed, which needs an RFC.
- Read each new statement in full, there and not in the source: the lock has it as AnTT understood it. Does it say something useful? Can its hypotheses hold at the same time? A theorem such as `f ≡ f` locks what `f` is, but proves nothing about it.

---

## 7. Where Proofs Go, and How to Prove a Pending Goal

Gate 1 refuses a committed `.antt`, `.rt`, `.lean` or `.rattle` file in any other place than these, because no gate would check it there:

| Place | Who checks it |
| :--- | :--- |
| `verified_libs/rattlex_core/src/` | Gate 2 |
| `tasks/<node>/<task>/goal/src/Proof.antt` | Gate 2 |
| `src/`, `specs/` and `proofs/` of a program: a folder of `verified_libs/` with a `src/main.rt` | Gate 4 |
| `docs/audit_logs/evidence/` | Attachments of audit records (not RattleX proofs); `2026-12-25-compiler-readings/`, `2026-12-26-kd008-contract-patterns/`, and `2026-12-30-kd008-pub-const/` are run by Gate 4 (`gate4_end_to_end.py`) and trigger Gate 4 in CI |
| `antt/`, `rattle/`, `x86-model/` | Upstream's own tests: CI runs `antt/` Rust tests in Gate 2 and all 289 `rattle/tests/errors/` in Gate 4 |

A program's `specs/`, its `proofs/Guarantee.antt` and its `test_program.py` are locked, since they say what it claims. To start a new program, copy [`slice_guard`](../verified_libs/slice_guard/), and don't name it after a crate of the standard library. Its `main` has to claim something about every input: a verdict covers only that claim, so a `main` that tries a few examples proves nothing about the code that it calls.

The recheck needs that claim once more, in [`rattle/bootstrap/recheck/claims/`](../rattle/bootstrap/recheck/claims/), since the compiler could misread the one in `proofs/`. It is locked too. For a program `name`, write `name.antt` with the claim, `name.crates` with the crates that it uses, and `name.same`, which leads from the proof to the claim. If its specs name a type or a constant of the program, that goes in `types/name-types.antt`. Those of `slice_guard` are a good start, or of `safetensors_check` for a program that makes system calls.

A **pending goal** is a statement that is locked before anyone has proved it. To prove one:

1. Pick a task that has a `goal/` folder, and read its `CONTEXT.md`. The first is [`P1-01c`](../tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md).
2. Write `answer : Goal` in `goal/src/Proof.antt`. Change no other file, and no lock.
3. Run the task's `verify_task.sh`. It fails until `answer` is proved. CI is happy with less: it accepts a goal that is still open, but no broken proof, hole or axiom. So you can send finished lemmas first.

Maintainers set goals and move finished proofs into `rattlex_core`. [RFC-0003](../rfcs/0003-pending-goals.md) says how, and also how to read the arithmetic in a `.spec`.
