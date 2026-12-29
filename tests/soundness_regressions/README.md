# Soundness & Audit Regression Suite (`tests/soundness_regressions/`)

This directory implements **Principle 3 (Fast-Disclose, Strict-Merge Dual Channel)** from [`GOVERNANCE.md`](../../GOVERNANCE.md):

- **`known_fail/` (Channel A — Reproduced Defects, `XFAIL`)**:
  - Holds Minimal Reproducible Examples (MREs) for confirmed, publicly disclosed soundness or memory/ABI defects tracked in [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md).
  - Cases in `known_fail/` are expected to demonstrate the defect (`XFAIL`) so they remain continuously tracked without blocking unrelated Track-2 PRs.
  - CI runs them: `gate4_end_to_end.py` runs those of `KD-008` (`E269` moved to `fixed/` once patched in Gate 2). Those tests fail when a defect is gone, which is the time to move its record to `fixed/`.
  - Private, undisclosed high-severity vulnerabilities reported via [`SECURITY.md`](../../SECURITY.md) are **never** committed here prior to coordinated disclosure or patching.

- **`fixed/` (Channel B — Verified Fixes, `PASS`)**:
  - A fix PR closing a defect in `TRUST_LEDGER.md` must move the corresponding MRE from `known_fail/` into `fixed/`, demonstrate that it passes cleanly, pass dual-kernel AnTT proofs (Gate 2), and receive core-maintainer semantic sign-off against spec drift.
