# RattleX Maintainers & Promotion Path

> **Many Machines. One Contract. Verified by Design.**
>
> *See also: [GOVERNANCE.md](./GOVERNANCE.md) · [CONTRIBUTING.md](./CONTRIBUTING.md) · [CODEOWNERS](./.github/CODEOWNERS)*

RattleX is committed to progressive decentralization (see [`GOVERNANCE.md` Principle 4](./GOVERNANCE.md#principle-4-progressive-decentralization--post-v20-community-governance-no-dictatorship)). This file transparently records active maintainers, objective promotion criteria, institutional neutrality limits, and emeritus policy.

---

## Active Core Maintainers (`@rattlex-org/core-maintainers`)

| Name | GitHub Handle | Scope / Focus | Affiliation | Since |
| :--- | :--- | :--- | :--- | :--- |
| J. Logos | [`@jlogos-dev`](https://github.com/jlogos-dev) | Initiator, Governance, Proof-Gate CI, Track-1 Spec/Semantic Review | Independent | 2026-12 |

> [!NOTE]
> **Current Bus Factor = 1 (Bootstrap Phase `v0.x`)**:
> We are actively seeking our first **2+ independent external Core Maintainers**. Once onboarded (targeted no later than `v1.0`), the temporary Phase-0 Organization Admin bypass on `main` will be permanently revoked so every Track-1 change requires multi-maintainer sign-off.

---

## Contributor Ladder & Objective Promotion Criteria

Anyone—independent or organization-affiliated—can advance based solely on verifiable technical track record:

### 1. Contributor
- Anyone who has landed at least **1 merged PR** (Track 2 or Track 1) or submitted a **confirmed MRE** under `P0-04` Channel A.

### 2. Reviewer (Triage & Proof Review)
- **Criteria**:
  - At least **3 merged Track-2 PRs** (implementations, AnTT proofs, or Gate 3 differential suites) **or** substantial confirmed soundness/audit work;
  - Demonstrated constructive reviews on other contributors' PRs/Issues, including checking for spec drift and vacuous preconditions.
- **Permissions**: GitHub `Triage` role (label issues, triage `audit-unverified` reports, assist newcomers).

### 3. Core Maintainer (`@rattlex-org/core-maintainers` / `CODEOWNERS`)
- **Criteria**:
  - Sustained high-assurance contributions across **2+ modules** (e.g., AnTT formal proofs, runtime/compiler `.rt` integration, or TCB/gate engineering);
  - Proven track record of catching semantic bugs or spec drift during review;
  - Nominated by an existing Core Maintainer (or self-nominated via RFC) with consensus approval and no unresolved objections during a 7-day public comment window.
- **Responsibilities**: Track-1 RFC review, `SPEC_LOCK.sha256` updates, Channel B semantic sign-off against spec drift, and release verification.

---

## Institutional Neutrality Cap (Anti-Capture Rule)

Inspired by Valkey and OpenTofu governance:
- Once `@rattlex-org/core-maintainers` reaches **3 or more members**, **no single company, foundation, or affiliated organization may hold more than one-third (1/3) of Core Maintainer seats** (or future Steering Committee seats post-`v2.0`).
- Maintainers represent their own engineering judgment—not their employer's commercial roadmap—and must disclose any affiliation change in this file within 30 days.

---

## Emeritus Policy (Stepping Down)

- Any maintainer may voluntarily move to **Emeritus** status at any time with our gratitude.
- Maintainers inactive for **6 consecutive months** (no commits, reviews, or RFC participation) are kindly contacted and transitioned to **Emeritus** to keep `CODEOWNERS` responsive and security permissions minimal; they may return to active status via streamlined maintainer consensus.

### Emeritus Maintainers
*(None yet.)*
