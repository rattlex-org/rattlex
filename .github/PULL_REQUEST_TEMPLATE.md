## Summary

<!-- Describe what this PR solves in 2-4 concise sentences. -->

- **Blueprint / Micro-Task ID**: `P1-01a` / `RFC-XXXX`
- **PR Track**:
  - [ ] **Track 2 (Implementation / Proof / Test PR)** — does NOT modify any `SPEC_LOCK.sha256`-protected file
  - [ ] **Track 1 (Spec / Axiom / Hardware Model / Gate RFC)** — requires 2 core maintainer approvals & `SPEC_LOCK.sha256` update
- **Target Verification Tier**: `Tier 0` / `Tier 1` / `Tier 2`
- **AI Agent Disclosure**: (Optional, e.g. `Assisted by Claude / Gemini / Codex; reviewed and DCO-signed by @your-handle`)

---

## Proof-Gate Verification Logs

Paste the local output of the task verification script or `check_assumptions.py`:

```text
# e.g. ./tasks/P1-01-arena-heap/P1-01a-bitmap-core/verify_task.sh
```

---

## Mandatory Checklist

- [ ] All commits are DCO-signed (`git commit -s`)
- [ ] PR focuses on **one** atomic blueprint micro-task (no unrelated refactors)
- [ ] `python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root .` passes with exit code `0`
- [ ] No frozen `.spec` / `NorthStar.*` contracts were weakened or modified (unless Track-1 RFC)
- [ ] Zero unregistered `axiom`, `assume`, `sorry`, `admit`, or `--unproved` introduced
- [ ] If touching upstream `anthropics/rattle` files, Apache-2.0 Section 4(b) modification notice is preserved/added
- [ ] If introducing temporary `ASM-005` Tier-0 debt, debt count & discharge plan are noted below
