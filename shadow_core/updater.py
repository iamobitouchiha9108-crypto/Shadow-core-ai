"""Version management, compatibility checks, safe update checks, and rollback metadata."""

from pathlib import Path
import os
import platform
import subprocess
import sys
import urllib.error
import urllib.request

from . import config
from .database import audit, create_backup, get_setting, list_backups, set_setting

REPO_URL = "https://github.com/iamobitouchiha9108-crypto/Shadow-core-ai.git"
RAW_VERSION_URL = "https://raw.githubusercontent.com/iamobitouchiha9108-crypto/Shadow-core-ai/main/VERSION"
MIN_PYTHON = (3, 10)


def _git_output(*args: str) -> str:
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=str(config.BASE_DIR),
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def _parse_version(ver: str) -> tuple[int, ...]:
    nums = []
    for part in (ver or "").strip().lstrip("v").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            nums.append(int(digits))
    return tuple(nums) if nums else (0, 0, 0)


def read_changelog(max_chars: int = 4000) -> str:
    path = config.BASE_DIR / "CHANGELOG.md"
    if not path.exists():
        return "No CHANGELOG.md found."
    return path.read_text(encoding="utf-8", errors="replace")[:max_chars]


def compatibility_check() -> dict:
    py_ver = sys.version_info[:3]
    py_ok = py_ver >= MIN_PYTHON
    return {
        "python_version": platform.python_version(),
        "min_python": ".".join(str(x) for x in MIN_PYTHON),
        "python_ok": py_ok,
        "os": platform.system(),
        "machine": platform.machine(),
        "is_termux": bool(os.getenv("TERMUX_VERSION") or Path("/data/data/com.termux").exists()),
        "git_available": bool(_git_output("--version")),
        "data_dir_writable": os.access(str(config.DATA_DIR), os.W_OK),
    }


def version_status() -> dict:
    commit = _git_output("rev-parse", "--short", "HEAD") or "unknown"
    branch = _git_output("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    remote = _git_output("remote", "get-url", "origin") or REPO_URL
    dirty = bool(_git_output("status", "--porcelain"))
    return {
        "app": config.APP_NAME,
        "version": config.VERSION,
        "commit": commit,
        "branch": branch,
        "remote_url": remote,
        "working_tree_dirty": dirty,
        "auto_update_check": get_setting("auto_update_check", "0") == "1",
        "auto_update_enabled": get_setting("auto_update_enabled", "0") == "1",
        "last_update_check": get_setting("last_update_check", ""),
        "compatibility": compatibility_check(),
        "backups_count": len(list_backups()),
        "release_notes_preview": read_changelog(1800),
        "note": "Updates never overwrite shadow_data/ or .env. Always create a backup before updating.",
    }


def check_for_updates() -> dict:
    """Safely check remote commit/version without modifying files or user data."""
    local_commit = _git_output("rev-parse", "HEAD")
    local_ver = config.VERSION
    remote_commit = ""
    remote_ver = ""
    errors = []

    try:
        res = subprocess.run(
            ["git", "ls-remote", "origin", "HEAD"],
            cwd=str(config.BASE_DIR),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode == 0 and res.stdout.strip():
            remote_commit = res.stdout.strip().split()[0]
        else:
            errors.append(res.stderr.strip() or "git ls-remote returned empty output")
    except Exception as exc:
        errors.append(f"git ls-remote unavailable: {exc}")

    try:
        with urllib.request.urlopen(RAW_VERSION_URL, timeout=10) as resp:
            remote_ver = resp.read().decode("utf-8", errors="ignore").strip()
    except (urllib.error.URLError, OSError) as exc:
        # Normal when remote repo has not yet pushed v3.3.0 VERSION file
        errors.append(f"VERSION file check: {exc}")

    update_available = False
    reason = "Up to date."
    if remote_ver and _parse_version(remote_ver) > _parse_version(local_ver):
        update_available = True
        reason = f"Remote version {remote_ver} is newer than local {local_ver}."
    elif remote_commit and local_commit and remote_commit != local_commit:
        # Compare whether local commit is actually ahead (local dev) or behind
        if remote_ver and _parse_version(local_ver) > _parse_version(remote_ver):
            update_available = False
            reason = f"Local version ({local_ver}) is ahead of remote ({remote_ver})."
        else:
            update_available = False
            reason = "Local and remote commit SHAs differ. Run 'bash update.sh' (or check git log) to review."

    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).isoformat()
    set_setting("last_update_check", stamp)
    audit("update_check", f"local={local_ver} remote={remote_ver or 'unknown'} avail={update_available}", actor="owner")
    return {
        "checked_at": stamp,
        "local_version": local_ver,
        "local_commit": local_commit[:12] if local_commit else "unknown",
        "remote_version": remote_ver or None,
        "remote_commit": remote_commit[:12] if remote_commit else None,
        "update_available": update_available,
        "reason": reason,
        "update_command": "bash update.sh (Termux/Linux/macOS) or .\\update.ps1 (Windows)",
        "errors": errors,
    }


def prepare_update_backup() -> dict:
    """Snapshot SQLite DB and record current commit hash for safe rollback."""
    bk = create_backup("pre_update")
    commit = _git_output("rev-parse", "HEAD") or "unknown"
    set_setting("last_rollback_commit", commit)
    set_setting("last_rollback_backup", bk["filename"])
    return {"backup": bk, "rollback_commit": commit}


def update_preferences(auto_check: bool | None = None, auto_update: bool | None = None) -> dict:
    if auto_check is not None:
        set_setting("auto_update_check", "1" if auto_check else "0")
    if auto_update is not None:
        set_setting("auto_update_enabled", "1" if auto_update else "0")
    audit("update_preferences_changed", f"check={get_setting('auto_update_check')} auto={get_setting('auto_update_enabled')}", actor="owner")
    return {
        "auto_update_check": get_setting("auto_update_check", "0") == "1",
        "auto_update_enabled": get_setting("auto_update_enabled", "0") == "1",
    }
