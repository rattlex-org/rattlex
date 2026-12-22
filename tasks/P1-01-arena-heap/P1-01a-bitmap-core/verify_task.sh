#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TASK_DIR="${REPO_ROOT}/tasks/P1-01-arena-heap/P1-01a-bitmap-core"

echo "=== [P1-01a] Step 1: Verify frozen SPEC_LOCK.sha256 & assumptions ==="
python3 -I "${REPO_ROOT}/scripts/check_assumptions.py" \
  --ledger "${REPO_ROOT}/TRUST_LEDGER.md" \
  --root "${REPO_ROOT}" \
  --spec-lock "${REPO_ROOT}/SPEC_LOCK.sha256" \
  --strict-tier2

echo "=== [P1-01a] Step 2: Check task context budget (<= 1500 LOC) ==="
CTX_LINES=$(cat "${TASK_DIR}/SPEC.spec" "${TASK_DIR}/CONTEXT.md" "${REPO_ROOT}/tasks/P1-01-arena-heap/NorthStar.spec" | wc -l)
echo "  Required context lines: ${CTX_LINES} (limit: 1500)"
if [ "${CTX_LINES}" -gt 1500 ]; then
  echo "[FAIL] Task context exceeds 1500-line micro-task budget!" >&2
  exit 1
fi

echo "=== [P1-01a] Step 3: Compile & run SlabBitmap64 boundary + 10,000-step diff tests ==="
if [ ! -f "${REPO_ROOT}/runtime/arena_heap/tests/test_bitmap64.c" ]; then
  echo "[FAIL] Missing required artifact: runtime/arena_heap/tests/test_bitmap64.c" >&2
  exit 1
fi
TMP_BIN="$(mktemp /tmp/rattlex_bitmap64.XXXXXX)"
trap 'rm -f "${TMP_BIN}"' EXIT
gcc -O2 -Wall -Wextra -Werror -I"${REPO_ROOT}/runtime/arena_heap" \
  "${REPO_ROOT}/runtime/arena_heap/tests/test_bitmap64.c" -o "${TMP_BIN}"
"${TMP_BIN}"

echo "=== [P1-01a] PASS ==="
