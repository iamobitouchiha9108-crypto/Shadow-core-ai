"""Safe functional terminal engine with built-in commands and restricted allowlist.

Never exposes arbitrary privileged shell execution through the web interface.
"""

from datetime import datetime, timezone
import json
import shlex
import shutil
import subprocess
import sys

from . import config
from .calls import CallAdapter
from .comms import integration_status, list_comm_queue, list_inbox
from .database import audit, create_backup, database_stats, get_permission
from .devices import list_authorized_files, list_devices, local_device_overview, read_authorized_file
from .errors import list_errors, run_syntax_check
from .master_prompt import ensure_registered as mp_status
from .memory import pending, search as search_memory
from .modules import list_modules
from .owner import get_owner_profile, security_locked
from .security import check_target, local_diagnostics, run_config_audit
from .train_mode import train_status
from .voice import VoiceAdapter

# Explicit allowlist of non-destructive diagnostic OS commands (requires terminal.safe_os permission + owner auth)
_ALLOWLIST_OS = {
    "uname": ["uname", "-a"],
    "uptime": ["uptime"],
    "df": ["df", "-h"],
    "free": ["free", "-h"],
    "whoami": ["whoami"],
}


def execute_command(raw_cmd: str, is_owner_authenticated: bool = False) -> dict:
    cmdline = (raw_cmd or "").strip()
    if not cmdline:
        return {"ok": True, "command": "", "output": ""}
    if len(cmdline) > 500:
        return {"ok": False, "command": cmdline, "error": "Command too long (max 500 chars)."}

    try:
        parts = shlex.split(cmdline)
    except ValueError as exc:
        return {"ok": False, "command": cmdline, "error": f"Parse error: {exc}"}

    cmd = parts[0].lower()
    args = parts[1:]

    audit("terminal_command", f"cmd={cmd} auth={is_owner_authenticated}", actor="owner" if is_owner_authenticated else "viewer")

    if cmd == "help":
        out = (
            "SHADOW-CORE-AI Safe Terminal Commands:\n"
            "  help              Show this command list\n"
            "  status            System status, version, lock state, and telemetry\n"
            "  memory [term]     Search approved memories or show pending count\n"
            "  security          Local defensive audit summary\n"
            "  validate <ip>     Validate private/loopback IP scope (no scan)\n"
            "  devices           Host telemetry & registered device list\n"
            "  diagnostics       Local diagnostics & MASTER_PROMPT integrity\n"
            "  voice             Voice adapter & host TTS/STT tool status\n"
            "  calls             Calls/SMS/WhatsApp/Instagram integration status\n"
            "  comms             Inbox threads & pending approval drafts\n"
            "  modules           List built-in and uploaded modules\n"
            "  train             TRAIN MODE dataset status\n"
            "  errors            Recent unresolved application errors\n"
            "  db                SQLite database table statistics\n"
            "  owner             Owner profile & authentication status\n"
            "  ls [subpath]      List files inside SHADOW_FILES_ROOT\n"
            "  cat <subpath>     Read a text file inside SHADOW_FILES_ROOT\n"
            "  date              Current UTC timestamp\n"
            "  pwd               Show authorized SHADOW_FILES_ROOT\n"
            "  python-check      Run py_compile check across shadow_core/\n"
            "  backup [label]    Create SQLite online backup (owner auth required)\n"
            "  run-script <name> Run approved script in approved_scripts/ (owner auth)\n"
            "  os <cmd>          Allowlisted diagnostic OS cmd (uname/uptime/df/free/whoami)\n"
            "  clear             Clear terminal output\n"
            "  dashboard         Print dashboard URL\n"
            "  exit              Display safe shutdown hint"
        )
        return {"ok": True, "command": cmdline, "output": out}

    if cmd == "clear":
        return {"ok": True, "command": cmdline, "output": "", "action": "clear"}

    if cmd == "date":
        return {"ok": True, "command": cmdline, "output": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}

    if cmd == "pwd":
        return {"ok": True, "command": cmdline, "output": str(config.FILES_ROOT)}

    if cmd == "dashboard":
        return {"ok": True, "command": cmdline, "output": f"Dashboard running at http://{config.HOST}:{config.PORT}"}

    if cmd == "exit":
        return {"ok": True, "command": cmdline, "output": "Web terminal session stays open. To stop the server process, press CTRL+C in the host terminal."}

    if cmd == "status":
        t = local_device_overview()
        prof = get_owner_profile()
        bat = f"{t['battery']['percent']}% ({t['battery']['status']})" if t.get("battery") else "N/A"
        lines = [
            f"{config.APP_NAME} v{config.VERSION}",
            f"Owner: {prof['owner_name']} (configured={prof['configured']})",
            f"Security lock: {'LOCKED' if security_locked() else 'UNLOCKED'}",
            f"Host: {t['hostname']} | OS: {t['os']} {t['release']} | Python: {t['python']}",
            f"RAM used: {t['mem_used_percent']}% | Disk free: {round(t['disk_free_bytes'] / (1024**3), 2)} GB | Battery: {bat}",
            f"Uptime: {t['uptime_seconds']}s | Bind: {config.HOST}:{config.PORT}",
        ]
        return {"ok": True, "command": cmdline, "output": "\n".join(lines)}

    if cmd == "owner":
        return {"ok": True, "command": cmdline, "output": json.dumps(get_owner_profile(), indent=2)}

    if cmd == "memory":
        term = " ".join(args)
        rows = search_memory(term, limit=20)
        pend = pending()
        out = f"Approved matches: {len(rows)} | Pending approval: {len(pend)}\n"
        for r in rows:
            out += f"  #{r['id']} [{r['category']}] {r['content']}\n"
        return {"ok": True, "command": cmdline, "output": out.strip()}

    if cmd == "security":
        return {"ok": True, "command": cmdline, "output": json.dumps(run_config_audit(), indent=2)}

    if cmd == "validate":
        if not args:
            return {"ok": False, "command": cmdline, "error": "Usage: validate <private-or-loopback-ip>"}
        try:
            return {"ok": True, "command": cmdline, "output": json.dumps(check_target(args[0]), indent=2)}
        except Exception as exc:
            return {"ok": False, "command": cmdline, "error": str(exc)}

    if cmd == "diagnostics":
        data = {"local": local_diagnostics(), "master_prompt": mp_status()}
        return {"ok": True, "command": cmdline, "output": json.dumps(data, indent=2)}

    if cmd == "devices":
        data = {"local_device": local_device_overview(), "registered": list_devices()}
        return {"ok": True, "command": cmdline, "output": json.dumps(data, indent=2)}

    if cmd == "voice":
        return {"ok": True, "command": cmdline, "output": json.dumps(VoiceAdapter().status(), indent=2)}

    if cmd == "calls":
        return {"ok": True, "command": cmdline, "output": json.dumps(integration_status(), indent=2)}

    if cmd == "comms":
        inbox = list_inbox()
        q = list_comm_queue("pending_approval")
        return {"ok": True, "command": cmdline, "output": f"Open threads: {len(inbox)} | Pending drafts: {len(q)}"}

    if cmd == "modules":
        mods = [{"name": m["name"], "version": m["version"], "status": m["status"], "builtin": m["builtin"]} for m in list_modules()]
        return {"ok": True, "command": cmdline, "output": json.dumps(mods, indent=2)}

    if cmd == "train":
        return {"ok": True, "command": cmdline, "output": json.dumps(train_status(), indent=2)}

    if cmd == "errors":
        errs = list_errors(include_resolved=False, limit=15)
        return {"ok": True, "command": cmdline, "output": json.dumps(errs, indent=2) if errs else "No unresolved errors."}

    if cmd == "db":
        return {"ok": True, "command": cmdline, "output": json.dumps(database_stats(), indent=2)}

    if cmd == "python-check":
        return {"ok": True, "command": cmdline, "output": json.dumps(run_syntax_check(), indent=2)}

    if cmd == "ls":
        try:
            sub = args[0] if args else ""
            res = list_authorized_files(sub)
            lines = [f"DIR: {res['root']}/{res['current']}"]
            for e in res["entries"]:
                tag = "[DIR]" if e["is_dir"] else f"{e['size']}B"
                lines.append(f"  {tag:>8}  {e['path']}")
            return {"ok": True, "command": cmdline, "output": "\n".join(lines)}
        except Exception as exc:
            return {"ok": False, "command": cmdline, "error": str(exc)}

    if cmd == "cat":
        if not args:
            return {"ok": False, "command": cmdline, "error": "Usage: cat <relative-path>"}
        try:
            res = read_authorized_file(args[0])
            return {"ok": True, "command": cmdline, "output": res["content"][:8000]}
        except Exception as exc:
            return {"ok": False, "command": cmdline, "error": str(exc)}

    if cmd == "backup":
        if not is_owner_authenticated:
            return {"ok": False, "command": cmdline, "error": "Owner login required to create backups."}
        label = args[0] if args else "terminal"
        return {"ok": True, "command": cmdline, "output": json.dumps(create_backup(label), indent=2)}

    if cmd == "run-script":
        if not is_owner_authenticated:
            return {"ok": False, "command": cmdline, "error": "Owner login required to run approved scripts."}
        if not get_permission("terminal.approved_scripts"):
            return {"ok": False, "command": cmdline, "error": "Permission 'terminal.approved_scripts' is disabled."}
        if not args:
            return {"ok": False, "command": cmdline, "error": "Usage: run-script <script_name.py>"}
        name = args[0]
        if "/" in name or "\\" in name or ".." in name or not name.endswith(".py"):
            return {"ok": False, "command": cmdline, "error": "Invalid script name."}
        script_path = (config.APPROVED_SCRIPTS_DIR / name).resolve()
        if script_path.parent != config.APPROVED_SCRIPTS_DIR.resolve() or not script_path.exists():
            return {"ok": False, "command": cmdline, "error": f"Script not found in {config.APPROVED_SCRIPTS_DIR}"}
        try:
            r = subprocess.run([sys.executable, str(script_path)], capture_output=True, text=True, timeout=15)
            out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()[:6000]
            return {"ok": r.returncode == 0, "command": cmdline, "output": out}
        except Exception as exc:
            return {"ok": False, "command": cmdline, "error": str(exc)}

    if cmd == "os":
        if not is_owner_authenticated:
            return {"ok": False, "command": cmdline, "error": "Owner login required for diagnostic OS commands."}
        if not get_permission("terminal.safe_os"):
            return {"ok": False, "command": cmdline, "error": "Permission 'terminal.safe_os' is disabled in Owner Settings."}
        if not args or args[0] not in _ALLOWLIST_OS:
            return {"ok": False, "command": cmdline, "error": f"Only allowlisted non-destructive commands are permitted: {', '.join(sorted(_ALLOWLIST_OS))}"}
        target_cmd = _ALLOWLIST_OS[args[0]]
        if not shutil.which(target_cmd[0]):
            return {"ok": False, "command": cmdline, "error": f"Command '{target_cmd[0]}' not installed on this OS."}
        try:
            r = subprocess.run(target_cmd, capture_output=True, text=True, timeout=10)
            return {"ok": r.returncode == 0, "command": cmdline, "output": (r.stdout or r.stderr).strip()[:6000]}
        except Exception as exc:
            return {"ok": False, "command": cmdline, "error": str(exc)}

    # Block destructive/privileged shell patterns explicitly (never pretend to run them)
    _blocked_shell = {"rm", "sudo", "su", "chmod", "chown", "dd", "mkfs", "shutdown", "reboot", "kill", "killall", "wget", "curl", "nc", "nmap", "bash", "sh"}
    if cmd in _blocked_shell:
        return {
            "ok": False,
            "command": cmdline,
            "error": f"Shell command '{cmd}' is blocked for web security. Type 'help' for safe commands, or talk naturally to SHADOW.",
        }

    # Natural conversation right inside the terminal via SHADOW's OWN built-in AI brain!
    try:
        from .brain import chat as ai_chat
        res = ai_chat(cmdline, source="terminal")
        reply = res["assistant_message"]["content"]
        return {
            "ok": True,
            "command": cmdline,
            "mode": "chat",
            "output": f"SHADOW > {reply}",
            "language": res.get("detected_language", {}),
        }
    except Exception as exc:
        return {
            "ok": False,
            "command": cmdline,
            "error": f"Could not process message: {exc}",
        }
