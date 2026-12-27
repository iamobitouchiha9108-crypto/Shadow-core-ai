from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import sqlite3

from . import config
from .crypto import decrypt_secret, encrypt_secret, mask_secret

DEFAULT_PERMISSIONS = [
    ("ai.external_provider", "External AI Provider Calls", "ai", 0,
     "Allow sending prompts/context to an owner-configured external LLM API (e.g., OpenAI-compatible or Gemini). Disclosed before use.", 0),
    ("voice.host_tts", "Host Device Text-to-Speech", "voice", 1,
     "Allow server host TTS commands (termux-tts-speak, espeak-ng, say) when available.", 0),
    ("voice.continuous_listen", "Continuous Voice Listening", "voice", 0,
     "Allow browser continuous voice mode when explicitly activated by the owner.", 0),
    ("comms.whatsapp_send", "WhatsApp Authorized Send", "communication", 0,
     "Allow sending approved replies via official WhatsApp Business Cloud API when configured.", 0),
    ("comms.whatsapp_auto_reply", "WhatsApp Auto-Reply Rules", "communication", 0,
     "Allow automatic replies under explicit owner-configured rules (off by default).", 0),
    ("comms.instagram_send", "Instagram Authorized Send", "communication", 0,
     "Allow sending approved replies via official Instagram Messaging API when configured.", 0),
    ("comms.sms_read", "Android SMS Read (Termux/Companion)", "communication", 0,
     "Allow reading authorized incoming SMS via Termux API or paired Android companion.", 1),
    ("comms.sms_send", "Android SMS Send (Termux/Companion)", "communication", 0,
     "Allow sending approved SMS via Termux API or paired Android companion.", 1),
    ("comms.calls_read", "Android Call Log & Notifications", "communication", 0,
     "Allow viewing authorized call logs/notifications via Termux API or Android companion.", 1),
    ("comms.calls_screen", "Call Screening & Voice Announcement", "communication", 0,
     "Allow caller announcements/screening where Android Telecom role is granted.", 1),
    ("device.files_read", "Authorized File Browse & Read", "device", 1,
     "Allow browsing/reading files strictly inside SHADOW_FILES_ROOT.", 0),
    ("device.files_write", "Authorized File Write/Upload", "device", 1,
     "Allow saving uploaded documents inside SHADOW_DATA_DIR/uploads.", 0),
    ("device.app_launch", "Open Apps & Websites", "device", 0,
     "Allow opening supported apps/URLs on the host via OS launcher (termux-open-url/xdg-open).", 1),
    ("device.media_control", "Permitted Media Control", "device", 0,
     "Allow permitted media playback controls when supported by OS/Termux.", 1),
    ("terminal.safe_os", "Allowlisted Diagnostic OS Commands", "terminal", 0,
     "Allow non-destructive diagnostic OS commands (uname, df, uptime, etc.) for authenticated owners.", 0),
    ("terminal.approved_scripts", "Approved Python Script Execution", "terminal", 0,
     "Allow running owner-approved scripts inside shadow_data/approved_scripts.", 0),
    ("security.local_port_audit", "Authorized Local Port Check", "security", 0,
     "Allow TCP reachability check strictly on loopback/private IPs with explicit confirmation.", 0),
    ("modules.allow_run", "Execute Approved Python Modules", "modules", 1,
     "Allow running owner-approved plugins after static AST safety inspection.", 0),
]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    content TEXT NOT NULL UNIQUE,
    approved INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'owner',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'system',
    severity TEXT NOT NULL DEFAULT 'info',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT,
    name TEXT NOT NULL,
    platform TEXT NOT NULL,
    approved INTEGER NOT NULL DEFAULT 0,
    token_hash TEXT,
    permissions_json TEXT NOT NULL DEFAULT '[]',
    os_info TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    last_seen TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    actor TEXT NOT NULL,
    device_id TEXT,
    csrf_token TEXT NOT NULL,
    client_ip TEXT NOT NULL DEFAULT '',
    expires_at REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS secrets (
    key TEXT PRIMARY KEY,
    ciphertext TEXT NOT NULL,
    backend TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'chat',
    language TEXT NOT NULL DEFAULT 'en',
    contact_name TEXT NOT NULL DEFAULT '',
    contact_handle TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    unread INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    sender TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    translated_content TEXT NOT NULL DEFAULT '',
    media_info TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'delivered',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS voice_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL DEFAULT 'input',
    language TEXT NOT NULL DEFAULT 'en-IN',
    transcript TEXT NOT NULL DEFAULT '',
    response TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS permissions (
    key TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    category TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT '',
    requires_native INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    version TEXT NOT NULL DEFAULT '1.0.0',
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    approved INTEGER NOT NULL DEFAULT 0,
    permissions_json TEXT NOT NULL DEFAULT '[]',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'quarantined',
    last_error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS training_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'document',
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    tags TEXT NOT NULL DEFAULT '',
    source_file TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS automation_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    trigger_type TEXT NOT NULL,
    condition_json TEXT NOT NULL DEFAULT '{}',
    action_type TEXT NOT NULL,
    action_json TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS error_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'error',
    error_type TEXT NOT NULL,
    message TEXT NOT NULL,
    traceback TEXT NOT NULL DEFAULT '',
    suggested_fix TEXT NOT NULL DEFAULT '',
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS comm_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,
    conversation_id INTEGER,
    recipient TEXT NOT NULL,
    recipient_handle TEXT NOT NULL DEFAULT '',
    draft_text TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    source_instruction TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_approval',
    external_id TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS protected_prompts (
    name TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    locked INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'normal',
    due_note TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _ensure_column(db: sqlite3.Connection, table: str, column: str, definition: str):
    existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def connect() -> sqlite3.Connection:
    """Return a configured SQLite connection.

    Note: Kept compatible with legacy callers using `with connect() as db:`.
    Prefer `db_session()` in new code so connections are always closed promptly.
    """
    config.ensure_dirs()
    db = sqlite3.connect(str(config.DB_PATH), timeout=15.0)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 15000")
    try:
        db.execute("PRAGMA journal_mode = WAL")
    except sqlite3.Error:
        pass
    return db


@contextmanager
def db_session():
    """Context manager that commits on success, rolls back on error, and ALWAYS closes."""
    db = connect()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    with db_session() as db:
        db.executescript(SCHEMA_SQL)
        # Forward-migrate v3.1 tables cleanly without losing existing data
        _ensure_column(db, "memory", "source", "TEXT NOT NULL DEFAULT 'owner'")
        _ensure_column(db, "memory", "updated_at", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(db, "audit_log", "actor", "TEXT NOT NULL DEFAULT 'system'")
        _ensure_column(db, "audit_log", "severity", "TEXT NOT NULL DEFAULT 'info'")
        _ensure_column(db, "devices", "device_id", "TEXT")
        _ensure_column(db, "devices", "token_hash", "TEXT")
        _ensure_column(db, "devices", "permissions_json", "TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(db, "devices", "os_info", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(db, "devices", "status", "TEXT NOT NULL DEFAULT 'pending'")
        _ensure_column(db, "devices", "last_seen", "TEXT")

        # Never hardcode an assumed personal identity for new installs
        defaults = {
            "owner_name": config.OWNER_NAME if config.OWNER_NAME != config.DEFAULT_OWNER_NAME else "",
            "owner_id": "",
            "security_lock": "0",
            "operating_mode": config.OPERATING_MODE,
            "ai_provider": "shadow_own",
            "ai_model": "shadow-own-v3.4",
            "ai_base_url": "",
            "ai_temperature": "0.3",
            "ai_truthfulness_strict": "1",
            "voice_language": "en-IN",
            "voice_rate": "1.0",
            "voice_name": "",
            "voice_auto_speak": "0",
            "whatsapp_phone_number_id": "",
            "whatsapp_business_account_id": "",
            "instagram_user_id": "",
            "default_ui_mode": "matrix",
            "alert_ack_id": "0",
        }
        for key, value in defaults.items():
            db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
        # Upgrade legacy default provider to SHADOW Own built-in engine seamlessly
        db.execute("UPDATE settings SET value='shadow_own' WHERE key='ai_provider' AND value='local_assistant'")
        db.execute("UPDATE settings SET value='shadow-own-v3.4' WHERE key='ai_model' AND value='shadow-local-v3'")
        db.execute("UPDATE settings SET value='matrix' WHERE key='default_ui_mode' AND value='dual'")

        for perm_key, label, category, enabled, desc, native in DEFAULT_PERMISSIONS:
            db.execute(
                "INSERT OR IGNORE INTO permissions(key,label,category,enabled,description,requires_native) "
                "VALUES(?,?,?,?,?,?)",
                (perm_key, label, category, enabled, desc, native),
            )


def get_setting(key: str, default: str = "") -> str:
    with db_session() as db:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    with db_session() as db:
        db.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def get_all_settings() -> dict:
    with db_session() as db:
        rows = db.execute("SELECT key, value FROM settings").fetchall()
    hidden = {"owner_pin_hash", "owner_pin_salt", "webhook_verify_secret"}
    return {row["key"]: row["value"] for row in rows if row["key"] not in hidden}


def set_secret(key: str, plaintext: str):
    if not key or not re.match(r"^[a-zA-Z0-9_.\-]{2,80}$", key):
        raise ValueError("Invalid secret key name.")
    if not plaintext:
        delete_secret(key)
        return
    ct, backend = encrypt_secret(plaintext)
    with db_session() as db:
        db.execute(
            "INSERT INTO secrets(key,ciphertext,backend,updated_at) VALUES(?,?,?,CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET ciphertext=excluded.ciphertext, "
            "backend=excluded.backend, updated_at=CURRENT_TIMESTAMP",
            (key, ct, backend),
        )
    audit("secret_updated", f"Updated encrypted secret: {key}", actor="owner", severity="info")


def get_secret(key: str) -> str:
    with db_session() as db:
        row = db.execute("SELECT ciphertext, backend FROM secrets WHERE key=?", (key,)).fetchone()
    if not row:
        return ""
    return decrypt_secret(row["ciphertext"], row["backend"])


def delete_secret(key: str):
    with db_session() as db:
        db.execute("DELETE FROM secrets WHERE key=?", (key,))
    audit("secret_deleted", f"Deleted secret: {key}", actor="owner", severity="info")


def list_secrets_masked() -> list[dict]:
    with db_session() as db:
        rows = db.execute("SELECT key, ciphertext, backend, updated_at FROM secrets ORDER BY key").fetchall()
    out = []
    for row in rows:
        try:
            masked = mask_secret(decrypt_secret(row["ciphertext"], row["backend"]))
            healthy = True
        except Exception:
            masked = "<decrypt error>"
            healthy = False
        out.append({
            "key": row["key"],
            "masked_value": masked,
            "backend": row["backend"],
            "healthy": healthy,
            "updated_at": row["updated_at"],
        })
    return out


def get_permission(key: str) -> bool:
    with db_session() as db:
        row = db.execute("SELECT enabled FROM permissions WHERE key=?", (key,)).fetchone()
    return bool(row and row["enabled"] == 1)


def set_permission(key: str, enabled: bool) -> bool:
    with db_session() as db:
        cur = db.execute(
            "UPDATE permissions SET enabled=?, updated_at=CURRENT_TIMESTAMP WHERE key=?",
            (1 if enabled else 0, key),
        )
    if cur.rowcount:
        audit("permission_changed", f"{key} -> {'enabled' if enabled else 'disabled'}", actor="owner")
    return cur.rowcount == 1


def list_permissions() -> list[dict]:
    with db_session() as db:
        rows = db.execute(
            "SELECT key, label, category, enabled, description, requires_native, updated_at "
            "FROM permissions ORDER BY category, key"
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["requires_native"] = bool(d["requires_native"])
        result.append(d)
    return result


def audit(event: str, detail: str, actor: str = "system", severity: str = "info"):
    with db_session() as db:
        db.execute(
            "INSERT INTO audit_log(event,detail,actor,severity) VALUES(?,?,?,?)",
            (str(event)[:80], str(detail)[:1000], str(actor)[:80], str(severity)[:20]),
        )


def recent_audit(limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    with db_session() as db:
        rows = db.execute(
            "SELECT id, event, detail, actor, severity, created_at FROM audit_log "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def database_stats() -> dict:
    tables = [
        "memory", "audit_log", "devices", "settings", "sessions", "secrets",
        "conversations", "messages", "voice_history", "permissions", "modules",
        "training_records", "automation_rules", "error_logs", "comm_queue",
        "protected_prompts", "tasks",
    ]
    counts = {}
    with db_session() as db:
        for table in tables:
            counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    size = config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0
    return {
        "path": str(config.DB_PATH),
        "size_bytes": size,
        "tables": counts,
        "backups_count": len(list_backups()),
    }


def _safe_label(label: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", (label or "manual").strip())
    return cleaned[:40] or "manual"


def create_backup(label: str = "manual") -> dict:
    config.ensure_dirs()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"shadow_backup_{stamp}_{_safe_label(label)}.db"
    target = config.BACKUPS_DIR / filename
    src = connect()
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    audit("backup_created", filename, actor="owner")
    return {"filename": filename, "path": str(target), "size_bytes": target.stat().st_size}


def list_backups() -> list[dict]:
    config.ensure_dirs()
    items = []
    for p in sorted(config.BACKUPS_DIR.glob("*.db"), reverse=True):
        stat = p.stat()
        items.append({
            "filename": p.name,
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        })
    return items


def restore_backup(filename: str) -> dict:
    if not filename or "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".db"):
        raise ValueError("Invalid backup filename.")
    source = (config.BACKUPS_DIR / filename).resolve()
    if source.parent != config.BACKUPS_DIR.resolve() or not source.exists():
        raise FileNotFoundError("Backup file not found.")
    # Always snapshot current database before restoring
    safety = create_backup("pre_restore")
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(config.DB_PATH))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    audit("backup_restored", f"Restored {filename} (safety backup: {safety['filename']})", actor="owner", severity="warning")
    return {"restored": filename, "safety_backup": safety["filename"]}
