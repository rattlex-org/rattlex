#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-02-ffi-guard/P1-02c-python-zlib-bridge"

echo "=== [P1-02c] Step 1: Verify frozen SPEC_LOCK.sha256 & assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-02c] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-02-ffi-guard/P1-02b-abi-wrapper-codegen/SPEC.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-02c] Step 3: Python bridge & adversarial FFI test (isolated Python mode) ==="
if [ ! -f "${REPO_ROOT}/prototypes/ffi_guard_python_demo/test_adversarial_ffi.py" ]; then
  echo "[FAIL] Missing required artifact: prototypes/ffi_guard_python_demo/test_adversarial_ffi.py" >&2
  exit 1
fi
python3 -I "${REPO_ROOT}/scripts/run_unittest_guarded.py" \
  --root-dir "${REPO_ROOT}/prototypes/ffi_guard_python_demo" \
  --min-tests 13 \
  test_adversarial_ffi.py

echo "=== [P1-02c] PASS ==="
