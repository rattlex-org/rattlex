#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01d-os-vma-stress"

echo "=== [P1-01d] Step 1: Verify frozen SPEC_LOCK.sha256 & assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-01d] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat \
  "${TASK_DIR}/SPEC.spec" \
  "${TASK_DIR}/CONTEXT.md" \
  "${REPO_ROOT}/tasks/P1-01-arena-heap/NorthStar.spec" \
  "${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01c-segment-addr/SPEC.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-01d] Step 3: >128 GiB VMA fragmentation comparison stress test ==="
if [ ! -f "${REPO_ROOT}/runtime/arena_heap/bench/vma_128gib_stress.c" ]; then
  echo "[FAIL] Missing required artifact: runtime/arena_heap/bench/vma_128gib_stress.c" >&2
  exit 1
fi
TMP_BIN="$(mktemp /tmp/rattlex_vma_stress.XXXXXX)"
trap 'rm -f "${TMP_BIN}"' EXIT
gcc -O2 -Wall -Wextra -Werror "${REPO_ROOT}/runtime/arena_heap/bench/vma_128gib_stress.c" -o "${TMP_BIN}"
"${TMP_BIN}"

echo "=== [P1-01d] PASS ==="
