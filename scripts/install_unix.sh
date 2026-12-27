#!/usr/bin/env bash
set -euo pipefail

echo "=== SHADOW-CORE-AI v3 Linux/macOS Setup ==="
python3 --version
python3 -m py_compile main.py shadow_core/*.py

if [ -f requirements.txt ]; then
  echo "Note: Core runs on Python stdlib with ZERO required pip packages."
  echo "Optional: pip install -r requirements.txt  (adds cryptography/numpy if desired)"
fi

echo ""
echo "To run in LOCAL mode:"
echo "  export SHADOW_OWNER_NAME='Your Name'"
echo "  export SHADOW_OWNER_PIN='choose-a-strong-pin'"
echo "  python3 main.py --mode local"
echo ""
echo "To run in SERVER mode (behind HTTPS/VPN reverse proxy):"
echo "  SHADOW_ALLOW_EXTERNAL=1 python3 main.py --mode server --host 0.0.0.0 --port 8000"
