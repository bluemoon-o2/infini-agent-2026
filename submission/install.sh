#!/usr/bin/env bash
# 环境部署：安装固定版本 Pi + InfiniLM server 依赖。
# 本地开发只想用 xinhuo API 时可跳过 InfiniLM：INSTALL_SKIP_INFINILM=1 ./install.sh
set -euo pipefail

SUBMISSION="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PI_VERSION="${PI_VERSION:-1.6.1}"
INFINILM_DIR="${INFINILM_DIR:-$SUBMISSION/../InfiniLM}"

echo "== install pi ${PI_VERSION} =="
if ! command -v node >/dev/null 2>&1; then
  echo "node >=22.19 is required" >&2
  exit 2
fi
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
NODE_MINOR="$(node -p 'process.versions.node.split(".")[1]')"
if (( NODE_MAJOR < 22 || (NODE_MAJOR == 22 && NODE_MINOR < 19) )); then
  echo "node >=22.19 is required, found $(node --version)" >&2
  exit 2
fi
npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@${PI_VERSION}"
pi --version

if [[ "${INSTALL_SKIP_INFINILM:-0}" == "1" ]]; then
  echo "== skip InfiniLM install (INSTALL_SKIP_INFINILM=1) =="
else
  echo "== install InfiniLM server deps =="
  if [[ ! -d "$INFINILM_DIR" ]]; then
    echo "INFINILM_DIR not found: $INFINILM_DIR" >&2
    exit 2
  fi
  # 应用 Qwen3.8 MTP 投机解码补丁（内置 mtp.* head、部分前缀接受、流水线 verify、mamba 状态快照）。
  # 若源码已包含 --use-mtp 则跳过，避免重复打补丁。
  if [[ "${INFINILM_APPLY_PATCH:-1}" == "1" ]] && [[ -f "$INFINILM_DIR/python/infinilm/base_config.py" ]]; then
    if ! grep -q -- "use_mtp" "$INFINILM_DIR/python/infinilm/base_config.py"; then
      echo "== apply Qwen3.8 MTP patch =="
      patch -p1 -d "$INFINILM_DIR" < "$SUBMISSION/infinilm_build/qwen38_mtp.patch"
    fi
  fi
  python3 -m venv "$SUBMISSION/.venv"
  # shellcheck disable=SC1091
  source "$SUBMISSION/.venv/bin/activate"
  python -m pip install --upgrade pip
  export INFINILM_CXX11_ABI="${INFINILM_CXX11_ABI:-0}"
  python -m pip install -e ".[server]" --no-build-isolation
fi

{
  echo "# 环境记录 $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "node: $(node --version)"
  echo "pi: $(pi --version)"
  echo "PI_VERSION: $PI_VERSION"
  if [[ -d "$INFINILM_DIR/.git" ]]; then
    echo "InfiniLM commit: $(git -C "$INFINILM_DIR" rev-parse HEAD)"
  fi
} >> "$SUBMISSION/ENVIRONMENT.md"

echo "install done"
