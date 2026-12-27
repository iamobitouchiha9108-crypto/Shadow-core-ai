"""Modular Plugin / Module Manager with static AST safety validation.

Uploaded Python modules are NEVER executed automatically. They are placed into
quarantine, statically inspected via AST, hashed with SHA-256, and require
explicit owner approval before enabling or running.
"""

from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import re
import traceback

from . import config
from .database import audit, db_session, get_permission

_DANGEROUS_IMPORTS = {
    "subprocess", "ctypes", "pickle", "marshal", "pty", "paramiko", "shutil", "signal", "multiprocessing",
}
_DANGEROUS_CALLS = {
    "eval", "exec", "compile", "__import__", "system", "popen", "rmtree", "remove", "unlink",
}

BUILTIN_MODULES = {
    "system_brief": {
        "name": "system_brief",
        "version": "1.0.0",
        "description": "Generates a real-time briefing from SQLite memory, pending drafts, and host telemetry.",
        "permissions": ["read:telemetry", "read:database"],
        "builtin": True,
    },
    "unit_calculator": {
        "name": "unit_calculator",
        "version": "1.0.0",
        "description": "Offline converter for length, weight, temperature, and percentage calculations.",
        "permissions": ["none"],
        "builtin": True,
    },
}


def inspect_module_source(source: str) -> dict:
    """Statically parse Python source and return safety report without executing it."""
    warnings = []
    imports = set()
    meta = {}
    syntax_ok = True
    syntax_error = ""
    has_run = False

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {
            "syntax_ok": False,
            "syntax_error": f"Line {exc.lineno}: {exc.msg}",
            "warnings": ["Syntax error prevents safe inspection."],
            "imports": [],
            "has_run_function": False,
            "metadata": {},
            "risk_level": "blocked",
        }

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                imports.add(root)
                if root in _DANGEROUS_IMPORTS:
                    warnings.append(f"Restricted import detected: '{root}' (line {node.lineno})")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root:
                imports.add(root)
                if root in _DANGEROUS_IMPORTS:
                    warnings.append(f"Restricted import detected: 'from {root}' (line {node.lineno})")
        elif isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Name):
                fn_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fn_name = node.func.attr
            if fn_name in _DANGEROUS_CALLS:
                warnings.append(f"Potentially risky call '{fn_name}()' (line {node.lineno})")
        elif isinstance(node, ast.FunctionDef) and node.name == "run":
            has_run = True
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "MODULE_INFO":
                    try:
                        val = ast.literal_eval(node.value)
                        if isinstance(val, dict):
                            meta = val
                    except Exception:
                        warnings.append("MODULE_INFO could not be parsed as a static literal dict.")

    risk = "low"
    if any("Restricted import" in w or "exec(" in w or "eval(" in w or "system(" in w for w in warnings):
        risk = "high"
    elif warnings:
        risk = "medium"

    return {
        "syntax_ok": syntax_ok,
        "syntax_error": syntax_error,
        "warnings": warnings,
        "imports": sorted(imports),
        "has_run_function": has_run,
        "metadata": meta,
        "risk_level": risk,
    }


def stage_module(filename: str, source: str) -> dict:
    """Validate and save an uploaded Python module into quarantine (never auto-runs)."""
    safe_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", Path(filename or "module").stem)[:48]
    if not safe_name:
        raise ValueError("Invalid module filename.")
    if len(source) > 200_000:
        raise ValueError("Module source exceeds 200 KB limit.")

    report = inspect_module_source(source)
    if not report["syntax_ok"]:
        raise ValueError(f"Module syntax error: {report['syntax_error']}")

    meta = report["metadata"]
    mod_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", str(meta.get("name") or safe_name))[:48]
    version = str(meta.get("version") or "1.0.0")[:24]
    description = str(meta.get("description") or "Owner-uploaded Python module")[:400]
    perms = meta.get("permissions") if isinstance(meta.get("permissions"), list) else []
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()

    config.ensure_dirs()
    out_file = config.MODULES_STAGING_DIR / f"{mod_name}.py"
    out_file.write_text(source, encoding="utf-8")

    with db_session() as db:
        db.execute(
            "INSERT INTO modules(name, version, filename, sha256, enabled, approved, permissions_json, warnings_json, description, status) "
            "VALUES(?,?,?,?,0,0,?,?,?, 'quarantined') "
            "ON CONFLICT(name) DO UPDATE SET version=excluded.version, filename=excluded.filename, "
            "sha256=excluded.sha256, enabled=0, approved=0, permissions_json=excluded.permissions_json, "
            "warnings_json=excluded.warnings_json, description=excluded.description, status='quarantined', last_error=''",
            (mod_name, version, out_file.name, digest, json.dumps(perms), json.dumps(report["warnings"]), description),
        )
    audit("module_staged", f"{mod_name} v{version} risk={report['risk_level']} sha256={digest[:12]}", actor="owner")
    return {"name": mod_name, "version": version, "sha256": digest, "status": "quarantined", "inspection": report}


def list_modules() -> list[dict]:
    items = []
    for key, info in BUILTIN_MODULES.items():
        items.append({
            "id": None,
            **info,
            "enabled": True,
            "approved": True,
            "status": "active",
            "warnings": [],
            "sha256": "builtin",
            "last_error": "",
        })
    with db_session() as db:
        rows = db.execute("SELECT * FROM modules ORDER BY id DESC").fetchall()
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["approved"] = bool(d["approved"])
        d["builtin"] = False
        d["permissions"] = json.loads(d.pop("permissions_json") or "[]")
        d["warnings"] = json.loads(d.pop("warnings_json") or "[]")
        items.append(d)
    return items


def approve_and_toggle_module(name: str, enabled: bool) -> dict:
    with db_session() as db:
        row = db.execute("SELECT * FROM modules WHERE name=?", (name,)).fetchone()
        if not row:
            raise FileNotFoundError(f"Module '{name}' not found.")
        staging = config.MODULES_STAGING_DIR / row["filename"]
        active = config.MODULES_ACTIVE_DIR / row["filename"]
        if enabled:
            if not staging.exists():
                raise FileNotFoundError("Staged module file missing.")
            # Verify integrity before activating
            current_hash = hashlib.sha256(staging.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
            if current_hash != row["sha256"]:
                raise PermissionError("Module SHA-256 changed since staging. Re-upload and re-inspect.")
            active.write_text(staging.read_text(encoding="utf-8"), encoding="utf-8")
            status = "active"
        else:
            status = "disabled"
        db.execute(
            "UPDATE modules SET approved=1, enabled=?, status=? WHERE name=?",
            (1 if enabled else 0, status, name),
        )
    audit("module_toggled", f"{name} -> {status}", actor="owner", severity="warning" if enabled else "info")
    return {"name": name, "status": status, "enabled": enabled}


def remove_module(name: str) -> bool:
    if name in BUILTIN_MODULES:
        raise PermissionError("Built-in modules cannot be deleted.")
    with db_session() as db:
        row = db.execute("SELECT filename FROM modules WHERE name=?", (name,)).fetchone()
        if not row:
            return False
        for folder in (config.MODULES_STAGING_DIR, config.MODULES_ACTIVE_DIR):
            p = folder / row["filename"]
            if p.exists():
                p.unlink()
        db.execute("DELETE FROM modules WHERE name=?", (name,))
    audit("module_removed", name, actor="owner")
    return True


def run_module(name: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    if name == "system_brief":
        from .defense import read_system_telemetry
        from .comms import list_comm_queue, list_inbox
        from .memory import pending, search
        t = read_system_telemetry()
        return {
            "ok": True,
            "module": name,
            "output": {
                "hostname": t["hostname"],
                "disk_free_gb": round(t["disk_free_bytes"] / (1024**3), 2),
                "mem_used_percent": t["mem_used_percent"],
                "approved_memories": len(search("", limit=200)),
                "pending_memories": len(pending()),
                "open_comm_threads": len(list_inbox()),
                "pending_drafts": len(list_comm_queue("pending_approval")),
            },
        }
    if name == "unit_calculator":
        value = float(payload.get("value", 0))
        conv = str(payload.get("conversion", "c_to_f")).lower()
        table = {
            "c_to_f": (value * 9 / 5 + 32, "°F"),
            "f_to_c": ((value - 32) * 5 / 9, "°C"),
            "km_to_mi": (value * 0.621371, "mi"),
            "mi_to_km": (value / 0.621371, "km"),
            "kg_to_lb": (value * 2.20462, "lb"),
            "lb_to_kg": (value / 2.20462, "kg"),
        }
        if conv not in table:
            return {"ok": False, "error": f"Unknown conversion. Use: {', '.join(table)}"}
        res, unit = table[conv]
        return {"ok": True, "module": name, "output": {"input": value, "conversion": conv, "result": round(res, 4), "unit": unit}}

    if not get_permission("modules.allow_run"):
        raise PermissionError("Permission 'modules.allow_run' is disabled.")

    with db_session() as db:
        row = db.execute("SELECT * FROM modules WHERE name=?", (name,)).fetchone()
    if not row:
        raise FileNotFoundError(f"Module '{name}' not found.")
    if not row["enabled"] or not row["approved"]:
        raise PermissionError(f"Module '{name}' is quarantined/disabled. Owner must approve and enable it first.")

    path = config.MODULES_ACTIVE_DIR / row["filename"]
    if not path.exists():
        raise FileNotFoundError("Active module file missing.")
    digest = hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    if digest != row["sha256"]:
        raise PermissionError("Module integrity hash mismatch. Refusing to execute.")

    try:
        spec = importlib.util.spec_from_file_location(f"shadow_plugin_{name}", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not hasattr(mod, "run") or not callable(mod.run):
            raise ValueError("Module does not define a callable run(context) function.")
        out = mod.run({"payload": payload, "app_version": config.VERSION})
        audit("module_executed", name, actor="owner")
        return {"ok": True, "module": name, "output": out}
    except Exception as exc:
        tb = traceback.format_exc()
        with db_session() as db:
            db.execute("UPDATE modules SET last_error=?, status='error' WHERE name=?", (str(exc)[:400], name))
        return {"ok": False, "module": name, "error": str(exc), "traceback": tb}
