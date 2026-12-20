import hashlib, hmac, os
from .database import connect, audit

def initialize_owner_pin():
    # Set SHADOW_OWNER_PIN in Termux before first launch. Never store the PIN itself.
    pin = os.getenv("SHADOW_OWNER_PIN")
    if not pin:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), b"shadow-core-owner-v3", 200_000).hex()
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('owner_pin_hash',?)", (digest,))
    return True

def verify_owner(pin):
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key='owner_pin_hash'").fetchone()
    if not row:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", pin.encode(), b"shadow-core-owner-v3", 200_000).hex()
    ok = hmac.compare_digest(candidate, row["value"])
    audit("owner_auth", "success" if ok else "failure")
    return ok

def security_locked():
    with connect() as db:
        row = db.execute("SELECT value FROM settings WHERE key='security_lock'").fetchone()
    return bool(row and row["value"] == "1")

def set_security_lock(enabled):
    with connect() as db:
        db.execute("UPDATE settings SET value=? WHERE key='security_lock'", ("1" if enabled else "0",))
    audit("security_lock", str(bool(enabled)))
