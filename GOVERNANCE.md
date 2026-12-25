# RattleX Governance & Policy Charter

> **Many Machines. One Contract. Verified by Design.**
>
> *简体中文版：[GOVERNANCE.zh-CN.md](./GOVERNANCE.zh-CN.md)*

This document defines the binding governance rules of **RattleX** (`rattlex-org/rattlex`) across four core principles: external/upstream code absorption, pre-v2.0 scope discipline, independent audit intake & verification, and progressive transition to community governance.

---

## Principle 1: Compliant Selective Absorption of Upstream & External Forks

**Core Stance**: Regardless of future releases from upstream `anthropics/rattle` or features produced by other community forks, **RattleX never performs blind bulk migrations or wholesale `git merge` / `git rebase`**—especially once the `v1.0` core architecture stabilizes. Instead, external improvements are adopted strictly through **Selective Verified Absorption**.

Every external feature, bug fix, or security patch must pass a **4-step admission pipeline**:

1. **Scope Pre-Screening**: Verify the change aligns with the active milestone in [`NORTH_STAR.md`](./NORTH_STAR.md) / [`BLUEPRINT.md`](./BLUEPRINT.md) and does not violate the Pre-v2.0 Hard Scope Freeze (Principle 2).
2. **Legal & Provenance Compliance**: Only code compatible with **Apache-2.0** (and **`Apache-2.0 WITH LLVM-exception`** for newly added `runtime/` and `verified_libs/` code) may be absorbed. Every absorption PR must explicitly record the **source repository URL, original commit SHA, and upstream author attribution** in [`NOTICE`](./NOTICE) and [`CHANGELOG.md`](./CHANGELOG.md), alongside DCO sign-off (`git commit -s`).
3. **Semantic & Architectural Re-Integration**: External implementations are not dropped in verbatim; they are decoupled and adapted to fit RattleX's Arena memory model, Guarded FFI (`Tainted<T>`) boundary, and frozen `SPEC_LOCK.sha256` contracts.
4. **Full Proof-Gate Verification**: Absorbed code receives **zero exemptions**—it must pass **Gates 1–4** (including dual-kernel AnTT verification and real-kernel differential testing). A change that alters a specification or an axiom, or widens a trust boundary, needs an accepted RFC first, as [When a Change Needs an RFC](#when-a-change-needs-an-rfc) says.

---

## Principle 2: Pre-v2.0 Hard Scope Freeze & Unfreeze Rules

**Core Stance**: Until **`v2.0` is formally released**, every domain listed under **Non-Goals** in [`NORTH_STAR.md`](./NORTH_STAR.md) is under a **Hard Scope Freeze**:
- Feature PRs targeting frozen Non-Goals are not accepted.
- Core architecture will not be bent to accommodate them.
- Maintainer review bandwidth is reserved strictly for active roadmap milestones (`v0.x` → `v1.0` → `v2.0`).

### Automatic Unfreeze Condition
- Immediately upon completion and formal release of **`v2.0`**, the hard scope freeze **lifts automatically**. All previously frozen Non-Goals move into the open **Community RFC Proposal Pool** for community evaluation and prioritization (see Principle 4).

### Sole Circuit-Breaker Exception
- If a capability inside the frozen Non-Goals is objectively demonstrated to be the **only prerequisite** to patch an active critical security/soundness vulnerability or resolve a fatal compiler/bootstrap blocker, a **Minimal Exception Track-1 RFC** may be filed.
- The RFC must strictly bound blast radius and implementation footprint; opportunistic scope expansion under an exception is prohibited.

---

## Principle 3: Independent Audits — "Fast-Disclose, Strict-Merge" Dual Channel

To defend formal-verification rigor against noisy or vacuous AI-generated audit reports while maintaining full security transparency, RattleX decouples **acknowledging a verified defect** from **merging a verified fix**:

### Channel A: Defect Intake & Risk Disclosure (*Fast — Reproduction Only*)
- **Public Audit Reports**: Any external finding accompanied by a **Minimal Reproducible Example (MRE)** that reproduces locally triggers three immediate actions (via a core-maintainer Track-1 update):
  1. Log the defect in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) under Known Defects with affected modules and versions;
  2. Add the MRE to [`tests/soundness_regressions/known_fail/`](./tests/soundness_regressions/) as an expected-failure (`XFAIL`) negative regression test so the defect remains continuously tracked without blocking unrelated Track-2 PRs;
  3. Publicly acknowledge the risk boundary.
- **Private Vulnerability Reports**: Undisclosed critical vulnerabilities submitted confidentially through [`SECURITY.md`](./SECURITY.md) (GitHub Private Vulnerability Reporting) follow a coordinated disclosure window first, and are published to `TRUST_LEDGER.md` and `tests/soundness_regressions/` once patched or upon window expiry.
- **Anti-Noise Rule**: Reports lacking a reproducible counterexample, speculative claims, or unverified bulk AI audit dumps are closed without entry into `TRUST_LEDGER.md` or the codebase.

### Channel B: Fix Admission (*Strict — Proof + Semantic Review*)
A fix PR may merge and clear a `TRUST_LEDGER.md` defect entry **only when all three conditions hold**:
1. **Regression Promoted to Pass**: The corresponding MRE moves from `tests/soundness_regressions/known_fail/` to `tests/soundness_regressions/fixed/` and passes cleanly (counterexample eliminated).
2. **Dual-Kernel Formal Proof**: Passes Gate 1 (`SPEC_LOCK.sha256` & zero unapproved axioms/`?holes`) and Gate 2 (`antt-core --kernel both`: `judge` + Aeneas `proved`), plus Gate 3 real-hardware differential checks where applicable.
3. **Human Semantic Sign-Off**: Core maintainers manually verify that the specification faithfully models real OS/hardware semantics—explicitly guarding against **spec drift** or **vacuous proofs** where an agent or contributor silently weakens preconditions/postconditions to manufacture a fake proof.

---

## Principle 4: Progressive Decentralization & Post-v2.0 Community Governance (No Dictatorship)

RattleX is founded to belong to the open-source community, not to any single company or lifetime dictator. Governance transitions transparently in three stages:

1. **`v0.x` (Bootstrap Phase — Solo Maintainer, Default-Deny Review)**:
   - `.github/CODEOWNERS` enforces **Default-Deny** (`* @rattlex-org/core-maintainers`) paired with GitHub `Require review from Code Owners`: **zero-human auto-merge is disabled during `v0.x`** until end-to-end `.rt` machine-code verdicts and fully sandboxed CI runners are operational.
   - Because `Bus Factor = 1` during early bootstrap (see [`MAINTAINERS.md`](./MAINTAINERS.md)), the founder acts as single maintainer for Track-1 spec/TCB updates and Channel B semantic sign-off, accompanied by public audit records and Gates 1–4 CI verification.
   - Security fixes absorbed from upstream/forks should be cherry-picked verbatim first for auditability, with RattleX adaptations landed in a separate commit.
2. **`v1.0` (Multi-Maintainer Phase)**:
   - Onboard independent external contributors with proven proof/review track records into `@rattlex-org/core-maintainers` per the objective promotion ladder and **1/3 single-organization neutrality cap** in [`MAINTAINERS.md`](./MAINTAINERS.md).
   - **Revoke the temporary Phase-0 Organization Admin bypass** on `main` so no individual—including the founder—can bypass Proof-Gate CI or Track-1 dual sign-off.
   - Semantic sign-off under Channel B transitions from founder review to multi-maintainer `CODEOWNERS` review.
3. **`v2.0` and Beyond (Community Self-Governance)**:
   - Upon `v2.0` release, future roadmap direction, long-term maintenance structure, and whether to pursue previously frozen Non-Goals are **decided by community consensus via public RFC governance**—never by unilateral founder decree.

### Constitutional Guardrails (High-Threshold Invariants)
Even after `v2.0` community governance takes over, roadmap choices are open to community vote, while four foundational invariants require a supermajority RFC and public comment period to amend:
- Core repository remains permanently open source under **Apache-2.0** (with **LLVM-exception** on `runtime/` and `verified_libs/`);
- All trusted assumptions and known defects remain publicly auditable in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md);
- Unverified code may never be presented as formally verified;
- Provenance and attribution rules (Principle 1) remain strictly enforced.

---

## When a Change Needs an RFC

A change needs an accepted RFC first if it widens the rules for what counts, or changes the meaning of something locked ([RFC-0004](./rfcs/0004-when-an-rfc-is-needed.md)). That is so if it:

- changes the meaning of a `.spec`, a locked statement or goal, an assumption in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md), this file or [`NORTH_STAR.md`](./NORTH_STAR.md);
- adds a `.spec` or a pending goal;
- makes a gate, a proof kernel or the prover accept something that it refused before; or
- adds to the code that proofs rest on: a kernel, the prover, or a model of the hardware or the operating system.

Three kinds of change need no RFC, even if they touch a lock file, a gate or a kernel, as long as none of the above applies:

1. **New theorems and definitions.** The kernels judge the proofs, and a maintainer reads what they state.
2. **Repairs.** One that closes a hole in a gate leaves a public record in [`docs/audit_logs/`](./docs/audit_logs/).
3. **Fixes of defects in `antt/`, `rattle/` or `x86-model/`** that come with a reproducer and meet the three conditions of Channel B.

This section can't be used on itself: a change to it, or to the table in [`CONTRIBUTING.md`](./CONTRIBUTING.md#1-which-rules-apply-to-your-pull-request) that restates it, always needs an RFC.
