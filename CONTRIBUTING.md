# Contributing to RattleX

> **Many Machines. One Contract. Verified by Design.**
>
> *简体中文版：[CONTRIBUTING.zh-CN.md](./CONTRIBUTING.zh-CN.md) · Local Dev Handbook: [docs/DEVELOPING.md](./docs/DEVELOPING.md) · Governance: [GOVERNANCE.md](./GOVERNANCE.md) · Maintainers: [MAINTAINERS.md](./MAINTAINERS.md)*

Humans and AI coding agents are equally welcome to contribute to **RattleX**. To eliminate both **maintainer review bottlenecks** and **spec-drifting / vacuous AI proofs**, RattleX enforces a **Dual-Track Proof-Gated workflow**: strict human review for specifications, fast machine-checked merges for implementations and proofs.

---

## 1. Dual-Track Review Rules

Every pull request falls into one of two tracks:

### Track 1 — Frozen Contracts, Assumptions, Hardware Models & Gates *(Strict Human Review)*
Changes touching any file listed in [`.github/CODEOWNERS`](./.github/CODEOWNERS) or [`SPEC_LOCK.sha256`](./SPEC_LOCK.sha256) **must** begin with an RFC under [`rfcs/`](./rfcs/) (use [`rfcs/0000-template.md`](./rfcs/0000-template.md)) and receive `@rattlex-org/core-maintainers` sign-off:
- Modifying frozen `.spec` contracts or `NORTH_STAR.md`;
- Adding, loosening, or removing assumptions/defects in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md);
- Updating `SPEC_LOCK.sha256`, `scripts/check_assumptions.py`, or `.github/workflows/proof-gate.yml`;
- Changing AI agent instructions (`AGENTS.md`, `CLAUDE.md`, `skills/`), CI/governance scripts (`.github/`, `scripts/`, `**/verify_task.sh`), Gate-3 test suites, hardware/OS models (`models/`), proof-checker kernels/crates/stdlib (`antt/{kernels,crates,lib}/`), compiler/bootstrap TCB (`rattle/{compiler,logic,bootstrap,reference,bazel}/`, `rattle/bootstrap.sh`, `x86-model/`), or frozen theorem signatures (`THEOREM_SIGNATURES.lock`).

**New theorems need no RFC.** A PR that only adds entries to `THEOREM_SIGNATURES.lock` needs a maintainer's review of the new statements, and nothing before that. You update the lock yourself, as [`docs/DEVELOPING.md`](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition) describes. Changing or removing an entry still needs an RFC.

### Track 2 — Implementations, Proofs & Tests *(Zero-Human Merge Queue)*
Any PR targeting a blueprint node in [`BLUEPRINT.md`](./BLUEPRINT.md) or [`tasks/`](./tasks/) that **does not touch Track-1 protected files** requires **zero manual Code Owner approval**. Once DCO and all 3 automated CI gates pass, GitHub's **Merge Queue** merges it automatically (see live sample [PR #1](https://github.com/rattlex-org/rattlex/pull/1)):

1. **Gate 1 — Frozen `SPEC_LOCK.sha256` & Assumption/Hole Scanner (~15s)**:
   `python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2`
   Ensures zero tampering with frozen specs and zero unregistered axioms, AnTT `?holes`/`{! !}`, `sorry`/`admit`, `--unproved`, or Bazel `proved = False`.
2. **Gate 2 — Dual-Kernel AnTT Formal Verification (~21s CI; ~2s verification)**:
   Checks `verified_libs/rattlex_core/` with `antt check` and **`antt-core --kernel both --allow-native-ext nat`** (both fast `judge` and Aeneas-verified `proved` kernels, zero custom axioms).
3. **Gate 3 — Real-Kernel & Hardware Differential Suites (~17s)**:
   Zero-warning (`gcc -O2 -Wall -Wextra -Werror`) Linux x86-64 suites covering NUMA `SYS_mbind`, >128 GiB Arena VMA bounds, read-only `mmap` `F_SEAL_WRITE` SafeTensors, and AVX2/VNNI quantization bit-exactness.

---

## 2. Licensing & DCO Sign-Off

- Repository main license: **Apache-2.0** ([`LICENSE`](./LICENSE)).
- Newly authored code under `runtime/` and `verified_libs/`: **`Apache-2.0 WITH LLVM-exception`** ([`runtime/LLVM-EXCEPTION.txt`](./runtime/LLVM-EXCEPTION.txt)).
- **No CLA** — we use lightweight **DCO (Developer Certificate of Origin)**. Sign every commit with `-s`:
  ```bash
  git commit -s -m "feat(P1-02a): implement verified TaintedSlice guard"
  ```
- When modifying files inherited from `anthropics/rattle`, preserve upstream copyright headers and record RattleX modification notices per Apache-2.0 §4(b).
- Absorbing code from upstream releases or third-party forks must follow the **4-Step Compliant Selective Absorption Pipeline** in [`GOVERNANCE.md`](./GOVERNANCE.md#principle-1-compliant-selective-absorption-of-upstream--external-forks).

---

## 3. Guidelines for AI-Assisted Contributions

RattleX is designed so any developer on a standard **5-hour \$20 AI subscription** can complete an atomic micro-task under [`tasks/`](./tasks/). Please observe five rules:

1. **Human accountability**: A human contributor must review the diff, run local verification, and sign the DCO commit. Please disclose the model/tool used in the PR template.
2. **One PR, one blueprint node**: Keep each PR focused on a single task ID (e.g., `P1-02a-impl` or `P2-02`) without unrelated formatting churn.
3. **Load project instructions first**: Point your coding agent to [`AGENTS.md`](./AGENTS.md) ([`CLAUDE.md`](./CLAUDE.md) auto-includes it) and [`skills/rattlex/SKILL.md`](./skills/rattlex/SKILL.md).
4. **Never weaken contracts to fake a proof**: Narrowing `requires` into vacuous preconditions or weakening `ensures` violates our core soundness rule and will be rejected immediately.
5. **Reproducible audit reporting**: Submitting an external audit finding or upstream bug requires a Minimal Reproducible Example (MRE) via our **Audit / Soundness MRE** issue form (private 0-day vulnerabilities must go through [`SECURITY.md`](./SECURITY.md)).

---

## 4. Fork PR Checklist

> [!IMPORTANT]
> **Check your Base Repository on Fork PRs**: Because `rattlex-org/rattlex` is forked from `anthropics/rattle`, GitHub's web UI may default the base repository to `anthropics/rattle`. Always verify your PR targets **`rattlex-org/rattlex` (`main`)** (or open `https://github.com/rattlex-org/rattlex/compare/main...<your-branch>?expand=1`).

Before opening your PR:
- [ ] Read [`docs/DEVELOPING.md`](./docs/DEVELOPING.md) for local setup & AnTT debugging tips.
- [ ] PR title includes the task or RFC ID (e.g., `[P1-02a-impl] ...`).
- [ ] Every commit has a DCO `Signed-off-by` line (`git commit -s`).
- [ ] Local Gate 1 passes with exit code `0`: `python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2`.
- [ ] Relevant Gate 2 / Gate 3 / `verify_task.sh` checks pass cleanly.
