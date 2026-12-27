#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Safe Update Script with Backup & Automatic Rollback
# Preserves shadow_data/, databases, and .env at all times.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

PY_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PY_BIN=".venv/bin/python"
fi

echo "=== SHADOW-CORE-AI Safe Updater ==="

if ! command -v git >/dev/null 2>&1; then
  echo "ERROR: git is required for updates." >&2
  exit 1
fi

STAMP="$(date -u +%Y%m%d_%H%M%S)"
BACKUP_DIR="shadow_data/backups/pre_update_${STAMP}"
mkdir -p "$BACKUP_DIR"

# 1. Backup user data & record rollback commit
echo "[1/5] Backing up database, .env, and recording rollback commit..."
PREV_COMMIT="$(git rev-parse HEAD)"
echo "$PREV_COMMIT" > "$BACKUP_DIR/rollback_commit.txt"
[ -f ".env" ] && cp ".env" "$BACKUP_DIR/.env.bak"
if [ -f "shadow_data/shadow_core.db" ]; then
  "$PY_BIN" - <<PY
from shadow_core.database import create_backup
bk = create_backup("pre_update_${STAMP}")
print("  SQLite backup:", bk["filename"])
PY
fi

# 2. Check remote changes (never force-pull or overwrite user edits)
echo "[2/5] Checking origin/main for updates..."
git fetch origin main

LOCAL_HEAD="$(git rev-parse HEAD)"
REMOTE_HEAD="$(git rev-parse origin/main)"
if [ "$LOCAL_HEAD" = "$REMOTE_HEAD" ]; then
  echo "Already up to date at commit ${LOCAL_HEAD:0:7} (v$(cat VERSION 2>/dev/null || echo 'unknown'))."
  exit 0
fi

# Verify working tree has no conflicting tracked edits
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "ERROR: Uncommitted local changes detected. Commit or stash them before updating." >&2
  exit 1
fi

# 3. Fast-forward merge only (never overwrites history)
echo "[3/5] Applying update (${LOCAL_HEAD:0:7} -> ${REMOTE_HEAD:0:7})..."
if ! git merge --ff-only origin/main; then
  echo "ERROR: Cannot fast-forward safely. Aborting without modifying data." >&2
  exit 1
fi

# 4. Run database migrations & syntax/unit verification
echo "[4/5] Applying migrations & running verification tests..."
if ! "$PY_BIN" -c "from shadow_core.database import initialize; from shadow_core.master_prompt import ensure_registered; initialize(); assert ensure_registered()['integrity_ok']" \
   || ! "$PY_BIN" -m py_compile main.py shadow_core/*.py \
   || ! "$PY_BIN" -m unittest test_defense.py test_shadow_core.py; then
  echo "ERROR: Verification failed! Rolling back to commit ${PREV_COMMIT:0:7}..." >&2
  git reset --hard "$PREV_COMMIT"
  [ -f "$BACKUP_DIR/.env.bak" ] && cp "$BACKUP_DIR/.env.bak" ".env"
  echo "Rolled back cleanly. Inspect backups in $BACKUP_DIR." >&2
  exit 1
fi

echo "[5/5] Update complete!"
echo "  Now at version: $(cat VERSION 2>/dev/null || echo 'unknown') (${REMOTE_HEAD:0:7})"
echo "  Rollback backup saved in: $BACKUP_DIR"
echo "  Restart server if running: bash stop.sh && bash start.sh"
