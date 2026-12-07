#!/usr/bin/env bash
# 用法:
#   export SILERO_VAD=/path/to/silero_vad.onnx
#   bash start_servers.sh both              # 流式 WS(6006) + HTTP 上传(8099)
#   bash start_servers.sh ws                # 仅 6006
#   bash start_servers.sh http              # 仅 8099
#   SILERO_VAD=... WS_PORT=6006 HTTP_PORT=8099 bash start_servers.sh both
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-both}"
SILERO_VAD="${SILERO_VAD:-}"
WS_PORT="${WS_PORT:-6006}"
HTTP_PORT="${HTTP_PORT:-8099}"

if [[ -f /usr/local/Ascend/ascend-toolkit/set_env.sh ]]; then
  # shellcheck source=/dev/null
  source /usr/local/Ascend/ascend-toolkit/set_env.sh
fi

cd "$ROOT"

start_ws() {
  exec python "$ROOT/servers/websocket_server.py" --port "$WS_PORT"
}

start_http() {
  if [[ -z "$SILERO_VAD" ]]; then
    echo "请先: export SILERO_VAD=/path/to/silero_vad.onnx" >&2
    exit 1
  fi
  exec python "$ROOT/servers/asr_http_upload_server.py" \
    --host 0.0.0.0 \
    --port "$HTTP_PORT" \
    --vad "$SILERO_VAD"
}

case "$MODE" in
  ws|websocket|stream)
    start_ws
    ;;
  http|upload)
    start_http
    ;;
  both|all)
    if [[ -z "$SILERO_VAD" ]]; then
      echo "both 模式需要: export SILERO_VAD=/path/to/silero_vad.onnx" >&2
      exit 1
    fi
    python "$ROOT/servers/websocket_server.py" --port "$WS_PORT" &
    WS_PID=$!
    cleanup() {
      kill "$WS_PID" 2>/dev/null || true
    }
    trap cleanup EXIT INT TERM
    exec python "$ROOT/servers/asr_http_upload_server.py" \
      --host 0.0.0.0 \
      --port "$HTTP_PORT" \
      --vad "$SILERO_VAD"
    ;;
  *)
    echo "用法: SILERO_VAD=/path/to/silero_vad.onnx $0 ws|http|both" >&2
    exit 1
    ;;
esac
