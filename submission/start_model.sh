#!/usr/bin/env bash
# 启动 InfiniLM 推理服务。所有路径/设备/端口来自环境变量，不写死个人账户路径。
# 实测配置（2×A100-PCIE-40GB，Qwen3.8-27B bf16，TP=2，连续批处理 max-batch-size=4）：
#   INFINILM_MODEL_PATH=/path/to/Qwen3.8-27B INFINILM_TP=2 \
#   INFINILM_PYTHON=/path/to/venv/bin/python \
#   INFINILM_ROOT=/path/to/infini-prefix INFINILM_LD_LIBRARY_PATH=/path/to/infini-prefix/lib:/path/to/nccl/lib \
#   ./start_model.sh
set -euo pipefail

SUBMISSION="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFINILM_DIR="${INFINILM_DIR:-$SUBMISSION/../InfiniLM}"
MODEL_PATH="${INFINILM_MODEL_PATH:?INFINILM_MODEL_PATH required}"
DEVICE="${INFINILM_DEVICE:-nvidia}"
PORT="${INFINILM_PORT:-8000}"
TP="${INFINILM_TP:-1}"
DTYPE="${INFINILM_DTYPE:-bfloat16}"
PARSER="${INFINILM_TOOL_CALL_PARSER:-qwen3_coder}"
MAX_NEW_TOKENS="${INFINILM_MAX_NEW_TOKENS:-16384}"
MAX_CACHE_LEN="${INFINILM_MAX_CACHE_LEN:-32768}"
MAX_BATCH_SIZE="${INFINILM_MAX_BATCH_SIZE:-4}"
# 默认关闭 MTP：12/12 真实评测使用无 MTP 推理；MTP 补丁与开关保留，可通过 INFINILM_USE_MTP=1 启用做 A/B。
USE_MTP="${INFINILM_USE_MTP:-0}"
NUM_DRAFT_TOKENS="${INFINILM_NUM_DRAFT_TOKENS:-4}"
NUM_BLOCKS="${INFINILM_NUM_BLOCKS:-128}"
BLOCK_SIZE="${INFINILM_BLOCK_SIZE:-256}"
ATTN_BACKEND="${INFINILM_ATTN_BACKEND:-flash-attn}"
HOST="${INFINILM_HOST:-127.0.0.1}"
PYTHON_BIN="${INFINILM_PYTHON:-python}"
LOG_FILE="${INFINILM_LOG_FILE:-$SUBMISSION/infinilm.log}"
WAIT_SECONDS="${INFINILM_WAIT_SECONDS:-900}"

if [[ ! -d "$INFINILM_DIR" ]]; then
  echo "INFINILM_DIR not found: $INFINILM_DIR" >&2
  exit 2
fi
if [[ ! -d "$MODEL_PATH" ]]; then
  echo "INFINILM_MODEL_PATH not found: $MODEL_PATH" >&2
  exit 2
fi

if [[ -f "$SUBMISSION/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$SUBMISSION/.venv/bin/activate"
fi

# InfiniCore / InfiniRT / InfiniCCL 安装前缀（可选，但自编译 InfiniLM 时需要）。
export INFINI_ROOT="${INFINILM_ROOT:-${INFINI_ROOT:-}}"
if [[ -n "$INFINI_ROOT" ]]; then
  export INFINI_RT_ROOT="$INFINI_ROOT"
  export PYTHONPATH="${INFINILM_PYTHONPATH:-$INFINI_ROOT/python}${PYTHONPATH:+:$PYTHONPATH}"
fi
if [[ -n "${INFINILM_LD_LIBRARY_PATH:-}" ]]; then
  export LD_LIBRARY_PATH="$INFINILM_LD_LIBRARY_PATH${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

EXTRA_ARGS=()
if [[ "${INFINILM_DISABLE_PREFIX_CACHING:-1}" == "1" ]]; then
  # Qwen3.5/Qwen3.8 的 Mamba/GDN 状态暂不支持前缀缓存；必须关闭，否则 LLMEngine 拒绝启动。
  EXTRA_ARGS+=(--disable-prefix-caching)
fi
if [[ "${INFINILM_ENABLE_PAGED_ATTN:-1}" == "1" ]]; then
  EXTRA_ARGS+=(--enable-paged-attn --attn "$ATTN_BACKEND")
fi
if [[ "$USE_MTP" == "1" ]]; then
  # Qwen3.8-27B 内置 MTP 头（mtp.*）+ 部分前缀接受 + 流水线 verify。
  EXTRA_ARGS+=(--use-mtp --num-draft-tokens "$NUM_DRAFT_TOKENS")
fi
if [[ -z "${INFINILM_MTP_HIDDEN_MODE:-}" ]]; then
  export INFINILM_MTP_HIDDEN_MODE=mtp
fi
if [[ -n "${INFINILM_EXTRA_ARGS:-}" ]]; then
  # shellcheck disable=SC2206
  EXTRA_ARGS+=(${INFINILM_EXTRA_ARGS})
fi

echo "starting InfiniLM: model=$MODEL_PATH device=$DEVICE port=$PORT tp=$TP dtype=$DTYPE parser=$PARSER max_batch=$MAX_BATCH_SIZE"
cd "$INFINILM_DIR"
nohup "$PYTHON_BIN" python/infinilm/server/inference_server.py \
  --device "$DEVICE" \
  --model="$MODEL_PATH" \
  --dtype "$DTYPE" \
  --host "$HOST" \
  --port "$PORT" \
  --tp "$TP" \
  --max-new-tokens "$MAX_NEW_TOKENS" \
  --max-cache-len "$MAX_CACHE_LEN" \
  --max-batch-size "$MAX_BATCH_SIZE" \
  --num-blocks "$NUM_BLOCKS" \
  --block-size "$BLOCK_SIZE" \
  --tool-call-parser "$PARSER" \
  "${EXTRA_ARGS[@]}" \
  > "$LOG_FILE" 2>&1 &

for ((i = 0; i < WAIT_SECONDS; i += 5)); do
  if curl -fsS -m 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
    echo "InfiniLM ready at http://127.0.0.1:${PORT}"
    exit 0
  fi
  sleep 5
done

echo "InfiniLM failed to become healthy in ${WAIT_SECONDS}s; see $LOG_FILE" >&2
exit 1
