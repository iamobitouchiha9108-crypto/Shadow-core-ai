#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Safe Uninstall Script
# Preserves shadow_data/ and .env unless --purge-data is explicitly passed.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

PURGE=0
if [ "${1:-}" = "--purge-data" ]; then
  PURGE=1
fi

if [ -x "./stop.sh" ]; then
  bash ./stop.sh || true
fi

if [ -d ".venv" ]; then
  rm -rf .venv
  echo "Removed Python virtual environment (.venv)."
fi

rm -f shadow_data/shadow.pid

if [ "$PURGE" -eq 1 ]; then
  echo "WARNING: --purge-data specified. Deleting shadow_data/ and .env..."
  rm -rf shadow_data .env
  echo "All local data removed."
else
  echo "Preserved your user data (shadow_data/) and configuration (.env)."
  echo "To also delete local data, re-run: bash uninstall.sh --purge-data"
fi
echo "To remove the repository folder itself: rm -rf \"$APP_DIR\""
