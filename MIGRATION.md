# SHADOW-CORE-AI — Repository Migration Log

## Decision: Existing Repository Upgraded Directly (In-Place)

- **Official Repository:** `https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git`
- **Strategy:** Upgraded directly on `main`, **preserving 100% of original Git history** (`0651f17`, `aadbe6a`). No separate unrelated repository was created and no force-push or history rewrite was performed.

## Original Backup

Before upgrading from v3.1.0, the complete original codebase was backed up locally to:
`shadow_data/backups/original_v3.1.0/` (gitignored).

## Version Migration History

### `v3.1.0` (`aadbe6a`) → `v3.2.0` (`c5a61fb`)
- **Preserved:** `main.py`, `test_defense.py`, legacy HTTP routes (`/api/status`, `/api/defence/status`, `/remember`, `/approve`, `/validate`, `/lock`), SQLite table compatibility (`memory`, `audit_log`, `devices`, `settings`).
- **Fixed:**
  - SQLite connection closing leak (`db_session()` + WAL mode + `busy_timeout`).
  - Nested `audit()` / `add_message()` deadlocks inside SQLite write transactions.
  - Removed hardcoded personal identity from `config.py` & `database.py` (now configured during Initial Owner Setup).
  - Upgraded static PBKDF2 salt to per-install random 16-byte salt (legacy v3.1 hashes remain verifiable and auto-upgrade on login).
  - Upgraded single-threaded `HTTPServer` to `ThreadingHTTPServer` with sessions, CSRF protection, rate limiting, and hardened CSP headers.
- **Added:** Encrypted secrets vault (`crypto.py`), protected `MASTER_PROMPT.md` + SHA-256 guard (`master_prompt.py`), multilingual detection (`language.py`), truthful AI brain (`brain.py`), unified WhatsApp/Instagram/SMS/Calls assistant (`comms.py`), device registry & file manager (`devices.py`), quarantined plugin manager (`modules.py`), TRAIN MODE (`train_mode.py`), safe terminal (`terminal.py`), error monitor (`errors.py`), Termux bridge (`android_companion/termux_bridge.py`), and futuristic Matrix / Blue HUD / Dual Screen web UI (`shadow_core/static/`).

### `v3.2.0` (`c5a61fb`) → `v3.3.0` (Current)
- **Added:**
  - Root-level universal lifecycle scripts: `install.sh`, `start.sh`, `stop.sh`, `update.sh`, `rollback.sh`, `uninstall.sh`
  - Windows PowerShell lifecycle scripts: `install.ps1`, `start.ps1`, `stop.ps1`, `update.ps1`, `uninstall.ps1`
  - Linux systemd user service template: `scripts/shadow-core-ai.service`
  - Version management & safe update checker: `shadow_core/updater.py`, `VERSION`, `CHANGELOG.md`, `/api/version`, `/api/updates/*`
  - `cloud` and `hybrid` operating modes alongside `local` and `server`
  - Documented configuration template: `.env.example`
  - Dedicated guides: `INSTALLATION.md`, `MIGRATION.md`
  - Real signed Android Companion APK source (`android_companion/apk_src/`), reproducible builder (`android_companion/build_apk.sh`), and verified built APK (`dist/shadow-core-ai-v3.3.0-companion.apk`).

## Rollback Procedure

1. Roll back to any prior pre-update snapshot:
   ```bash
   bash rollback.sh shadow_data/backups/pre_update_YYYYMMDD_HHMMSS
   ```
2. Roll back to original v3.1.0 commit (non-destructive new branch):
   ```bash
   git checkout -b legacy-v3.1 aadbe6a
   ```
3. Restore any SQLite database snapshot from **Owner Control → Database & Backups**.
