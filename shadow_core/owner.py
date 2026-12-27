"""Owner Control System: initial setup, per-install salted PBKDF2 auth, rate limiting, and sessions."""

import hashlib
import hmac
import os
import secrets
import threading
import time

from . import config
from .database import audit, db_session, get_setting, set_setting

_LEGACY_SALT = b"shadow-core-owner-v3"
_ITERATIONS = 200_000

_rate_lock = threading.Lock()
_failed_attempts: dict[str, list[float]] = {}


def _hash_pin(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, _ITERATIONS).hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_owner_configured() -> bool:
    return bool(get_setting("owner_pin_hash", ""))


def get_owner_profile() -> dict:
    name = get_setting("owner_name", "") or config.DEFAULT_OWNER_NAME
    owner_id = get_setting("owner_id", "") or "unconfigured"
    return {
        "configured": is_owner_configured(),
        "owner_name": name,
        "owner_id": owner_id,
        "security_locked": security_locked(),
    }


def initialize_owner_pin() -> bool:
    """Set SHADOW_OWNER_PIN from environment before first launch. Never stores raw PIN."""
    pin = os.getenv("SHADOW_OWNER_PIN", "")
    if not pin:
        return False
    if is_owner_configured():
        return True
    salt = secrets.token_bytes(16)
    digest = _hash_pin(pin, salt)
    set_setting("owner_pin_salt", salt.hex())
    set_setting("owner_pin_hash", digest)
    if os.getenv("SHADOW_OWNER_NAME", "").strip() and not get_setting("owner_name", ""):
        set_setting("owner_name", os.getenv("SHADOW_OWNER_NAME", "").strip())
    if not get_setting("owner_id", ""):
        set_setting("owner_id", "owner-" + secrets.token_hex(4))
    audit("owner_initialized", "Owner PIN hash configured from environment", actor="system")
    return True


def setup_owner(owner_name: str, pin: str, owner_id: str = "") -> dict:
    """Initial one-time setup when no owner PIN hash exists yet."""
    if is_owner_configured():
        raise PermissionError("Owner is already configured. Authenticate as owner to update settings.")
    name = (owner_name or "").strip()
    if len(name) < 2 or len(name) > 80:
        raise ValueError("Owner name must be between 2 and 80 characters.")
    if not pin or len(pin) < 6:
        raise ValueError("Owner PIN/passphrase must be at least 6 characters.")
    oid = (owner_id or "").strip() or ("owner-" + secrets.token_hex(4))
    salt = secrets.token_bytes(16)
    digest = _hash_pin(pin, salt)
    set_setting("owner_pin_salt", salt.hex())
    set_setting("owner_pin_hash", digest)
    set_setting("owner_name", name)
    set_setting("owner_id", oid[:64])
    audit("owner_setup_completed", f"Owner profile initialized: {oid[:64]}", actor="owner")
    return get_owner_profile()


def _check_rate_limit(client_key: str) -> None:
    now = time.time()
    with _rate_lock:
        recent = [t for t in _failed_attempts.get(client_key, []) if now - t < config.AUTH_LOCKOUT_SECONDS]
        _failed_attempts[client_key] = recent
        if len(recent) >= config.MAX_AUTH_ATTEMPTS:
            wait = int(config.AUTH_LOCKOUT_SECONDS - (now - recent[0]))
            raise PermissionError(f"Too many failed attempts. Try again in {max(1, wait)}s.")


def _record_failure(client_key: str) -> None:
    now = time.time()
    with _rate_lock:
        bucket = _failed_attempts.setdefault(client_key, [])
        bucket.append(now)


def _clear_failures(client_key: str) -> None:
    with _rate_lock:
        _failed_attempts.pop(client_key, None)


def verify_owner(pin: str, client_ip: str = "local") -> bool:
    if not isinstance(pin, str) or not pin:
        return False
    stored_hash = get_setting("owner_pin_hash", "")
    if not stored_hash:
        return False
    _check_rate_limit(client_ip)
    salt_hex = get_setting("owner_pin_salt", "")
    if salt_hex:
        salt = bytes.fromhex(salt_hex)
        candidate = _hash_pin(pin, salt)
        ok = hmac.compare_digest(candidate, stored_hash)
    else:
        # Backward compatibility for v3.1.0 hashes created with static salt
        candidate = _hash_pin(pin, _LEGACY_SALT)
        ok = hmac.compare_digest(candidate, stored_hash)
        if ok:
            # Seamlessly upgrade legacy hash to random per-install salt
            new_salt = secrets.token_bytes(16)
            set_setting("owner_pin_salt", new_salt.hex())
            set_setting("owner_pin_hash", _hash_pin(pin, new_salt))
            audit("owner_hash_upgraded", "Upgraded legacy static-salt PIN hash to random per-install salt", actor="system")

    if ok:
        _clear_failures(client_ip)
    else:
        _record_failure(client_ip)
    audit("owner_auth", "success" if ok else "failure", actor=client_ip, severity="info" if ok else "warning")
    return ok


def rotate_owner_pin(current_pin: str, new_pin: str, client_ip: str = "local") -> bool:
    if not verify_owner(current_pin, client_ip=client_ip):
        raise PermissionError("Current owner PIN verification failed.")
    if not new_pin or len(new_pin) < 6:
        raise ValueError("New PIN/passphrase must be at least 6 characters.")
    salt = secrets.token_bytes(16)
    set_setting("owner_pin_salt", salt.hex())
    set_setting("owner_pin_hash", _hash_pin(new_pin, salt))
    revoke_all_sessions()
    audit("owner_pin_rotated", "Owner PIN updated and existing sessions revoked", actor="owner", severity="warning")
    return True


def update_owner_name(new_name: str) -> dict:
    cleaned = (new_name or "").strip()
    if len(cleaned) < 2 or len(cleaned) > 80:
        raise ValueError("Owner name must be between 2 and 80 characters.")
    set_setting("owner_name", cleaned)
    audit("owner_profile_updated", "Owner display name updated", actor="owner")
    return get_owner_profile()


def create_session(actor: str = "owner", client_ip: str = "127.0.0.1", device_id: str | None = None) -> dict:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires_at = time.time() + config.SESSION_TTL_SECONDS
    with db_session() as db:
        db.execute(
            "INSERT INTO sessions(token_hash, actor, device_id, csrf_token, client_ip, expires_at) "
            "VALUES(?,?,?,?,?,?)",
            (_hash_token(token), actor, device_id, csrf, client_ip, expires_at),
        )
    audit("session_created", f"actor={actor} ip={client_ip}", actor=actor)
    return {"token": token, "csrf_token": csrf, "expires_at": expires_at, "actor": actor}


def get_session(token: str) -> dict | None:
    if not token:
        return None
    now = time.time()
    token_hash = _hash_token(token)
    with db_session() as db:
        row = db.execute(
            "SELECT id, actor, device_id, csrf_token, client_ip, expires_at, created_at "
            "FROM sessions WHERE token_hash=?",
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] < now:
            db.execute("DELETE FROM sessions WHERE id=?", (row["id"],))
            return None
        return dict(row)


def revoke_session(token: str) -> None:
    if not token:
        return
    with db_session() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))
    audit("session_revoked", "Owner session logged out", actor="owner")


def revoke_all_sessions() -> int:
    with db_session() as db:
        cur = db.execute("DELETE FROM sessions")
        return cur.rowcount


def list_sessions() -> list[dict]:
    now = time.time()
    with db_session() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        rows = db.execute(
            "SELECT id, actor, device_id, client_ip, expires_at, created_at "
            "FROM sessions ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def security_locked() -> bool:
    return get_setting("security_lock", "0") == "1"


def set_security_lock(enabled: bool):
    set_setting("security_lock", "1" if enabled else "0")
    audit("security_lock", str(bool(enabled)), actor="owner", severity="warning" if enabled else "info")
