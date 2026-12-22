#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-02-ffi-guard/P1-02a-tainted-slice-guard"

echo "=== [P1-02a] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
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
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-02a] Step 3: Guard C implementation & dual-kernel proof check ==="
if [ ! -f "${REPO_ROOT}/runtime/ffi_guard/test_slice_guard.c" ]; then
  echo "[FAIL] Missing required artifact: runtime/ffi_guard/test_slice_guard.c" >&2
  exit 1
fi
if [ ! -f "${REPO_ROOT}/verified_libs/rattlex_core/src/SliceGuard.antt" ]; then
  echo "[FAIL] Missing required artifact: verified_libs/rattlex_core/src/SliceGuard.antt" >&2
  exit 1
fi
TMP_BIN="$(mktemp /tmp/rattlex_slice_guard.XXXXXX)"
trap 'rm -f "${TMP_BIN}"' EXIT
gcc -O2 -Wall -Wextra -Werror \
  -I"${REPO_ROOT}/runtime/ffi_guard" \
  "${REPO_ROOT}/runtime/ffi_guard/test_slice_guard.c" \
  -o "${TMP_BIN}"
"${TMP_BIN}"

for thm in validate_slice_ok_sound validate_slice_err_null validate_slice_err_misaligned validate_slice_err_len_overflow validate_slice_err_addr_wrap validate_disjoint_pair_ok_sound; do
  if ! grep -q "rattlex_core.SliceGuard.${thm}" "${REPO_ROOT}/THEOREM_SIGNATURES.lock"; then
    echo "[FAIL] Missing locked theorem rattlex_core.SliceGuard.${thm} in THEOREM_SIGNATURES.lock" >&2
    exit 1
  fi
done

echo "=== [P1-02a] PASS ==="
