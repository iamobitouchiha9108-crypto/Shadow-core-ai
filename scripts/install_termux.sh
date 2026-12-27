#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

echo "=== SHADOW-CORE-AI v3 Termux Setup ==="
pkg update -y && pkg upgrade -y
pkg install -y python termux-api git

python3 -m py_compile main.py shadow_core/*.py
echo ""
echo "Setup complete! To launch:"
echo "  export SHADOW_OWNER_NAME='Your Name'"
echo "  export SHADOW_OWNER_PIN='choose-a-strong-pin'"
echo "  python3 main.py"
echo "Then open http://127.0.0.1:8000 in your browser."
