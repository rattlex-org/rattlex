#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-02-ffi-guard/P1-02a-tainted-slice-guard"

echo "=== [P1-02a] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-02a] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-02-ffi-guard/NorthStar.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line 5-hour micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-02a] Step 3: Guard C implementation & dual-kernel proof hook ==="
if [ -f "${REPO_ROOT}/runtime/ffi_guard/test_slice_guard.c" ]; then
  gcc -O2 -Wall -Wextra -Werror \
    -I"${REPO_ROOT}/runtime/ffi_guard" \
    "${REPO_ROOT}/runtime/ffi_guard/test_slice_guard.c" \
    -o /tmp/test_slice_guard
  /tmp/test_slice_guard
  rm -f /tmp/test_slice_guard
fi
if [ -f "${REPO_ROOT}/verified_libs/rattlex_core/src/SliceGuard.antt" ]; then
  echo "  Dual-kernel AnTT theorems present in verified_libs/rattlex_core/src/SliceGuard.antt (verified in Gate 2)."
fi

echo "=== [P1-02a] PASS ==="
