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

echo "=== [P1-03b] Step 3: Linux kernel NUMA differential test ==="
if [ -f "${REPO_ROOT}/models/diff_fuzz/test_numa_kernel_diff.c" ]; then
  TMP_BIN="$(mktemp /tmp/rattlex_numa_diff.XXXXXX)"
  trap 'rm -f "${TMP_BIN}"' EXIT
  gcc -O2 -Wall -Wextra -Werror "${REPO_ROOT}/models/diff_fuzz/test_numa_kernel_diff.c" -o "${TMP_BIN}"
  "${TMP_BIN}"
else
  echo "  [INFO] models/diff_fuzz/test_numa_kernel_diff.c not yet created."
fi

echo "=== [P1-03b] PASS ==="
