#!/usr/bin/env bash
# Coding Agent 统一入口（赛题规定接口）
#   ./run_agent.sh --repo-path /workspace/repo --task-file /workspace/task.md --output-dir /workspace/output
set -uo pipefail

SUBMISSION="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  echo "usage: $0 --repo-path <dir> --task-file <file> --output-dir <dir>" >&2
  exit 2
}

REPO_PATH=""
TASK_FILE=""
OUTPUT_DIR=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo-path)   REPO_PATH="${2:-}"; shift 2 ;;
    --task-file)   TASK_FILE="${2:-}"; shift 2 ;;
    --output-dir)  OUTPUT_DIR="${2:-}"; shift 2 ;;
    -h|--help)     usage ;;
    *)             echo "unknown argument: $1" >&2; usage ;;
  esac
done

[[ -n "$REPO_PATH" && -d "$REPO_PATH" ]] || { echo "--repo-path must be an existing directory" >&2; exit 2; }
[[ -n "$TASK_FILE" && -f "$TASK_FILE" ]] || { echo "--task-file must be an existing file" >&2; exit 2; }
[[ -n "$OUTPUT_DIR" ]] || { echo "--output-dir is required" >&2; exit 2; }

REPO_PATH="$(cd "$REPO_PATH" && pwd)"
TASK_FILE="$(cd "$(dirname "$TASK_FILE")" && pwd)/$(basename "$TASK_FILE")"
mkdir -p "$OUTPUT_DIR"
OUTPUT_DIR="$(cd "$OUTPUT_DIR" && pwd)"

# 本地开发可通过 .env.local 注入 API 配置；提交评测环境使用组委会提供的环境变量。
# 已由外部环境提供的变量优先，不被 .env.local 覆盖。
if [[ -f "$SUBMISSION/.env.local" ]]; then
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]] || continue
    key="${line%%=*}"
    val="${line#*=}"
    if [[ -z "${!key+x}" ]]; then
      export "$key=$val"
    fi
  done < "$SUBMISSION/.env.local"
fi

PROVIDER="${AGENT_PROVIDER_ID:-${INFINILM_PROVIDER_ID:-infinilm}}"
MODEL_ID="${AGENT_MODEL_ID:-${INFINILM_MODEL_ID:-}}"
AGENT_TIMEOUT="${AGENT_TIMEOUT:-1800}"

if [[ -z "${AGENT_API_BASE_URL:-${INFINILM_BASE_URL:-}}" || -z "$MODEL_ID" ]]; then
  echo "AGENT_API_BASE_URL/INFINILM_BASE_URL and AGENT_MODEL_ID/INFINILM_MODEL_ID must be set" >&2
  exit 2
fi
if ! command -v pi >/dev/null 2>&1; then
  echo "pi CLI not found; run install.sh first" >&2
  exit 2
fi

CONFIG_DIR="$OUTPUT_DIR/pi-config"
mkdir -p "$CONFIG_DIR" "$OUTPUT_DIR/pi-sessions"
python3 "$SUBMISSION/agent/render_config.py" "$CONFIG_DIR/models.json" || exit 2

export PI_CODING_AGENT_DIR="$CONFIG_DIR"
export PI_OFFLINE=1

# Harness 守卫（Pi 扩展）：预算/轮次/重复命令/测试文件保护 + 工具输出与旧上下文裁剪。
# 预算比外层 timeout 提前 30 秒收口，让模型有机会输出最终总结与 VERIFICATION 行。
if [[ "$AGENT_TIMEOUT" =~ ^[0-9]+$ ]] && (( AGENT_TIMEOUT > 60 )); then
  export HARNESS_TIME_BUDGET_SEC="${HARNESS_TIME_BUDGET_SEC:-$((AGENT_TIMEOUT - 30))}"
else
  export HARNESS_TIME_BUDGET_SEC="${HARNESS_TIME_BUDGET_SEC:-0}"
fi
export HARNESS_MAX_TOOL_CALLS="${HARNESS_MAX_TOOL_CALLS:-64}"
export HARNESS_MAX_MODEL_TURNS="${HARNESS_MAX_MODEL_TURNS:-60}"
export HARNESS_MAX_OBS_CHARS="${HARNESS_MAX_OBS_CHARS:-10000}"
export HARNESS_OLD_OBS_CHARS="${HARNESS_OLD_OBS_CHARS:-1200}"
export HARNESS_KEEP_RECENT_TOOLS="${HARNESS_KEEP_RECENT_TOOLS:-4}"
export HARNESS_PROTECT_TESTS="${HARNESS_PROTECT_TESTS:-1}"
export HARNESS_WRITE_GUARD="${HARNESS_WRITE_GUARD:-1}"
export HARNESS_READ_BEFORE_EDIT="${HARNESS_READ_BEFORE_EDIT:-1}"
export HARNESS_TEXT_LOOP="${HARNESS_TEXT_LOOP:-1}"
export HARNESS_REPAIR_TOOL_CALLS="${HARNESS_REPAIR_TOOL_CALLS:-1}"
export HARNESS_LOOP_THRESHOLD="${HARNESS_LOOP_THRESHOLD:-3}"
export HARNESS_LOOP_STOP_AFTER="${HARNESS_LOOP_STOP_AFTER:-3}"
export HARNESS_OBS_DIR="${HARNESS_OBS_DIR:-$OUTPUT_DIR/observations}"
export HARNESS_LOG_PATH="${HARNESS_LOG_PATH:-$OUTPUT_DIR/harness_guard.jsonl}"

# Pi 的 @path 从 cwd 解析；使用绝对路径避免歧义。
PI_ARGS=(
  --mode json
  --provider "$PROVIDER"
  --model "$PROVIDER/$MODEL_ID"
  --tools read,bash,edit,write,grep,find
  --no-mcp
  --no-extensions
  --extension "$SUBMISSION/agent/harness_guard.js"
  --no-skills
  --no-prompt-templates
  --no-context-files
  --offline
  --session-dir "$OUTPUT_DIR/pi-sessions"
  --system-prompt "$SUBMISSION/prompts/verify.md"
  --
  "@$TASK_FILE"
  "请按任务描述修改仓库代码并运行测试验证；结束时严格输出 VERIFICATION: PASS 或 FAIL。"
)

cd "$REPO_PATH"
AGENT_EXIT=0
if command -v timeout >/dev/null 2>&1; then
  timeout --kill-after=10 "$AGENT_TIMEOUT" pi "${PI_ARGS[@]}" > "$OUTPUT_DIR/events.jsonl" 2> "$OUTPUT_DIR/pi.stderr.log" || AGENT_EXIT=$?
else
  pi "${PI_ARGS[@]}" > "$OUTPUT_DIR/events.jsonl" 2> "$OUTPUT_DIR/pi.stderr.log" || AGENT_EXIT=$?
fi
echo "$AGENT_EXIT" > "$OUTPUT_DIR/agent.exit_code"
# 固定轨迹文件名，便于组委会独立提取；events.jsonl 仍是 Pi 原始事件流。
if [[ -f "$OUTPUT_DIR/events.jsonl" ]]; then
  cp "$OUTPUT_DIR/events.jsonl" "$OUTPUT_DIR/trajectory.jsonl"
fi

python3 "$SUBMISSION/agent/events_to_log.py" "$OUTPUT_DIR" "$REPO_PATH"
exit $?
