#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Safe Stop Script
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

PID_FILE="shadow_data/shadow.pid"
if [ ! -f "$PID_FILE" ]; then
  echo "No PID file found. SHADOW-CORE-AI does not appear to be running via start.sh."
  exit 0
fi

PID="$(cat "$PID_FILE" 2>/dev/null || true)"
if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
  echo "Stopping SHADOW-CORE-AI (PID $PID)..."
  kill "$PID"
  for _ in 1 2 3 4 5; do
    if ! kill -0 "$PID" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  if kill -0 "$PID" 2>/dev/null; then
    echo "Force stopping PID $PID..."
    kill -9 "$PID" 2>/dev/null || true
  fi
  echo "Stopped cleanly."
else
  echo "Process $PID is not running."
fi
rm -f "$PID_FILE"
