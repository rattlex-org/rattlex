#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-03-numa-hints/P1-03a-numa-syscall-model"
MODEL_FILE="${REPO_ROOT}/verified_libs/rattlex_core/src/NumaModel.antt"

echo "=== [P1-03a] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-03a] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-03-numa-hints/NorthStar.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-03a] Step 3: Verify NumaModel AnTT model & locked theorems ==="
if [ ! -f "${MODEL_FILE}" ]; then
  echo "[FAIL] Missing required artifact: verified_libs/rattlex_core/src/NumaModel.antt" >&2
  exit 1
fi
for thm in invalid_range_rejected u64_limit_range_rejected zero_mask_rejected valid_hint_forwards_host; do
  if ! grep -q "rattlex_core.NumaModel.${thm}" "${REPO_ROOT}/THEOREM_SIGNATURES.lock"; then
    echo "[FAIL] Missing locked theorem rattlex_core.NumaModel.${thm} in THEOREM_SIGNATURES.lock" >&2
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

echo "=== [P1-03a] PASS ==="
