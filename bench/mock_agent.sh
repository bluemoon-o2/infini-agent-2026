#!/usr/bin/env bash
# Bench 自测用的假 Agent：应用任务自带的 mock_patch，并写出最小日志与 token 账本。
# 只用于验证评测链路，绝不能用于真实评测。
set -euo pipefail

: "${REPO_PATH:?REPO_PATH required}"
: "${TASK_FILE:?TASK_FILE required}"
: "${OUTPUT_DIR:?OUTPUT_DIR required}"
: "${TASK_ID:?TASK_ID required}"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH="$HERE/tasks/$TASK_ID/mock_patch.diff"

mkdir -p "$OUTPUT_DIR"

{
  echo "=== mock agent ==="
  echo "task_id=$TASK_ID"
  echo "task_file=$TASK_FILE"
  echo "repo=$REPO_PATH"
  echo "apply patch: $PATCH"
} > "$OUTPUT_DIR/agent.log"

cd "$REPO_PATH"
if [[ ! -f "$PATCH" ]]; then
  echo "missing mock patch: $PATCH" >&2
  exit 2
fi
git apply --whitespace=nowarn "$PATCH"
echo "patch applied" >> "$OUTPUT_DIR/agent.log"

cat > "$OUTPUT_DIR/token_ledger.json" <<'JSON'
{
  "source": "mock",
  "total": {"input": 1200, "output": 300, "totalTokens": 1500},
  "calls": [{"input": 1200, "output": 300, "totalTokens": 1500}]
}
JSON

echo "mock agent done" >> "$OUTPUT_DIR/agent.log"
