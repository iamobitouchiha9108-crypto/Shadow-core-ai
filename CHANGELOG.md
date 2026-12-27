# Changelog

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
