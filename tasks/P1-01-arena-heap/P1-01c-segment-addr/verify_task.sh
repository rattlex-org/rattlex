#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01c-segment-addr"
MODEL_FILE="${REPO_ROOT}/verified_libs/rattlex_core/src/SegmentAddr.antt"

echo "=== [P1-01c] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-01c] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-01-arena-heap/NorthStar.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-01c] Step 3: Verify SegmentAddr AnTT model & locked theorems ==="
if [ ! -f "${MODEL_FILE}" ]; then
  echo "[FAIL] Missing required artifact: verified_libs/rattlex_core/src/SegmentAddr.antt" >&2
  exit 1
fi
for thm in slot_ptr_in_bounds slot_ptr_no_overflow distinct_slots_disjoint slot_ptr_aligned; do
  if ! grep -q "rattlex_core.SegmentAddr.${thm}" "${REPO_ROOT}/THEOREM_SIGNATURES.lock"; then
    echo "[FAIL] Missing locked theorem rattlex_core.SegmentAddr.${thm} in THEOREM_SIGNATURES.lock" >&2
    exit 1
  fi
done
if [ -x "${REPO_ROOT}/antt/target/debug/antt" ] && [ -x "${REPO_ROOT}/antt/target/debug/antt-core" ]; then
  CACHE_DIR="$(mktemp -d)"
  trap 'rm -rf "${CACHE_DIR}"' EXIT
  export ANTT_CACHE_DIR="${CACHE_DIR}"
  (cd "${REPO_ROOT}/verified_libs/rattlex_core" && ../../antt/target/debug/antt check src)
  python3 -I "${REPO_ROOT}/scripts/check_theorem_signatures.py" \
    --antt-core "${REPO_ROOT}/antt/target/debug/antt-core" \
    --cache-dir "${CACHE_DIR}" \
    --src-dir "${REPO_ROOT}/verified_libs/rattlex_core/src" \
    --lock "${REPO_ROOT}/THEOREM_SIGNATURES.lock"
else
  echo "  [INFO] Local antt binaries not built; verified locked theorem entries (full dual-kernel recheck runs in Gate 2 CI)."
fi

echo "=== [P1-01c] PASS ==="
