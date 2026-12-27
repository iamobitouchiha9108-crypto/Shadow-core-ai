"""SHADOW-CORE-AI v3 HTTP Server & REST API.

Pure Python stdlib (ThreadingHTTPServer).
Preserves legacy v3.1 routes:
  GET  /api/status
  GET  /api/defence/status
  POST /remember, /approve, /validate, /lock
Adds full REST API under /api/* for the futuristic Matrix / Blue HUD / Dual dashboard.
"""

from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import html
import json
import mimetypes
import os

from . import config
from .brain import (
    add_message,
    chat as ai_chat,
    create_conversation,
    get_ai_config,
    get_messages,
    list_conversations,
    translate_text,
    update_ai_config,
)
from .calls import CallAdapter
from .comms import (
    approve_and_send_queued,
    create_automation_rule,
    ingest_incoming_message,
    integration_status,
    list_automation_rules,
    list_comm_queue,
    list_inbox,
    prepare_smart_reply,
    queue_reply_draft,
    reject_queued,
    summarize_conversation,
    toggle_automation_rule,
)
from .crypto import backend_name as crypto_backend
from .database import (
    audit,
    create_backup,
    database_stats,
    delete_secret,
    get_all_settings,
    get_permission,
    get_setting,
    initialize,
    list_backups,
    list_permissions,
    list_secrets_masked,
    recent_audit,
    restore_backup,
    set_permission,
    set_secret,
    set_setting,
)
from .defense import RealtimeDefenseMonitor, read_system_telemetry
from .devices import (
    approve_device,
    delete_device,
    launch_url_or_app,
    list_authorized_files,
    list_devices,
    local_device_overview,
    read_authorized_file,
    register_device,
    verify_device_token,
)
from .errors import (
    list_errors,
    record_error,
    resolve_error,
    run_self_tests,
    run_syntax_check,
)
from .language import supported_languages
from .master_prompt import ensure_registered as verify_master_prompt, read_master_prompt
from .memory import approve as approve_memory, delete_memory, export_memories, pending as pending_memories, propose as propose_memory, search as search_memories
from .modules import approve_and_toggle_module, list_modules, remove_module, run_module, stage_module
from .owner import (
    create_session,
    get_owner_profile,
    get_session,
    initialize_owner_pin,
    is_owner_configured,
    list_sessions,
    revoke_all_sessions,
    revoke_session,
    rotate_owner_pin,
    security_locked,
    set_security_lock,
    setup_owner,
    update_owner_name,
    verify_owner,
)
from .security import authorized_local_port_check, check_target, local_diagnostics, run_config_audit
from .terminal import execute_command
from .tasks import add_task, complete_task, delete_task, list_tasks
from .updater import check_for_updates, prepare_update_backup, update_preferences, version_status
from .train_mode import add_record as add_train_record, delete_record as delete_train_record, export_jsonl, import_jsonl, list_records as list_train_records, train_status
from .voice import VoiceAdapter, list_voice_history, log_voice_event

defense_monitor = RealtimeDefenseMonitor()

_SESSION_COOKIE = "shadow_session"
_STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
}


class Handler(BaseHTTPRequestHandler):
    server_version = f"SHADOW-CORE-AI/{config.VERSION}"

    def _client_ip(self) -> str:
        return self.client_address[0] if self.client_address else "unknown"

    def _read_cookie_token(self) -> str:
        raw = self.headers.get("Cookie", "")
        if not raw:
            return ""
        jar = SimpleCookie()
        try:
            jar.load(raw)
        except Exception:
            return ""
        m = jar.get(_SESSION_COOKIE)
        return m.value if m else ""

    def _read_bearer_token(self) -> str:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return ""

    def _current_session(self) -> dict | None:
        token = self._read_cookie_token() or self._read_bearer_token()
        if not token:
            return None
        return get_session(token)

    def _require_owner(self, check_csrf: bool = True) -> dict:
        sess = self._current_session()
        if not sess or sess.get("actor") != "owner":
            raise PermissionError("Owner authentication required. Sign in via Owner Control Panel.")
        if check_csrf and not self._read_bearer_token():
            sent_csrf = self.headers.get("X-CSRF-Token", "")
            if not sent_csrf or sent_csrf != sess.get("csrf_token"):
                raise PermissionError("Invalid or missing CSRF token.")
        return sess

    def _require_device_or_owner(self) -> dict:
        bearer = self._read_bearer_token()
        if bearer:
            dev = verify_device_token(bearer)
            if dev:
                return {"actor": "device", "device": dev}
        sess = self._current_session()
        if sess and sess.get("actor") == "owner":
            return {"actor": "owner", "session": sess}
        raise PermissionError("Valid device pairing token or owner session required.")

    def _add_security_headers(self, content_type: str):
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "geolocation=(), camera=(), microphone=(self)")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; connect-src 'self'; font-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'self'",
        )

    def respond(self, body, status: int = 200, content_type: str = "text/html; charset=utf-8", extra_headers: dict | None = None):
        data = body if isinstance(body, (bytes, bytearray)) else str(body).encode("utf-8")
        self.send_response(status)
        self._add_security_headers(content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if content_type.startswith("application/json") else "no-cache")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        defense_monitor.record_request(self.command, urlparse(self.path).path, status)
        self.wfile.write(data)

    def respond_json(self, obj, status: int = 200, extra_headers: dict | None = None):
        self.respond(json.dumps(obj, ensure_ascii=False, default=str), status=status,
                     content_type="application/json; charset=utf-8", extra_headers=extra_headers)

    def _read_body(self, max_bytes: int | None = None) -> bytes:
        limit = max_bytes or config.MAX_BODY_BYTES
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError:
            raise ValueError("Invalid Content-Length header.")
        if length < 0:
            raise ValueError("Negative Content-Length header.")
        if length > limit:
            raise OverflowError(f"Request body exceeds limit ({limit} bytes).")
        return self.rfile.read(length) if length > 0 else b""

    def _read_json(self) -> dict:
        raw = self._read_body()
        if not raw:
            return {}
        try:
            val = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Invalid JSON payload: {exc}")
        if not isinstance(val, dict):
            raise ValueError("JSON body must be an object.")
        return val

    def _serve_static(self, rel_path: str):
        root = config.STATIC_DIR.resolve()
        target = (root / rel_path).resolve()
        if target != root and root not in target.parents:
            self.respond_json({"error": "Forbidden"}, 403)
            return
        if not target.is_file():
            self.respond_json({"error": "Static file not found"}, 404)
            return
        ctype = _STATIC_TYPES.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.respond(target.read_bytes(), 200, ctype)

    # ---------------- GET ----------------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        try:
            if path == "/" or path == "/index.html":
                index_file = config.STATIC_DIR / "index.html"
                if index_file.exists():
                    self.respond(index_file.read_bytes(), 200, "text/html; charset=utf-8")
                else:
                    self.respond("<h1>SHADOW-CORE-AI</h1><p>UI static assets missing.</p>", 500)
                return

            if path == "/manifest.json":
                self._serve_static("manifest.json")
                return

            if path == "/favicon.ico":
                self.respond(b"", 204, "image/x-icon")
                return

            if path.startswith("/static/"):
                self._serve_static(path[len("/static/"):])
                return

            # Legacy v3.1 endpoints preserved verbatim
            if path == "/api/status":
                prof = get_owner_profile()
                self.respond_json({
                    "app": config.APP_NAME,
                    "version": config.VERSION,
                    "owner": prof["owner_name"],
                    "owner_configured": prof["configured"],
                    "security_locked": prof["security_locked"],
                    "operating_mode": get_setting("operating_mode", config.OPERATING_MODE),
                    "default_ui_mode": get_setting("default_ui_mode", "dual"),
                    "crypto_backend": crypto_backend(),
                    "master_prompt_ok": verify_master_prompt().get("integrity_ok", False),
                })
                return

            if path == "/api/defence/status":
                self.respond_json(defense_monitor.snapshot())
                return

            if path == "/api/overview":
                sess = self._current_session()
                self.respond_json({
                    "app": config.APP_NAME,
                    "version": config.VERSION,
                    "owner": get_owner_profile(),
                    "authenticated": bool(sess and sess.get("actor") == "owner"),
                    "csrf_token": sess["csrf_token"] if (sess and sess.get("actor") == "owner") else "",
                    "operating_mode": get_setting("operating_mode", config.OPERATING_MODE),
                    "default_ui_mode": get_setting("default_ui_mode", "dual"),
                    "telemetry": read_system_telemetry(),
                    "ai": get_ai_config(),
                    "voice": VoiceAdapter().status(),
                    "comms": integration_status(),
                    "master_prompt": verify_master_prompt(),
                    "db": database_stats(),
                    "languages": supported_languages(),
                    "pending_memories": len(pending_memories()),
                    "pending_drafts": len(list_comm_queue("pending_approval")),
                    "unresolved_errors": len(list_errors(include_resolved=False, limit=100)),
                    "modules_count": len(list_modules()),
                    "devices_count": len(list_devices()),
                    "crypto_backend": crypto_backend(),
                    "bind_host": config.HOST,
                    "port": config.PORT,
                })
                return

            if path == "/api/owner/profile":
                sess = self._current_session()
                self.respond_json({
                    "profile": get_owner_profile(),
                    "authenticated": bool(sess and sess.get("actor") == "owner"),
                    "csrf_token": sess["csrf_token"] if sess else "",
                    "sessions": list_sessions() if sess else [],
                    "settings": get_all_settings() if sess else {"operating_mode": get_setting("operating_mode", config.OPERATING_MODE), "default_ui_mode": get_setting("default_ui_mode", "dual")},
                    "secrets": list_secrets_masked() if sess else [],
                    "crypto_backend": crypto_backend(),
                })
                return

            if path == "/api/permissions":
                self.respond_json({"permissions": list_permissions()})
                return

            if path == "/api/memory":
                term = qs.get("q", [""])[0]
                self.respond_json({"approved": search_memories(term), "pending": pending_memories()})
                return

            if path == "/api/memory/export":
                self._require_owner(check_csrf=False)
                self.respond_json({"memories": export_memories()})
                return

            if path == "/api/chat/conversations":
                q = qs.get("q", [""])[0]
                ch = qs.get("channel", [""])[0]
                self.respond_json({"conversations": list_conversations(channel=ch, query=q)})
                return

            if path.startswith("/api/chat/conversations/") and path.endswith("/messages"):
                cid = int(path.split("/")[4])
                self.respond_json({"conversation_id": cid, "messages": get_messages(cid)})
                return

            if path == "/api/ai/config":
                self.respond_json(get_ai_config())
                return

            if path == "/api/voice/status":
                self.respond_json({"status": VoiceAdapter().status(), "history": list_voice_history(40)})
                return

            if path == "/api/comms/status":
                self.respond_json({
                    "integrations": integration_status(),
                    "inbox": list_inbox(qs.get("channel", [""])[0], unanswered_only=qs.get("unanswered", ["0"])[0] == "1"),
                    "queue": list_comm_queue(qs.get("status", [""])[0]),
                    "rules": list_automation_rules(),
                })
                return

            if path == "/api/devices":
                self.respond_json({
                    "local": local_device_overview(),
                    "registered": list_devices(),
                    "permissions": [p for p in list_permissions() if p["category"] in ("device", "terminal")],
                })
                return

            if path == "/api/files":
                rel = qs.get("path", [""])[0]
                search_q = qs.get("q", [""])[0]
                self.respond_json(list_authorized_files(rel, search=search_q))
                return

            if path == "/api/files/read":
                rel = qs.get("path", [""])[0]
                self.respond_json(read_authorized_file(rel))
                return

            if path == "/api/modules":
                self.respond_json({"modules": list_modules()})
                return

            if path == "/api/train":
                q = qs.get("q", [""])[0]
                self.respond_json({"status": train_status(), "records": list_train_records(q)})
                return

            if path == "/api/master-prompt":
                self.respond_json(read_master_prompt())
                return

            if path == "/api/security/audit":
                self.respond_json(run_config_audit())
                return

            if path == "/api/errors":
                self.respond_json({"errors": list_errors(include_resolved=True, limit=80)})
                return

            if path == "/api/version":
                self.respond_json(version_status())
                return

            if path == "/api/tasks":
                self.respond_json({"tasks": list_tasks(include_done=qs.get("all", ["0"])[0] == "1")})
                return

            if path == "/api/db/stats":
                self.respond_json({"stats": database_stats(), "backups": list_backups(), "audit": recent_audit(60)})
                return

            self.respond_json({"error": "Not found"}, 404)
        except PermissionError as exc:
            self.respond_json({"error": str(exc)}, 403)
        except FileNotFoundError as exc:
            self.respond_json({"error": str(exc)}, 404)
        except ValueError as exc:
            self.respond_json({"error": str(exc)}, 400)
        except Exception as exc:
            record_error("http_get", exc)
            self.respond_json({"error": str(exc)}, 500)

    # ---------------- POST ----------------
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        # Legacy v3.1 HTML form routes preserved
        if path in ("/remember", "/approve", "/validate", "/lock"):
            self._handle_legacy_post(path)
            return

        try:
            body = self._read_json()

            # --- Public / Auth bootstrap ---
            if path == "/api/owner/setup":
                prof = setup_owner(body.get("owner_name", ""), body.get("pin", ""), body.get("owner_id", ""))
                sess = create_session(actor="owner", client_ip=self._client_ip())
                cookie = f"{_SESSION_COOKIE}={sess['token']}; Path=/; HttpOnly; SameSite=Strict; Max-Age={config.SESSION_TTL_SECONDS}"
                self.respond_json({"ok": True, "profile": prof, "csrf_token": sess["csrf_token"]}, extra_headers={"Set-Cookie": cookie})
                return

            if path == "/api/owner/login":
                if not is_owner_configured():
                    self.respond_json({"error": "Owner not configured yet. Complete Initial Setup first."}, 400)
                    return
                if not verify_owner(body.get("pin", ""), client_ip=self._client_ip()):
                    self.respond_json({"error": "Invalid owner PIN/passphrase."}, 401)
                    return
                sess = create_session(actor="owner", client_ip=self._client_ip())
                cookie = f"{_SESSION_COOKIE}={sess['token']}; Path=/; HttpOnly; SameSite=Strict; Max-Age={config.SESSION_TTL_SECONDS}"
                self.respond_json({"ok": True, "profile": get_owner_profile(), "csrf_token": sess["csrf_token"]}, extra_headers={"Set-Cookie": cookie})
                return

            if path == "/api/owner/logout":
                tok = self._read_cookie_token() or self._read_bearer_token()
                revoke_session(tok)
                cookie = f"{_SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
                self.respond_json({"ok": True}, extra_headers={"Set-Cookie": cookie})
                return

            # --- Android Companion Webhook (device token OR owner session) ---
            if path == "/api/android/event":
                actor_info = self._require_device_or_owner()
                ev_type = body.get("type", "")
                if ev_type == "battery":
                    audit("android_battery_event", json.dumps(body.get("data", {}))[:300], actor=actor_info["actor"])
                    self.respond_json({"ok": True, "recorded": "battery"})
                elif ev_type == "sms_batch":
                    if not get_permission("comms.sms_read"):
                        raise PermissionError("Permission 'comms.sms_read' is disabled.")
                    count = 0
                    for m in (body.get("messages") or [])[:50]:
                        ingest_incoming_message(
                            "sms",
                            str(m.get("address") or "SMS Sender"),
                            str(m.get("address") or ""),
                            str(m.get("body") or ""),
                            source="android_companion",
                        )
                        count += 1
                    self.respond_json({"ok": True, "imported": count})
                elif ev_type == "call_log":
                    if not get_permission("comms.calls_read"):
                        raise PermissionError("Permission 'comms.calls_read' is disabled.")
                    audit("android_call_log_sync", f"count={len(body.get('calls') or [])}", actor=actor_info["actor"])
                    self.respond_json({"ok": True, "recorded": len(body.get("calls") or [])})
                else:
                    raise ValueError("Unsupported Android event type.")
                return

            # --- Interactive AI Chat & Voice (available locally; respects lock) ---
            if path == "/api/chat/send":
                if security_locked():
                    raise PermissionError("System is in EMERGENCY LOCK. Unlock from Owner Control Panel.")
                res = ai_chat(
                    message=body.get("message", ""),
                    conversation_id=body.get("conversation_id"),
                    attachment_name=body.get("attachment_name", ""),
                    attachment_b64=body.get("attachment_b64", ""),
                    source=body.get("source", "chat"),
                )
                self.respond_json(res)
                return

            if path == "/api/chat/translate":
                res = translate_text(body.get("text", ""), body.get("target_language", "en"))
                self.respond_json(res)
                return

            if path == "/api/voice/log":
                vid = log_voice_event(
                    body.get("direction", "input"),
                    body.get("language", "en-IN"),
                    body.get("transcript", ""),
                    body.get("response", ""),
                    body.get("status", "ok"),
                    body.get("error", ""),
                )
                self.respond_json({"ok": True, "id": vid})
                return

            if path == "/api/voice/speak":
                self.respond_json(VoiceAdapter().speak_on_host(body.get("text", ""), body.get("language", "en-IN")))
                return

            if path == "/api/terminal/exec":
                sess = self._current_session()
                is_owner = bool(sess and sess.get("actor") == "owner")
                self.respond_json(execute_command(body.get("command", ""), is_owner_authenticated=is_owner))
                return

            if path == "/api/memory/propose":
                created = propose_memory(body.get("content", ""), body.get("category", "general"), source="dashboard")
                self.respond_json({"ok": True, "created": created})
                return

            if path == "/api/tasks/add":
                self.respond_json(add_task(body.get("title", ""), body.get("priority", "normal"), body.get("due_note", "")))
                return

            if path == "/api/tasks/done":
                self.respond_json({"ok": complete_task(int(body.get("id", 0)), bool(body.get("done", True)))})
                return

            if path == "/api/tasks/delete":
                self.respond_json({"ok": delete_task(int(body.get("id", 0)))})
                return

            if path == "/api/security/validate":
                self.respond_json(check_target(body.get("target", "")))
                return

            if path == "/api/comms/ingest":
                res = ingest_incoming_message(
                    body.get("channel", "whatsapp"),
                    body.get("contact_name", ""),
                    body.get("contact_handle", ""),
                    body.get("content", ""),
                    conversation_id=body.get("conversation_id"),
                    source="manual_import",
                )
                self.respond_json(res)
                return

            if path == "/api/comms/draft":
                if body.get("conversation_id"):
                    res = prepare_smart_reply(
                        int(body["conversation_id"]),
                        body.get("instruction", ""),
                        target_language=body.get("target_language", ""),
                    )
                else:
                    res = {
                        "queued": queue_reply_draft(
                            body.get("channel", "whatsapp"),
                            body.get("recipient", "Contact"),
                            body.get("draft_text", ""),
                            recipient_handle=body.get("recipient_handle", ""),
                            language=body.get("language", "en"),
                            source_instruction=body.get("instruction", ""),
                        )
                    }
                self.respond_json(res)
                return

            if path.startswith("/api/comms/conversations/") and path.endswith("/summarize"):
                cid = int(path.split("/")[4])
                self.respond_json(summarize_conversation(cid))
                return

            # --- Owner-Protected Administrative Endpoints ---
            self._require_owner(check_csrf=True)

            if path == "/api/owner/profile":
                prof = update_owner_name(body.get("owner_name", ""))
                self.respond_json({"ok": True, "profile": prof})
            elif path == "/api/owner/pin":
                rotate_owner_pin(body.get("current_pin", ""), body.get("new_pin", ""), client_ip=self._client_ip())
                self.respond_json({"ok": True, "message": "PIN rotated. Please sign in again."})
            elif path == "/api/owner/lock":
                set_security_lock(bool(body.get("locked", True)))
                self.respond_json({"ok": True, "security_locked": security_locked()})
            elif path == "/api/owner/sessions/revoke-all":
                count = revoke_all_sessions()
                self.respond_json({"ok": True, "revoked": count})
            elif path == "/api/settings":
                allowed = {"operating_mode", "default_ui_mode"}
                for k, v in body.items():
                    if k in allowed:
                        set_setting(k, str(v))
                audit("settings_updated", f"keys={sorted(set(body) & allowed)}", actor="owner")
                self.respond_json({"ok": True, "settings": get_all_settings()})
            elif path == "/api/secrets":
                key = body.get("key", "")
                val = body.get("value", "")
                if body.get("delete"):
                    delete_secret(key)
                else:
                    set_secret(key, val)
                self.respond_json({"ok": True, "secrets": list_secrets_masked()})
            elif path == "/api/permissions":
                ok = set_permission(body.get("key", ""), bool(body.get("enabled", False)))
                if not ok:
                    raise FileNotFoundError("Permission key not found.")
                self.respond_json({"ok": True, "permissions": list_permissions()})
            elif path == "/api/ai/config":
                cfg = update_ai_config(
                    provider=body.get("provider"),
                    model=body.get("model"),
                    base_url=body.get("base_url"),
                    temperature=body.get("temperature"),
                    truthfulness_strict=body.get("truthfulness_strict"),
                )
                self.respond_json({"ok": True, "config": cfg})
            elif path == "/api/voice/settings":
                st = VoiceAdapter().update_settings(
                    language=body.get("language"),
                    rate=body.get("rate"),
                    voice_name=body.get("voice_name"),
                    auto_speak=body.get("auto_speak"),
                )
                self.respond_json({"ok": True, "settings": st})
            elif path == "/api/memory/approve":
                ok = approve_memory(int(body.get("id", 0)))
                self.respond_json({"ok": ok})
            elif path == "/api/memory/delete":
                ok = delete_memory(int(body.get("id", 0)))
                self.respond_json({"ok": ok})
            elif path == "/api/comms/config":
                for k in ("whatsapp_phone_number_id", "whatsapp_business_account_id", "instagram_user_id"):
                    if k in body:
                        set_setting(k, str(body[k]).strip()[:120])
                if body.get("whatsapp_access_token"):
                    set_secret("whatsapp_access_token", body["whatsapp_access_token"])
                if body.get("instagram_access_token"):
                    set_secret("instagram_access_token", body["instagram_access_token"])
                self.respond_json({"ok": True, "integrations": integration_status()})
            elif path == "/api/comms/queue/send":
                self.respond_json(approve_and_send_queued(int(body.get("id", 0))))
            elif path == "/api/comms/queue/reject":
                self.respond_json({"ok": reject_queued(int(body.get("id", 0)))})
            elif path == "/api/comms/rules":
                self.respond_json(create_automation_rule(
                    body.get("name", ""), body.get("trigger_type", "incoming_message"),
                    body.get("action_type", "queue_draft"), body.get("condition"), body.get("action"),
                    bool(body.get("enabled", False)),
                ))
            elif path == "/api/comms/rules/toggle":
                self.respond_json({"ok": toggle_automation_rule(int(body.get("id", 0)), bool(body.get("enabled", False)))})
            elif path == "/api/devices/register":
                self.respond_json(register_device(body.get("name", ""), body.get("platform", "android"), body.get("os_info", "")))
            elif path == "/api/devices/approve":
                self.respond_json({"ok": approve_device(int(body.get("id", 0)), bool(body.get("approved", True)))})
            elif path == "/api/devices/delete":
                self.respond_json({"ok": delete_device(int(body.get("id", 0)))})
            elif path == "/api/devices/launch":
                self.respond_json(launch_url_or_app(body.get("target", "")))
            elif path == "/api/modules/stage":
                self.respond_json(stage_module(body.get("filename", "module.py"), body.get("source", "")))
            elif path == "/api/modules/toggle":
                self.respond_json(approve_and_toggle_module(body.get("name", ""), bool(body.get("enabled", False))))
            elif path == "/api/modules/remove":
                self.respond_json({"ok": remove_module(body.get("name", ""))})
            elif path == "/api/modules/run":
                self.respond_json(run_module(body.get("name", ""), body.get("payload")))
            elif path == "/api/train/add":
                self.respond_json(add_train_record(
                    body.get("title", ""), body.get("content", ""),
                    body.get("kind", "example"), body.get("tags", ""), body.get("source_file", ""),
                ))
            elif path == "/api/train/delete":
                self.respond_json({"ok": delete_train_record(int(body.get("id", 0)))})
            elif path == "/api/train/export":
                self.respond_json(export_jsonl())
            elif path == "/api/train/import":
                self.respond_json(import_jsonl(body.get("jsonl", "")))
            elif path == "/api/security/port-check":
                self.respond_json(authorized_local_port_check(
                    body.get("target", ""), body.get("ports", []), bool(body.get("authorized", False)),
                ))
            elif path == "/api/defence/ack":
                defense_monitor.acknowledge_audit_alerts()
                self.respond_json({"ok": True})
            elif path == "/api/errors/resolve":
                self.respond_json({"ok": resolve_error(int(body.get("id", 0)))})
            elif path == "/api/errors/syntax-check":
                self.respond_json(run_syntax_check())
            elif path == "/api/errors/self-test":
                self.respond_json(run_self_tests())
            elif path == "/api/db/backup":
                self.respond_json(create_backup(body.get("label", "manual")))
            elif path == "/api/db/restore":
                self.respond_json(restore_backup(body.get("filename", "")))
            elif path == "/api/updates/check":
                self.respond_json(check_for_updates())
            elif path == "/api/updates/backup":
                self.respond_json(prepare_update_backup())
            elif path == "/api/updates/prefs":
                self.respond_json(update_preferences(
                    auto_check=body.get("auto_update_check"),
                    auto_update=body.get("auto_update_enabled"),
                ))
            else:
                self.respond_json({"error": "Not found"}, 404)
        except OverflowError as exc:
            self.respond_json({"error": str(exc)}, 413)
        except PermissionError as exc:
            self.respond_json({"error": str(exc)}, 403)
        except FileNotFoundError as exc:
            self.respond_json({"error": str(exc)}, 404)
        except ValueError as exc:
            self.respond_json({"error": str(exc)}, 400)
        except Exception as exc:
            eid = record_error("http_post", exc)
            self.respond_json({"error": str(exc), "error_log_id": eid}, 500)

    def _handle_legacy_post(self, path: str):
        try:
            raw = self._read_body(max_bytes=config.LEGACY_MAX_FORM_BYTES)
            data = parse_qs(raw.decode("utf-8", errors="replace"))
            if path == "/remember":
                propose_memory(data.get("content", [""])[0], data.get("category", ["general"])[0])
                msg = "Memory proposal saved. Approve it before retrieval."
            elif path == "/approve":
                pin = data.get("pin", [""])[0]
                if pin:
                    if not verify_owner(pin, client_ip=self._client_ip()):
                        raise PermissionError("Owner authentication failed.")
                else:
                    sess = self._current_session()
                    if not sess or sess.get("actor") != "owner":
                        raise PermissionError("Owner login or PIN required to approve memories.")
                approve_memory(int(data.get("id", ["0"])[0]))
                msg = "Memory approval updated."
            elif path == "/validate":
                result = check_target(data.get("target", [""])[0])
                msg = str(result)
            elif path == "/lock":
                if not verify_owner(data.get("pin", [""])[0], client_ip=self._client_ip()):
                    raise PermissionError("Owner authentication failed.")
                action = data.get("action", ["lock"])[0]
                set_security_lock(action != "unlock")
                msg = "Security lock updated."
            else:
                self.respond("Not found", 404)
                return
            self.respond(f"<!doctype html><html><body><p>{html.escape(msg)}</p><a href='/'>Back to dashboard</a></body></html>")
        except OverflowError:
            self.respond("Request body too large", 413)
        except Exception as exc:
            self.respond(f"ERROR: {html.escape(str(exc))}", 400)

    def log_message(self, *_):
        pass


def main(mode: str | None = None, host: str | None = None, port: int | None = None):
    if mode:
        os.environ["SHADOW_MODE"] = mode
    if host:
        allow_ext = os.getenv("SHADOW_ALLOW_EXTERNAL", "0") == "1"
        bind_host = host if allow_ext or host in ("127.0.0.1", "::1", "localhost") else "127.0.0.1"
    else:
        bind_host = config.HOST
    bind_port = int(port or config.PORT)

    initialize()
    initialize_owner_pin()
    mp = verify_master_prompt()
    if mode in ("local", "cloud", "hybrid", "server"):
        set_setting("operating_mode", mode)

    print(f"{config.APP_NAME} v{config.VERSION}")
    print(f"Mode: {get_setting('operating_mode', config.OPERATING_MODE).upper()} | Crypto: {crypto_backend()}")
    print(f"MASTER_PROMPT integrity: {'OK' if mp.get('integrity_ok') else 'CHECK REQUIRED'}")
    print(f"Owner configured: {'YES' if is_owner_configured() else 'NO (complete Initial Setup in dashboard)'}")
    print(f"Dashboard: http://{bind_host}:{bind_port}")
    print("Press CTRL+C to stop.")
    server = ThreadingHTTPServer((bind_host, bind_port), Handler)
    server.daemon_threads = True
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down cleanly...")
    finally:
        server.server_close()
