#!/usr/bin/env bash
# Adaptive Voice 一键跨平台初始化脚本（macOS / Linux）
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[错误] 未找到 python3，请先安装 Python 3.10+" >&2
  exit 1
fi
exec "$PY" -X utf8 "$SCRIPT_DIR/install.py" \
  --shared-home "$HOME/.adaptive-voice" \
  --init-mode adaptive \
  --verify \
  "$@"
