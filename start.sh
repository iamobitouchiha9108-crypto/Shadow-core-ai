#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Startup Script (Termux / Linux / macOS)
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# Load .env safely without evaluating arbitrary shell commands
if [ -f ".env" ]; then
  while IFS='=' read -r key value || [ -n "$key" ]; do
    case "$key" in
      ''|\#*) continue ;;
    esac
    key="$(echo "$key" | xargs)"
    if [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      if [ -z "${!key+x}" ]; then
        value="${value%\"}"
        value="${value#\"}"
        value="${value%\'}"
        value="${value#\'}"
        export "$key=$value"
      fi
    fi
  done < ".env"
fi

PY_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PY_BIN=".venv/bin/python"
fi

mkdir -p shadow_data
PID_FILE="shadow_data/shadow.pid"

if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "SHADOW-CORE-AI is already running (PID $OLD_PID)."
    echo "Stop it first with: bash stop.sh"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [ "${1:-}" = "--daemon" ]; then
  shift
  nohup "$PY_BIN" main.py "$@" > shadow_data/shadow.log 2>&1 &
  echo $! > "$PID_FILE"
  echo "SHADOW-CORE-AI started in background (PID $(cat "$PID_FILE"))."
  echo "Dashboard: http://${SHADOW_HOST:-127.0.0.1}:${SHADOW_PORT:-8000}"
  echo "Logs:      shadow_data/shadow.log"
  echo "Stop:      bash stop.sh"
else
  echo "$$" > "$PID_FILE"
  trap 'rm -f "$PID_FILE"' EXIT INT TERM
  exec "$PY_BIN" main.py "$@"
fi
