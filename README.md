# SHADOW-CORE-AI v3.2.0

A self-hosted, multilingual personal AI operating assistant built for Android/Termux, Linux, Windows, macOS, and modern web browsers.

> **Zero mandatory dependencies:** Core runs on Python's standard library (`sqlite3`, `http.server.ThreadingHTTPServer`, `urllib`, `ast`, `hashlib`, `hmac`). Optional packages (such as `cryptography` for Fernet secret encryption or `numpy`) enhance functionality automatically when installed.

---

## Key Features Implemented

### 1. Owner Control System (`shadow_core/owner.py`)
- No hardcoded assumed personal identity — configure your own display name, ID, and strong PIN/passphrase (minimum 6 chars) during **Initial Owner Setup** (or via `SHADOW_OWNER_NAME` / `SHADOW_OWNER_PIN` env vars).
- Per-install random 16-byte salt with PBKDF2-HMAC-SHA256 (200,000 iterations), backward-compatible with legacy v3.1 hashes (auto-upgrades on successful login).
- Sliding-window rate limiting on failed authentication attempts.
- HttpOnly, SameSite=Strict session cookies, CSRF tokens on state-changing requests, PIN rotation, and session revocation.

### 2. Truthful Multilingual AI Brain (`shadow_core/brain.py`, `shadow_core/language.py`)
- Language auto-detection for **English, Hindi (Devanagari), Hinglish, Urdu (Nastaliq), Roman Urdu, Arabic, Bengali, Tamil, Telugu, Marathi, Gujarati, Punjabi, Spanish, French, German**.
- Real provider connectors:
  - `local_assistant` (built-in offline truthful assistant — telemetry, AST-safe math, UTC time, approved memory/TRAIN retrieval, file text/metadata parsing, draft routing)
  - `ollama` (local offline LLM server, e.g. `http://127.0.0.1:11434`)
  - `openai_compatible` (OpenAI, Groq, OpenRouter, LM Studio, vLLM, etc.)
  - `gemini` (Google Gemini REST API)
- Strict truthfulness policy: never invents facts, never claims unperformed actions succeeded, explicitly flags offline/template drafts and fallback errors.
- Cloud AI providers require explicit Owner permission (`ai.external_provider`).

### 3. Complete Voice Assistant (`shadow_core/voice.py` + Web Speech API)
- Browser Web Speech API Speech-to-Text & `speechSynthesis` Text-to-Speech.
- Language selector (`en-IN`, `hi-IN`, `ur-PK`, etc.), voice picker, speed slider (`0.5x`–`2.0x`), explicit Continuous Conversation Mode toggle, mic start/stop, interrupt/stop speaking, real error display with text fallback, and SQLite voice history.
- Host TTS/STT tool detection (`termux-tts-speak`, `termux-speech-to-text`, `espeak-ng`, `espeak`, `spd-say`, `say`).

### 4. Authorized Communications (`shadow_core/comms.py`, `shadow_core/calls.py`)
- **WhatsApp:** Official Meta WhatsApp Business Cloud API support (encrypted access token + phone number ID). When unconfigured (or for personal WhatsApp), provides safe authorized import, categorization, smart reply drafting (e.g., Hindi instructions → English client reply), approval queue, and `wa.me` manual handoff links. Never bypasses WhatsApp security.
- **Instagram:** Official Meta Instagram Graph API support for Business/Creator messaging. Honest disclosure that universal Instagram call control is unavailable via public APIs.
- **Calls & SMS:** Real Termux:API bridge (`termux-sms-list`, `termux-sms-send`, `termux-call-log`) plus authenticated Android companion webhook (`POST /api/android/event`). Never secretly records calls or bypasses Android permissions.

### 5. Dual Futuristic Interfaces + Dual Screen (`shadow_core/static/`)
Permanent interface switcher:
1. **MATRIX TERMINAL** — pure black, neon green, animated Matrix rain canvas, 3D wireframe digital globe, live network activity chart, real telemetry gauges, functional safe terminal.
2. **BLUE HUD** — dark navy, cyan/electric blue, central animated concentric HUD reacting to lock/voice state, gate diagnostics, system analysis panels, scanning beam.
3. **DUAL SCREEN** — responsive side-by-side (desktop) / stacked (mobile) view combining both interfaces.

### 6. Personal Device Control, Module Manager, TRAIN MODE & Security
- **Devices & Permissions (`shadow_core/devices.py`):** Device registry with hashed one-time pairing tokens, real telemetry/battery (`termux-battery-status` / Linux sysfs), authorized file manager restricted to `SHADOW_FILES_ROOT`, URL launcher, and full Permission Matrix.
- **Module Manager (`shadow_core/modules.py`):** Upload `.py` plugins into quarantine; static AST safety inspection, SHA-256 hash verification, never auto-executes uploaded code. Includes built-in `system_brief` and `unit_calculator` modules.
- **TRAIN MODE (`shadow_core/train_mode.py`):** Manage retrieval records/documents/examples and export/import `data.jsonl`. Protects `protected/MASTER_PROMPT.md` with SHA-256 integrity checks. Honestly notes this does not retrain LLM weights automatically.
- **Safe Terminal (`shadow_core/terminal.py`):** Built-in command suite (`help`, `status`, `memory`, `security`, `validate`, `devices`, `diagnostics`, `voice`, `calls`, `comms`, `modules`, `train`, `errors`, `db`, `ls`, `cat`, `python-check`, `backup`, `run-script`, allowlisted `os` commands). No arbitrary privileged web shell.
- **Error Monitor & Repair (`shadow_core/errors.py`):** Traceback capture, root-cause fix suggestions, syntax checker (`py_compile`), and automated unittest runner.
- **Encrypted Secrets Vault (`shadow_core/crypto.py`):** Uses `cryptography.fernet` when installed, or clearly labeled stdlib `PBKDF2-HMAC-SHA256 + CTR + HMAC-SHA256` Encrypt-then-MAC fallback.

---

## Installation & Startup

### Android + Termux
```bash
pkg update && pkg upgrade
pkg install python termux-api git
bash scripts/install_termux.sh
export SHADOW_OWNER_NAME='Your Name'
export SHADOW_OWNER_PIN='choose-a-strong-pin'
python3 main.py --mode local
```
Open `http://127.0.0.1:8000` in your Android browser.

### Linux / macOS
```bash
bash scripts/install_unix.sh
export SHADOW_OWNER_NAME='Your Name'
export SHADOW_OWNER_PIN='choose-a-strong-pin'
python3 main.py --mode local
```

### Windows (PowerShell)
```powershell
.\scripts\install_windows.ps1
$env:SHADOW_OWNER_NAME="Your Name"
$env:SHADOW_OWNER_PIN="choose-a-strong-pin"
python main.py --mode local
```

### Server Mode (for authorized multi-device access behind HTTPS/VPN)
```bash
SHADOW_ALLOW_EXTERNAL=1 python3 main.py --mode server --host 0.0.0.0 --port 8000
```
Do not expose an unencrypted HTTP instance directly to the public internet—always use TLS (reverse proxy / WireGuard / Tailscale).

---

## Testing
```bash
python3 -m py_compile main.py shadow_core/*.py android_companion/termux_bridge.py
python3 -m unittest -v test_defense.py test_shadow_core.py
```

---

## Honest Limitations & Platform Restrictions
- **LLM inference offline** requires installing/running a local model server such as Ollama; built-in `local_assistant` mode handles deterministic verified tasks only.
- **Personal WhatsApp / Instagram accounts** have no official public read/send automation APIs; only official Business/Creator Cloud APIs or manual `wa.me` handoff drafts are used.
- **Instagram/WhatsApp/Snapchat call control** has no universal public API and is not faked.
- **Default-dialer call screening, AccessibilityService, NotificationListenerService, and always-on wake word** require a signed native Android APK (Kotlin); see `android_companion/README.md`.
- **Encrypted secrets** use `stdlib-pbkdf2-ctr-hmac-sha256` when the optional `cryptography` package is absent.
