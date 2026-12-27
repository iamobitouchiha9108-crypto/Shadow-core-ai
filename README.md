# SHADOW-CORE-AI v3.3.0

A self-hosted, multilingual personal AI operating assistant built for **Android (Companion APK + Termux)**, **Windows**, **Linux**, **macOS**, and modern web browsers.

- **Official Repository:** https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
- **Quick Guide:** See [INSTALLATION.md](INSTALLATION.md) for step-by-step mobile-friendly setup.
- **Migration & Rollback:** See [MIGRATION.md](MIGRATION.md) for v3.1.0 → v3.2.0 → v3.3.0 upgrade details.
- **Release Notes:** See [CHANGELOG.md](CHANGELOG.md).

> **Zero mandatory dependencies:** Core runs on Python 3.10+ standard library only (`sqlite3`, `ThreadingHTTPServer`, `urllib`, `ast`, `hashlib`, `hmac`).

---

## One-Click Quick Start

### Android Termux / Linux / macOS
```bash
git clone https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
cd Shadow-core-ai
bash install.sh
bash start.sh
```
Open **http://127.0.0.1:8000** → **Owner Control** to set your own name and PIN.

| Action | Termux / Linux / macOS | Windows PowerShell |
|---|---|---|
| Install | `bash install.sh` | `.\install.ps1` |
| Start | `bash start.sh` | `.\start.ps1` |
| Start (background) | `bash start.sh --daemon` | *(run in background job/window)* |
| Stop | `bash stop.sh` | `.\stop.ps1` |
| Safe Update | `bash update.sh` | `.\update.ps1` |
| Rollback | `bash rollback.sh <backup_dir>` | `git reset --hard <commit>` |
| Uninstall (keep data) | `bash uninstall.sh` | `.\uninstall.ps1` |

### Android Companion APK
A signed, `apksigner`-verified companion APK is built at:
`dist/shadow-core-ai-v3.3.0-companion.apk` (`ai.shadowcore.companion`, Android 8.0–15 / API 26–35).
Rebuild anytime with `bash android_companion/build_apk.sh`.

---

## Implemented Features

- **Owner Control System (`owner.py`):** Initial setup (no hardcoded personal identity), per-install random salt PBKDF2-HMAC-SHA256, rate limiting, HttpOnly/SameSite=Strict sessions, CSRF tokens, PIN rotation, emergency lock.
- **Truthful Multilingual AI Brain (`brain.py`, `language.py`):** Local offline assistant, **Ollama**, **ChatGPT / OpenAI-compatible**, and **Google Gemini** connectors across `local`, `hybrid`, `cloud`, and `server` modes. Supports English, Hindi, Hinglish, Urdu, Arabic, Bengali, Tamil, Telugu, Marathi, Gujarati, Punjabi, Spanish, French, German.
- **Voice Assistant (`voice.py` + Web Speech API):** STT/TTS with 15 locales, voice picker, speed control (`0.5x–2.0x`), explicit continuous mode, interrupt/stop speaking, real error display + text fallback, voice history, Termux/OS tool detection.
- **Communications (`comms.py`, `calls.py`):** Official Meta WhatsApp Business Cloud API & Instagram Graph API support, Termux:API SMS/call-log bridge, safe draft approval queue, Hindi→English reply drafting, and `wa.me` manual handoff.
- **Three Futuristic Interfaces (`shadow_core/static/`):** Switch permanently between **MATRIX TERMINAL** (rain, 3D wireframe globe, network sparkline, live terminal), **BLUE HUD** (rotating concentric radar, gate diagnostics, scan beam), and **DUAL SCREEN**.
- **Device Control & Module Manager (`devices.py`, `modules.py`):** Hashed one-time device pairing tokens, telemetry/battery, authorized file manager, permission matrix, quarantined AST-validated `.py` plugins (includes `system_brief` & `unit_calculator`).
- **TRAIN MODE & MASTER PROMPT (`train_mode.py`, `master_prompt.py`):** Retrieval context + `data.jsonl` import/export; SHA-256-protected `protected/MASTER_PROMPT.md`.
- **Cyber Defense, Error Repair & Version Manager (`security.py`, `defense.py`, `errors.py`, `updater.py`):** Real-time local defense monitor, config audit, authorized loopback port check, traceback logger + fix suggestions, automated test runner, safe update checks, backups & rollback.
- **Encrypted Secrets Vault (`crypto.py`):** Uses `cryptography.fernet` when installed, or documented stdlib `PBKDF2-HMAC-SHA256 + CTR + HMAC-SHA256` fallback.

---

## Testing
```bash
python3 -m py_compile main.py shadow_core/*.py android_companion/termux_bridge.py
python3 -m unittest -v test_defense.py test_shadow_core.py
```

---

## Known Limitations & Security Notes
- Never expose an unencrypted local HTTP server directly to the public internet—use TLS (reverse proxy) or a private VPN (WireGuard/Tailscale).
- Full offline open-ended AI inference requires a local model server such as **Ollama**.
- Personal WhatsApp/Instagram accounts do not offer official public read/send automation APIs; universal third-party call control is unavailable.
- Default-dialer call screening, `NotificationListenerService`, `AccessibilityService`, and always-on wake word require additional signed native Kotlin services.
- Windows, macOS, and physical Android Termux execution were **not** directly tested on this Linux VM (scripts were validated for syntax/logic; Linux install/startup/stop/update/tests and Android APK signing were executed and verified here).
