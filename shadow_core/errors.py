"""Error detection, traceback logging, fix suggestions, and safe validation runner."""

import py_compile
import subprocess
import sys
import traceback

from . import config
from .database import audit, create_backup, db_session

_FIX_RULES = [
    ("ModuleNotFoundError", "Install the missing optional package or switch back to the stdlib backend."),
    ("ImportError", "Verify package installation and Python version compatibility."),
    ("PermissionError", "Check Owner Control Panel permissions, authentication status, or filesystem chmod flags."),
    ("OperationalError", "SQLite error (possibly locked/corrupt). Create a backup and restart or inspect disk space."),
    ("JSONDecodeError", "Ensure request payload or imported JSONL line is valid UTF-8 JSON."),
    ("SyntaxError", "Inspect the reported line number; run syntax checks before activating modified code."),
    ("URLError", "External API or Ollama server unreachable. Check URL, internet access, or local Ollama status."),
    ("HTTPError", "Remote API rejected the request. Verify API key, endpoint URL, and quota/permissions."),
    ("ValueError", "Review input format and bounds validation."),
    ("FileNotFoundError", "Verify the referenced file path exists inside authorized directories."),
]


def suggest_fix(error_type: str, message: str) -> str:
    for key, hint in _FIX_RULES:
        if key in (error_type or "") or key in (message or ""):
            return hint
    return "Review the recorded traceback, verify configuration/permissions, and run diagnostics tests."


def record_error(module: str, exc: BaseException | str, severity: str = "error", tb: str = "") -> int:
    if isinstance(exc, BaseException):
        err_type = type(exc).__name__
        msg = str(exc)
        tb_text = tb or "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    else:
        err_type = "RuntimeError"
        msg = str(exc)
        tb_text = tb
    fix = suggest_fix(err_type, msg)
    with db_session() as db:
        cur = db.execute(
            "INSERT INTO error_logs(module, severity, error_type, message, traceback, suggested_fix) "
            "VALUES(?,?,?,?,?,?)",
            ((module or "core")[:80], severity[:20], err_type[:80], msg[:1000], tb_text[:8000], fix),
        )
        eid = cur.lastrowid
    return eid


def list_errors(include_resolved: bool = True, limit: int = 50) -> list[dict]:
    limit = max(1, min(int(limit), 200))
    with db_session() as db:
        if include_resolved:
            rows = db.execute("SELECT * FROM error_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM error_logs WHERE resolved=0 ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["resolved"] = bool(d["resolved"])
        out.append(d)
    return out


def resolve_error(error_id: int) -> bool:
    with db_session() as db:
        cur = db.execute("UPDATE error_logs SET resolved=1 WHERE id=?", (int(error_id),))
    if cur.rowcount:
        audit("error_resolved", f"#{error_id}", actor="owner")
    return cur.rowcount == 1


def run_syntax_check() -> dict:
    checked = []
    failures = []
    for path in sorted((config.BASE_DIR / "shadow_core").glob("*.py")) + [config.BASE_DIR / "main.py"]:
        if not path.exists():
            continue
        try:
            py_compile.compile(str(path), doraise=True)
            checked.append(str(path.relative_to(config.BASE_DIR)))
        except py_compile.PyCompileError as exc:
            failures.append({"file": str(path.relative_to(config.BASE_DIR)), "error": str(exc)})
    return {"ok": len(failures) == 0, "checked_count": len(checked), "checked": checked, "failures": failures}


def run_self_tests() -> dict:
    """Run repository unittest suite safely and return real stdout/stderr."""
    try:
        res = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", str(config.BASE_DIR), "-p", "test*.py"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(config.BASE_DIR),
        )
        ok = res.returncode == 0
        audit("self_tests_run", f"passed={ok}", actor="owner")
        return {
            "ok": ok,
            "returncode": res.returncode,
            "output": (res.stdout + "\n" + res.stderr).strip()[:6000],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def prepare_safe_repair_snapshot(reason: str = "repair") -> dict:
    return create_backup(f"pre_{reason}")
