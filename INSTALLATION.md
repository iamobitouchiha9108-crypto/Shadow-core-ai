# SHADOW-CORE-AI v3.3.0 — Installation Guide

Mobile-friendly step-by-step installation, startup, update, rollback, and uninstall instructions.

> **Official Repository:** https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
> **Requirements:** Python **3.10+**, Git (for one-command updates). Core runs on Python's standard library with **zero mandatory pip installs**.

---

## 1. Android + Termux (Recommended Mobile Setup)

1. Install **Termux** (and optionally **Termux:API** for battery/SMS/call-log/TTS) from F-Droid.
2. Copy and paste these commands into Termux:
```bash
pkg update && pkg upgrade
pkg install git python
git clone https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
cd Shadow-core-ai
bash install.sh
bash start.sh
```
3. Open **http://127.0.0.1:8000** in Chrome/Edge on your phone.
4. Go to **Owner Control → Complete Owner Setup** to set your own display name and strong PIN (minimum 6 characters).

Optional Android permissions (via Termux:API app + `pkg install termux-api`):
- Microphone (`RECORD_AUDIO`) for voice input
- SMS / Call Log only if you enable them in **Owner Control → Devices & Permissions**
- Notifications (`POST_NOTIFICATIONS`)

Run in background inside Termux:
```bash
bash start.sh --daemon
bash stop.sh
```

---

## 2. Android Companion APK

A real signed companion APK (`dist/shadow-core-ai-v3.3.0-companion.apk`, package `ai.shadowcore.companion`, `minSdk 26`, `targetSdk 35`) is built using `android_companion/build_apk.sh` and verified with `apksigner verify`.

- **Install:** Download or copy `dist/shadow-core-ai-v3.3.0-companion.apk` to your Android phone, allow *Install unknown apps* for your file manager, and install.
- **Setup:** Start SHADOW in Termux (`bash start.sh`) or on your laptop/server, open the **SHADOW-CORE AI** app, grant Microphone/Notification permissions if prompted, and tap **URL** to configure your server address (default `http://127.0.0.1:8000`).
- **Rebuild yourself:**
  ```bash
  bash android_companion/build_apk.sh
  ```
  (Generates a local signing keystore in `shadow_data/android_keystore/`, which is gitignored and never committed.)

*Honest note:* For default-dialer call screening or reading third-party app notifications directly on Android, a separate signed native Kotlin service role is required.

---

## 3. Windows (PowerShell)

1. Install **Python 3.10+** (check *"Add Python to PATH"*) and **Git**.
2. Open PowerShell and run:
```powershell
git clone https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
cd Shadow-core-ai
.\install.ps1
.\start.ps1
```
- **Stop:** `.\stop.ps1`
- **Update:** `.\update.ps1`
- **Uninstall (keeps your data):** `.\uninstall.ps1`
- **Uninstall everything:** `.\uninstall.ps1 -PurgeData`

*Troubleshooting:* If PowerShell blocks script execution, run:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

---

## 4. Linux (Ubuntu / Debian / Fedora / Arch)

```bash
git clone https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
cd Shadow-core-ai
bash install.sh
bash start.sh
```

### Optional Background User Service (systemd)
```bash
mkdir -p ~/.config/systemd/user
cp scripts/shadow-core-ai.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now shadow-core-ai
```

---

## 5. macOS

1. Ensure Xcode Command Line Tools / Homebrew Python 3.10+ & Git are installed (`brew install python git`).
2. Run:
```bash
git clone https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git
cd Shadow-core-ai
bash install.sh
bash start.sh
```
3. Allow Microphone access in **System Settings → Privacy & Security → Microphone** for your browser to use Voice Assistant.

---

## 6. AI Provider Setup (Local, Cloud & Hybrid Modes)

Open **Owner Control → AI Model & Provider Configuration**:
- **Local (`SHADOW_MODE=local`):** Built-in `local_assistant` or local **Ollama** (`http://127.0.0.1:11434`). Works offline.
- **Hybrid (`SHADOW_MODE=hybrid`):** Local/offline first, cloud provider when `ai.external_provider` permission is enabled.
- **Cloud (`SHADOW_MODE=cloud`):** Configure **ChatGPT / OpenAI-compatible** (`ai_api_key`) or **Google Gemini** (`gemini_api_key`) in the **Encrypted Secrets Vault** and enable **External AI Provider Calls** in **Permissions**.
- **Server (`SHADOW_MODE=server`):** Multi-device access over a private VPN (WireGuard/Tailscale) or HTTPS reverse proxy. Never expose raw unencrypted HTTP to the public internet.

---

## 7. Safe Updates, Rollback & Uninstallation

- **Update (preserves `shadow_data/` & `.env`, auto-backs up DB, rolls back if tests fail):**
  ```bash
  bash update.sh
  ```
- **Manual rollback:**
  ```bash
  bash rollback.sh shadow_data/backups/pre_update_YYYYMMDD_HHMMSS
  ```
- **Uninstall safely (keeps your database and `.env`):**
  ```bash
  bash uninstall.sh
  ```
- **Uninstall and delete all local data:**
  ```bash
  bash uninstall.sh --purge-data
  ```
