#!/usr/bin/env bash
# SHADOW-CORE-AI v3.3.0 — Universal Installer (Android Termux / Linux / macOS)
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

IS_TERMUX=0
if [ -n "${TERMUX_VERSION:-}" ] || [ -d "/data/data/com.termux" ]; then
  IS_TERMUX=1
fi

echo "=========================================="
echo "  SHADOW-CORE-AI Universal Installer"
echo "  Version: $(cat VERSION 2>/dev/null || echo '3.3.0')"
echo "  Platform: $([ "$IS_TERMUX" -eq 1 ] && echo 'Android Termux' || uname -s)"
echo "=========================================="

# 1. System package check
if [ "$IS_TERMUX" -eq 1 ]; then
  echo "[1/7] Termux detected. Checking python & git..."
  if ! command -v python3 >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
    pkg update -y
    pkg install -y python git
  fi
  if ! command -v termux-battery-status >/dev/null 2>&1; then
    echo "  Tip: For SMS/call-log/battery/TTS integration, also install the Termux:API app and run: pkg install termux-api"
  fi
else
  echo "[1/7] Checking Python 3 and Git..."
  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: Python 3 is required. Install Python 3.10+ first." >&2
    exit 1
  fi
  if ! command -v git >/dev/null 2>&1; then
    echo "WARNING: Git not found. Updates via update.sh require Git."
  fi
fi

# 2. Verify Python version >= 3.10
echo "[2/7] Verifying Python compatibility..."
python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit(f"ERROR: Python 3.10+ required, found {sys.version.split()[0]}")
print(f"  Python {sys.version.split()[0]} OK")
PY

# 3. Create virtual environment (best-effort fallback to system python if venv unavailable)
echo "[3/7] Preparing Python environment..."
if [ ! -d ".venv" ]; then
  if python3 -m venv .venv 2>/dev/null; then
    echo "  Created virtual environment (.venv)"
  else
    echo "  Note: python3-venv unavailable; using system Python (all core deps are stdlib)."
  fi
fi

PY_BIN="python3"
if [ -x ".venv/bin/python" ]; then
  PY_BIN=".venv/bin/python"
fi

# 4. Optional packages (never fail installation if offline or wheels unavailable on Termux)
echo "[4/7] Checking dependencies..."
echo "  Core runs on Python standard library (zero mandatory pip installs)."
if [ "${SHADOW_INSTALL_EXTRAS:-0}" = "1" ] && [ -x ".venv/bin/pip" ]; then
  echo "  SHADOW_INSTALL_EXTRAS=1 set — installing optional cryptography..."
  .venv/bin/pip install --upgrade pip >/dev/null 2>&1 || true
  .venv/bin/pip install cryptography >/dev/null 2>&1 || echo "  Optional cryptography skipped (stdlib encrypted vault remains active)."
fi

# 5. Generate .env if missing (never overwrite existing user .env!)
echo "[5/7] Checking configuration..."
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  chmod 600 .env 2>/dev/null || true
  echo "  Created .env from .env.example (edit it or complete Owner Setup in browser)."
else
  echo "  Preserved existing .env configuration."
fi

# 6. Initialize SQLite database & register protected MASTER_PROMPT
echo "[6/7] Initializing database and MASTER_PROMPT integrity..."
"$PY_BIN" - <<'PY'
from shadow_core.database import initialize
from shadow_core.master_prompt import ensure_registered
initialize()
mp = ensure_registered()
print(f"  Database initialized. MASTER_PROMPT integrity_ok={mp.get('integrity_ok')}")
PY

# 7. Validate installation (syntax check + permission check)
echo "[7/7] Verifying installation..."
"$PY_BIN" -m py_compile main.py shadow_core/*.py android_companion/termux_bridge.py
echo "  Syntax verification OK."

if [ -w "shadow_data" ]; then
  echo "  Storage permissions OK (shadow_data/ writable)."
else
  echo "WARNING: shadow_data/ is not writable!" >&2
  exit 1
fi

echo ""
echo "Installation complete!"
echo "Next steps:"
echo "  Start:   bash start.sh"
echo "  Stop:    bash stop.sh"
echo "  Update:  bash update.sh"
echo "  URL:     http://127.0.0.1:8000"
echo ""
echo "On first launch, open the dashboard -> Owner Control to set your own name & PIN."
