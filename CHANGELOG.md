# Changelog

## 3.7.0 — 2026-12-27
- **Voice & Natural Conversation Upgrade (`dist/shadow-core-ai-v3.7.0-app.apk`):**
  - **Auto-speak ON by default** (with one-time migration for upgrades from v3.6.0 and instant mute toggle).
  - **Fixed garbled accent/pronunciation:** Smart per-message script routing (`en-IN` for English/Hinglish Latin text, `hi-IN` for Devanagari Hindi, `ur-PK` for Urdu/Arabic) instead of forcing a Hindi voice onto English letters.
  - **Best offline voice auto-picker** via Android `tts.getVoices()` + **Voice Picker dropdown**, **Speaking Speed (0.7x–1.4x)** & **Pitch (0.8–1.2)** sliders, and one-tap **Phone TTS Settings** button.
  - **Speech text cleaner:** Removes markdown, symbols, bullets, URLs, version numbers, and emojis before speaking so replies sound smooth and human.
  - **Pending utterance queue + `UtteranceProgressListener`:** No dropped speech during startup, live glowing `SPEAKING` animation on the Matrix Globe / Blue HUD Arc Reactor, and automatic warm voice greeting on launch.
  - **Prominent `TALK` / `STOP` button** in the hero panel (plus tap-to-talk on the glowing core) and warmer, concise conversational replies in `ShadowOwnBrain.java` (including voice commands like `hindi me bolo`, `english me bolo`, `urdu me bolo`, `stop`, `sun rahe ho`).

## 3.6.0 — 2026-12-27
- **Properly Rebuilt Android App (`dist/shadow-core-ai-v3.6.0-app.apk`):**
  - Fixed **Android 15 (`targetSdk 35`) edge-to-edge WindowInsets** (status bar, punch-hole/notch, navigation bar, and keyboard IME overlap).
  - Fixed **Android 11–15 `<queries>`** in `AndroidManifest.xml` so native `SpeechRecognizer` & `TextToSpeech` work cleanly.
  - Added dark splash theme (`res/values/styles.xml`, `colors.xml`), `hardwareAccelerated="true"`, proper `<adaptive-icon>`, and `roundIcon`.
  - Brand-new **5-tab mobile app UI** (`TERMINAL`, `TASKS`, `MEMORY`, `TOOLS`, `SETTINGS`) with rich Markdown chat bubbles, copy/speak buttons, keyboard-aware hero collapse, dark scrollbars, and real live Android telemetry (**Battery %, RAM %, Free Storage, Network**).
  - Added optional on-device **Google Gemini / OpenAI (ChatGPT) API** connector (`CloudAiClient.java`) storing owner keys privately on-device only.
  - Added local **App PIN Lock** screen (salted SHA-256, zero hardcoded passwords).
  - Verified v2+v3 APK signatures via `apksigner` and visually inspected at `390x844` mobile viewport.

## 3.5.0 — 2026-12-27
- **Jarvis-Grade Own Engine (`shadow_core/own_engine.py`):** Executive `briefing`, persistent SQLite tasks (`task add`, `tasks`, `done`), multi-step planner (`plan <goal>`), offline code templates (`code python|html|sql`), crypto/utility toolkit (`passgen`, `sha256`, `b64enc`/`b64dec`, `uuid`, `words`), Math Pro (`sqrt`, `sin`, `cos`, `log`), data storage conversions (`gb`/`mb`/`kb`), and 16-topic BM25 KB.
- **Persistent Tasks API (`shadow_core/tasks.py`):** `GET /api/tasks`, `POST /api/tasks/add`, `/api/tasks/done`, `/api/tasks/delete`.
- **Upgraded Standalone Android APK (`dist/shadow-core-ai-v3.5.0-jarvis.apk`):** Matching native Java `ShadowOwnBrain` v3.5 with briefing, tasks, planner, codegen, utilities, math pro, persistent memory, single persistent terminal (`MATRIX` | `BLUE HUD`), native voice + TTS, and verified v2+v3 APK signatures.
- **Security note:** Never hardcode or commit owner passwords in source code or GitHub — configure owner PIN locally via `.env` or **Owner Control**.

## 3.4.0 — 2026-12-27
- **Single persistent terminal mode:** Only ONE terminal stays active (`MATRIX TERMINAL` or `BLUE HUD`, persisted across reloads); removed duplicate `DUAL SCREEN` clutter and duplicate sidebar `Terminal` tab.
- **Direct AI conversation inside the terminal:** Both Matrix and Blue HUD terminals now support direct Hinglish/Hindi/Urdu/English chat and voice input (`🎤`) alongside safe system commands.
- **Built-in SHADOW Own AI Engine (`shadow_core/own_engine.py`):** Pure-stdlib BM25 retrieval + owner-teachable memory (`yaad rakh ...`, `seekh lo ...`, `remember ...`, `learn ...`) + multilingual dialogue + curated offline knowledge base — **zero Ollama dependency**.
- **Standalone Android APK (`dist/shadow-core-ai-v3.4.0-standalone.apk`):** Bundles the single-terminal UI, native Java `ShadowOwnBrain`, persistent local memory, real battery/device info, native Android `SpeechRecognizer` mic input, and `TextToSpeech` voice output — works **standalone without Termux** (optional `SRV` button connects to any self-hosted backend). Verified v2+v3 APK signatures via `apksigner`.

## 3.3.0 — 2026-12-27
- Universal one-click installation scripts for Android Termux, Linux, macOS (`install.sh`, `start.sh`, `stop.sh`, `update.sh`, `rollback.sh`, `uninstall.sh`) and Windows PowerShell (`install.ps1`, `start.ps1`, `stop.ps1`, `update.ps1`, `uninstall.ps1`).
- Added `.env.example`, `VERSION`, `INSTALLATION.md`, `MIGRATION.md`, and Linux `systemd` user unit template.
- Added `shadow_core/updater.py` with version/compatibility checks, remote update check, pre-update backup metadata, and Owner Control UI card.
- Added `cloud` and `hybrid` operating modes alongside `local` and `server`, plus explicit ChatGPT/OpenAI-compatible labeling.
- Added native Android Companion APK source (`android_companion/apk_src/`), reproducible SDK build script (`android_companion/build_apk.sh`), and built/signed/verified `dist/shadow-core-ai-v3.3.0-companion.apk` (v2+v3 APK signature verified).

## 3.2.0 — 2026-12-27
- Full upgrade: Matrix Terminal Mode, Blue Futuristic HUD Mode, Dual Screen Mode, responsive multi-view dashboard.
- Owner Control System with initial setup, random per-install PBKDF2 salt, sessions, CSRF, rate limiting.
- Encrypted secrets vault (Fernet or stdlib PBKDF2-CTR-HMAC-SHA256 fallback).
- Protected `MASTER_PROMPT.md` with SHA-256 integrity checks.
- Truthful multilingual AI Brain (English, Hindi, Hinglish, Urdu, etc.) with Ollama, OpenAI-compatible, and Gemini connectors.
- Voice Assistant with Web Speech API STT/TTS, speed/voice controls, continuous mode, text fallback, and host tool detection.
- Authorized WhatsApp/Instagram/SMS/Calls communication assistant with draft queue & `wa.me` handoff.
- Device Registry, authorized file manager, permission matrix, quarantined AST-validated Module Manager, TRAIN MODE (`data.jsonl`), safe terminal, error monitor & repair assistant.
- Fixed SQLite connection leak, nested write deadlocks, XSS risk, `DATA_DIR` disk stats, and UI polish issues.

## 3.1.0 — 2026-12-20
- Added real-time defensive monitoring (`defense.py`, `test_defense.py`).

## 3.0.0 — 2026-12-20
- Initial SHADOW-CORE-AI v3 starter release.
