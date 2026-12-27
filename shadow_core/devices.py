"""Personal device registry, authorized file browser, telemetry, and safe launcher."""

from pathlib import Path
import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess

from . import config
from .database import audit, db_session, get_permission
from .defense import read_system_telemetry


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register_device(name: str, dev_platform: str, os_info: str = "") -> dict:
    name = (name or "").strip()[:80]
    dev_platform = (dev_platform or "").strip().lower()[:30]
    if not name:
        raise ValueError("Device name is required.")
    if dev_platform not in ("android", "windows", "linux", "macos", "browser", "ios", "server"):
        raise ValueError("Unsupported platform.")
    device_id = "dev-" + secrets.token_hex(6)
    pairing_token = "sct-" + secrets.token_urlsafe(24)
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO devices(device_id, name, platform, approved, token_hash, os_info, status) "
            "VALUES(?,?,?,0,?,?, 'pending')",
            (device_id, name, dev_platform, _hash_token(pairing_token), (os_info or "")[:160]),
        )
        row_id = cur.lastrowid
    audit("device_registered", f"{name} ({dev_platform}) id={device_id}", actor="owner")
    return {
        "id": row_id,
        "device_id": device_id,
        "name": name,
        "platform": dev_platform,
        "approved": False,
        "pairing_token": pairing_token,
        "note": "Save this pairing token now; only its SHA-256 hash is stored in SQLite.",
    }


def list_devices() -> list[dict]:
    with db_session() as db:
        rows = db.execute(
            "SELECT id, device_id, name, platform, approved, permissions_json, os_info, status, last_seen, created_at "
            "FROM devices ORDER BY id DESC"
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["approved"] = bool(d["approved"])
        try:
            d["permissions"] = json.loads(d.pop("permissions_json") or "[]")
        except Exception:
            d["permissions"] = []
        out.append(d)
    return out


def approve_device(device_db_id: int, approved: bool = True) -> bool:
    status = "approved" if approved else "revoked"
    with db_session() as db:
        cur = db.execute(
            "UPDATE devices SET approved=?, status=? WHERE id=?",
            (1 if approved else 0, status, int(device_db_id)),
        )
    if cur.rowcount:
        audit("device_approval_changed", f"id={device_db_id} -> {status}", actor="owner")
    return cur.rowcount == 1


def delete_device(device_db_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("DELETE FROM devices WHERE id=?", (int(device_db_id),))
    if cur.rowcount:
        audit("device_removed", f"id={device_db_id}", actor="owner")
    return cur.rowcount == 1


def verify_device_token(token: str) -> dict | None:
    if not token:
        return None
    th = _hash_token(token)
    with db_session() as db:
        row = db.execute(
            "SELECT id, device_id, name, platform, approved, status FROM devices WHERE token_hash=?",
            (th,),
        ).fetchone()
        if not row or not row["approved"]:
            return None
        db.execute("UPDATE devices SET last_seen=CURRENT_TIMESTAMP WHERE id=?", (row["id"],))
        return dict(row)


def local_device_overview() -> dict:
    t = read_system_telemetry()
    termux_battery = None
    exe = shutil.which("termux-battery-status")
    if exe:
        try:
            r = subprocess.run([exe], capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                termux_battery = json.loads(r.stdout)
        except Exception:
            pass
    if termux_battery:
        t["battery"] = {
            "percent": termux_battery.get("percentage"),
            "status": termux_battery.get("status"),
            "source": "termux-api",
        }
    t["files_root"] = str(config.FILES_ROOT)
    t["platform_capabilities"] = {
        "termux_battery": bool(exe),
        "termux_open_url": bool(shutil.which("termux-open-url")),
        "xdg_open": bool(shutil.which("xdg-open")),
        "os_name": platform.system(),
    }
    return t


def _safe_resolve_file(rel_path: str) -> Path:
    root = config.FILES_ROOT.resolve()
    target = (root / (rel_path or "")).resolve()
    if target != root and root not in target.parents:
        raise PermissionError("Path traversal blocked. Access is restricted to SHADOW_FILES_ROOT.")
    return target


def list_authorized_files(rel_path: str = "", search: str = "") -> dict:
    if not get_permission("device.files_read"):
        raise PermissionError("Permission 'device.files_read' is disabled.")
    base = _safe_resolve_file(rel_path)
    if not base.exists():
        raise FileNotFoundError("Directory not found.")
    entries = []
    if search:
        term = search.lower()
        for p in base.rglob("*"):
            if len(entries) >= 100:
                break
            if p.name.startswith("."):
                continue
            if term in p.name.lower():
                rel = str(p.relative_to(config.FILES_ROOT.resolve()))
                entries.append({
                    "name": p.name,
                    "path": rel,
                    "is_dir": p.is_dir(),
                    "size": p.stat().st_size if p.is_file() else 0,
                })
    else:
        for p in sorted(base.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:200]:
            if p.name.startswith("."):
                continue
            rel = str(p.relative_to(config.FILES_ROOT.resolve()))
            entries.append({
                "name": p.name,
                "path": rel,
                "is_dir": p.is_dir(),
                "size": p.stat().st_size if p.is_file() else 0,
            })
    return {"root": str(config.FILES_ROOT.resolve()), "current": rel_path, "entries": entries}


def read_authorized_file(rel_path: str) -> dict:
    if not get_permission("device.files_read"):
        raise PermissionError("Permission 'device.files_read' is disabled.")
    target = _safe_resolve_file(rel_path)
    if not target.is_file():
        raise FileNotFoundError("File not found.")
    if target.name.lower().endswith(".key") or target.name.startswith(".master"):
        raise PermissionError("Key material cannot be read through file browser.")
    size = target.stat().st_size
    if size > 512 * 1024:
        raise ValueError("File exceeds 512 KB preview limit.")
    content = target.read_text(encoding="utf-8", errors="replace")
    return {"path": rel_path, "name": target.name, "size": size, "content": content}


def launch_url_or_app(target: str) -> dict:
    if not get_permission("device.app_launch"):
        raise PermissionError("Permission 'device.app_launch' is disabled in Owner Permissions.")
    cleaned = (target or "").strip()
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise ValueError("Only http:// or https:// URLs can be launched safely via the web launcher.")
    for tool in ("termux-open-url", "xdg-open", "open"):
        exe = shutil.which(tool)
        if exe:
            try:
                subprocess.Popen([exe, cleaned], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                audit("device_url_launched", cleaned[:200], actor="owner")
                return {"launched": True, "tool": tool, "target": cleaned}
            except Exception as exc:
                return {"launched": False, "error": str(exc)}
    return {"launched": False, "error": "No OS URL launcher found on this server host (use browser directly)."}
