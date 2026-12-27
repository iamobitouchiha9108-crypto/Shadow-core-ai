"""Integrity protection for protected/MASTER_PROMPT.md."""

import hashlib

from . import config
from .database import audit, db_session


def _sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_registered() -> dict:
    path = config.MASTER_PROMPT_PATH
    if not path.exists():
        return {"exists": False, "integrity_ok": False, "sha256": "", "path": str(path)}
    digest = _sha256_file(path)
    new_reg = False
    tamper = False
    expected = digest
    updated_at = None
    locked = True
    with db_session() as db:
        row = db.execute("SELECT sha256, locked, updated_at FROM protected_prompts WHERE name='MASTER_PROMPT'").fetchone()
        if not row:
            db.execute(
                "INSERT INTO protected_prompts(name, sha256, locked) VALUES('MASTER_PROMPT', ?, 1)",
                (digest,),
            )
            new_reg = True
        else:
            expected = row["sha256"]
            locked = bool(row["locked"])
            updated_at = row["updated_at"]
            tamper = (digest != expected)

    if new_reg:
        audit("master_prompt_registered", f"sha256={digest[:16]}...", actor="system")
        return {
            "exists": True,
            "integrity_ok": True,
            "locked": True,
            "sha256": digest,
            "expected_sha256": digest,
            "path": str(path),
        }
    if tamper:
        audit(
            "master_prompt_tamper_alert",
            f"Expected {expected[:12]}... got {digest[:12]}...",
            actor="system",
            severity="critical",
        )
    return {
        "exists": True,
        "integrity_ok": not tamper,
        "locked": locked,
        "sha256": digest,
        "expected_sha256": expected,
        "updated_at": updated_at,
        "path": str(path),
    }


def read_master_prompt() -> dict:
    status = ensure_registered()
    content = ""
    if config.MASTER_PROMPT_PATH.exists():
        content = config.MASTER_PROMPT_PATH.read_text(encoding="utf-8")
    status["content"] = content
    return status


def reject_modification(reason: str = "MASTER_PROMPT is protected and cannot be modified by automated workflows."):
    audit("master_prompt_write_blocked", reason, actor="system", severity="warning")
    raise PermissionError(reason)
