#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-03-numa-hints/P1-03b-numa-kernel-diff"

echo "=== [P1-03b] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-03b] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-03-numa-hints/P1-03a-numa-syscall-model/SPEC.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line 5-hour micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-03b] Step 3: Linux kernel NUMA differential test hook ==="
if [ -d "${REPO_ROOT}/models/diff_fuzz" ]; then
  echo "  Found models/diff_fuzz/ — run real-kernel NUMA differential tests here once P0-01 lands."
else
  echo "  [INFO] models/diff_fuzz/ not yet created (task is Open & ready to claim)."
fi

echo "=== [P1-03b] PASS ==="
