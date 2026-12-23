#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01b-bitmap-proof"
MODEL_FILE="${REPO_ROOT}/verified_libs/rattlex_core/src/Bitmap64.antt"

echo "=== [P1-01b] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-01b] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01a-bitmap-core/SPEC.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-01b] Step 3: Verify Bitmap64 AnTT model & locked theorems ==="
if [ ! -f "${MODEL_FILE}" ]; then
  echo "[FAIL] Missing required artifact: verified_libs/rattlex_core/src/Bitmap64.antt" >&2
  exit 1
fi
for thm in alloc_free_roundtrip free_decreases_live_count free_preserves_other_slots alloc_slot_sound alloc_none_iff_full; do
  if ! grep -q "rattlex_core.Bitmap64.${thm}" "${REPO_ROOT}/THEOREM_SIGNATURES.lock"; then
    echo "[FAIL] Missing locked theorem rattlex_core.Bitmap64.${thm} in THEOREM_SIGNATURES.lock" >&2
    exit 1
  fi
done
python3 -I "${REPO_ROOT}/scripts/check_proofs.py"

echo "=== [P1-01b] PASS ==="
