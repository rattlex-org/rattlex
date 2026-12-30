#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P2-03-safetensors/P2-03a-header-check"

echo "=== [P2-03a] Step 1: Verify frozen SPEC_LOCK.sha256 & strict Tier-2 assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P2-03a] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P2-03-safetensors/NorthStar.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P2-03a] Step 3: The program ==="
for thm in accepted_passes passed_is_accepted never_accepted; do
  if ! grep -q "rattlex_core.SafeTensorsHeader.${thm}" "${REPO_ROOT}/THEOREM_SIGNATURES.lock"; then
    echo "[FAIL] Missing locked theorem rattlex_core.SafeTensorsHeader.${thm} in THEOREM_SIGNATURES.lock" >&2
    exit 1
  fi
done
if [ ! -f "${REPO_ROOT}/verified_libs/safetensors_check/src/main.rt" ]; then
  echo "[FAIL] Missing required artifact: verified_libs/safetensors_check/src/main.rt" >&2
  exit 1
fi
python3 -I "${REPO_ROOT}/scripts/check_proofs.py"
# Gate 4 proves each program and runs its test. The first run proves the standard library too, for about 20 minutes
python3 -I "${REPO_ROOT}/scripts/check_verdicts.py" --work "${RATTLEX_VERDICTS:-${HOME}/.cache/rattlex-verdicts}"

echo "=== [P2-03a] PASS ==="
