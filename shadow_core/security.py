"""Authorized defensive security diagnostics, scope validation, and config audits."""

import ipaddress
import os
import platform
import re
import socket
import stat
from pathlib import Path

from . import config
from .database import audit, get_permission, get_setting
from .master_prompt import ensure_registered as verify_master_prompt

_SECRET_PATTERNS = [
    ("openai_key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("github_pat", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z\-_]{30,}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]


def check_target(target: str) -> dict:
    """Safe validator: only accepts private/loopback IP addresses; performs no port scan."""
    ip = ipaddress.ip_address(str(target).strip())
    if not (ip.is_private or ip.is_loopback):
        raise PermissionError("Starter build only accepts private or loopback IP addresses.")
    audit("security_target_validated", str(ip), actor="owner")
    return {
        "target": str(ip),
        "scope": "private/loopback only",
        "result": "Target validated. No scan was performed.",
    }


def local_diagnostics() -> dict:
    host = socket.gethostname()
    return {
        "hostname": host,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "bind_host": config.HOST,
        "loopback_only": config.HOST in ("127.0.0.1", "::1", "localhost"),
        "operating_mode": get_setting("operating_mode", config.OPERATING_MODE),
        "network_scan": "not run",
        "note": "No external systems are contacted by this diagnostic.",
    }


def authorized_local_port_check(target: str, ports: list[int], authorized: bool = False) -> dict:
    """Defensive loopback/private TCP check requiring explicit owner authorization."""
    if not authorized:
        raise PermissionError("Explicit authorization flag is required for active port checks.")
    if not get_permission("security.local_port_audit"):
        raise PermissionError("Permission 'security.local_port_audit' is disabled in Owner Settings.")
    info = check_target(target)
    ip = info["target"]
    clean_ports = []
    for p in ports[:20]:
        pi = int(p)
        if 1 <= pi <= 65535:
            clean_ports.append(pi)
    if not clean_ports:
        raise ValueError("Provide at least one valid TCP port (1-65535).")

    results = []
    for port in clean_ports:
        s = socket.socket(socket.AF_INET if ":" not in ip else socket.AF_INET6, socket.SOCK_STREAM)
        s.settimeout(0.35)
        try:
            code = s.connect_ex((ip, port))
            results.append({"port": port, "state": "open" if code == 0 else "closed/filtered"})
        except OSError as exc:
            results.append({"port": port, "state": "error", "error": str(exc)})
        finally:
            s.close()

    audit("security_local_port_check", f"target={ip} ports={clean_ports}", actor="owner", severity="warning")
    return {"target": ip, "authorized": True, "scope": "private/loopback only", "results": results}


def run_config_audit() -> dict:
    """Defensive configuration & secret hygiene audit of the local SHADOW installation."""
    checks = []
    pin_set = bool(get_setting("owner_pin_hash", ""))
    checks.append({
        "id": "owner_pin",
        "title": "Owner authentication configured",
        "status": "pass" if pin_set else "warn",
        "detail": "PBKDF2-HMAC-SHA256 hash stored." if pin_set else "No owner PIN set yet. Complete Owner Setup.",
    })
    has_salt = bool(get_setting("owner_pin_salt", ""))
    checks.append({
        "id": "owner_salt",
        "title": "Per-install random password salt",
        "status": "pass" if has_salt else ("warn" if pin_set else "info"),
        "detail": "Random salt active." if has_salt else ("Legacy static salt detected; upgrades automatically on next login." if pin_set else "Pending owner setup."),
    })
    loopback = config.HOST in ("127.0.0.1", "::1", "localhost")
    checks.append({
        "id": "bind_scope",
        "title": "Network binding scope",
        "status": "pass" if loopback else "warn",
        "detail": f"Bound to {config.HOST} ({'loopback only' if loopback else 'external interface enabled — use TLS/VPN reverse proxy!'}).",
    })

    mp = verify_master_prompt()
    checks.append({
        "id": "master_prompt",
        "title": "MASTER_PROMPT integrity",
        "status": "pass" if mp.get("integrity_ok") else "fail",
        "detail": f"SHA-256 verified ({mp.get('sha256', '')[:12]}...)." if mp.get("integrity_ok") else "MASTER_PROMPT missing or modified!",
    })

    key_status = "info"
    key_detail = "Master key not generated yet (created when first secret is saved)."
    if config.KEY_PATH.exists():
        mode = stat.S_IMODE(config.KEY_PATH.stat().st_mode)
        if mode & 0o077:
            key_status = "warn"
            key_detail = f"Key file permissions are {oct(mode)}; recommend chmod 600."
        else:
            key_status = "pass"
            key_detail = f"Key file permissions locked to {oct(mode)}."
    checks.append({"id": "key_perms", "title": "Master encryption key permissions", "status": key_status, "detail": key_detail})

    findings = []
    scan_root = config.BASE_DIR / "shadow_core"
    for path in scan_root.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat_name, rx in _SECRET_PATTERNS:
            if rx.search(text):
                findings.append({"file": str(path.relative_to(config.BASE_DIR)), "pattern": pat_name})
    checks.append({
        "id": "secret_scan",
        "title": "Hardcoded secret scan (shadow_core/)",
        "status": "pass" if not findings else "fail",
        "detail": "No hardcoded key patterns detected." if not findings else f"{len(findings)} potential secret(s) found.",
        "findings": findings,
    })

    score_total = len(checks)
    passed = sum(1 for c in checks if c["status"] == "pass")
    audit("security_config_audit", f"{passed}/{score_total} checks passed", actor="owner")
    return {
        "score": f"{passed}/{score_total}",
        "passed": passed,
        "total": score_total,
        "checks": checks,
        "diagnostics": local_diagnostics(),
    }
