#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Explicit Rollback Helper
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

TARGET_BACKUP="${1:-}"
if [ -z "$TARGET_BACKUP" ]; then
  echo "Available pre-update backup folders:"
  ls -1dt shadow_data/backups/pre_update_* 2>/dev/null || echo "  (none found)"
  echo ""
  echo "Usage: bash rollback.sh shadow_data/backups/pre_update_YYYYMMDD_HHMMSS"
  exit 1
fi

if [ ! -d "$TARGET_BACKUP" ] || [ ! -f "$TARGET_BACKUP/rollback_commit.txt" ]; then
  echo "ERROR: Invalid backup directory or missing rollback_commit.txt" >&2
  exit 1
fi

COMMIT="$(cat "$TARGET_BACKUP/rollback_commit.txt")"
echo "Rolling back code to commit $COMMIT..."
git checkout -B rollback-temp "$COMMIT"
git branch -f main "$COMMIT"
git checkout main
git branch -D rollback-temp 2>/dev/null || true

if [ -f "$TARGET_BACKUP/.env.bak" ]; then
  cp "$TARGET_BACKUP/.env.bak" ".env"
  echo "Restored .env from backup."
fi
echo "Code rolled back to $COMMIT. If you also need to restore SQLite data, use Owner Control -> Database & Backups."
