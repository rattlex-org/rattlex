# Contributing to RattleX

> **Many Machines. One Contract. Verified by Design.**
>
> *简体中文版：[CONTRIBUTING.zh-CN.md](./CONTRIBUTING.zh-CN.md) · Local Dev Handbook: [docs/DEVELOPING.md](./docs/DEVELOPING.md) · Governance: [GOVERNANCE.md](./GOVERNANCE.md) · Maintainers: [MAINTAINERS.md](./MAINTAINERS.md)*

Humans and AI coding agents are equally welcome to contribute to **RattleX**. The gates check every proof, so the people who review a pull request can spend their time on what it claims.

---

## 1. Which Rules Apply to Your Pull Request

**During `v0.x`, a maintainer approves every pull request, and nothing merges on its own** ([`GOVERNANCE.md`](./GOVERNANCE.md#principle-4-progressive-decentralization--post-v20-community-governance-no-dictatorship), Principle 4). What differs is what you do first, and what the maintainer has to judge. The rule on RFCs is in [`GOVERNANCE.md`](./GOVERNANCE.md#when-a-change-needs-an-rfc), which decides if this table is unclear:

| Your change | Track | RFC first? | Lock files | What the maintainer judges |
| :--- | :---: | :---: | :--- | :--- |
| Code, proofs, private lemmas, docs, or the `Proof.antt` of a [pending goal](./docs/DEVELOPING.md#7-where-proofs-go-and-how-to-prove-a-pending-goal) | 2 | No | Leave them alone | That it does its job. For a proof, the gates have settled that |
| A new public theorem or definition, or [a new program](./docs/DEVELOPING.md#7-where-proofs-go-and-how-to-prove-a-pending-goal) in `verified_libs/` | 1 | No | [You update them](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition) | Whether the new statement says something useful |
| A repair to a locked file: a test, a task card, a gate script or a record in `TRUST_LEDGER.md` | 1 | No, if the gates accept nothing that they refused before | You update `SPEC_LOCK.sha256` | That it only repairs. Closing a hole in a gate adds a record to [`docs/audit_logs/`](./docs/audit_logs/) |
| A bug fix in `antt/`, `rattle/` or `x86-model/` | 1 | No, with a reproducer, unless a proof kernel or the prover accepts something that it refused before | As needed | The three conditions of [Channel B](./GOVERNANCE.md#principle-3-independent-audits--fast-disclose-strict-merge-dual-channel) |
| A change to the rules: `GOVERNANCE.md`, `NORTH_STAR.md`, this table, a `.spec`, a locked statement or goal, an assumption, what the gates accept, or any other change to those three upstream folders | 1 | [Yes](./rfcs/0000-template.md) | Updated once the RFC is accepted | The RFC |

- **How it merges**: once DCO and Gates 1–4 pass, a maintainer reviews the pull request, approves it and adds it to the merge queue. GitHub may hold back the checks on your first pull request until a maintainer lets them run.
- **The maintainer's own changes**: there is [one maintainer](./MAINTAINERS.md) so far, and GitHub lets nobody approve their own pull request. Those merge by an administrator's bypass after the same gates, and leave a public record. From `v1.0` on, that bypass goes away and Track 1 needs two maintainers.
- **Not sure which row?** Open the pull request and ask. If it needs an RFC, a maintainer will say so.

The gates are:

1. **Gate 1: locked files, and no unfinished proofs** (about 15 s in CI):
   `python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2`
   No locked file changes unnoticed, and there is no unregistered axiom, AnTT `?hole`, `sorry`, `--unproved`, Bazel `proved = False`, or proof where no gate would check it.
2. **Gate 2: all AnTT proofs** (about 1 min in CI, 4 s on your machine once `antt` is built):
   `python3 -I scripts/check_proofs.py`
   Both kernels—the fast `judge` and the `proved` kernel (whose core rules upstream states were verified via Aeneas, though the Lean proof is unpublished)—accept every proof with no axioms, and every locked statement still says the same.
3. **Gate 3: tests on a real kernel and CPU** (less than a minute in CI):
   `python3 -I scripts/run_c_suites.py`
   C suites on Linux x86-64 for the bitmap, the FFI guard, `mbind`, >128 GiB of mappings, `safetensors` files and AVX2/VNNI, with no compiler warnings, and the Python tests of the bridge and the `safetensors` parser.
4. **Gate 4: Rattle programs, proved down to machine code** (about 20 min on 2 cores the first time, then less than half a minute; CI skips it if your change touches nothing that it reads. Another job then has both kernels check its proofs again, for about 25 min more):
   `python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts`
   The bootstrapped compiler proves the standard library and each program in `verified_libs/`, with no axioms, and then their tests run.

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

RattleX cuts tasks under [`tasks/`](./tasks/) into bounded atomic micro-tasks ($\le$ 1,500 LOC of required context, 50–250 LOC of output, and `< 5 s` local verification) so an individual developer can complete one cleanly without repo-wide exploration. Please observe five rules:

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
- [ ] Gate 1 passes on your machine, and so do Gate 2, Gate 3 and the task's `verify_task.sh` where they concern your change.
