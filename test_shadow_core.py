"""Comprehensive automated tests for SHADOW-CORE-AI v3.2.0.

Uses an isolated temp SHADOW_DATA_DIR so tests never pollute real data.
"""

from http.server import ThreadingHTTPServer
from pathlib import Path
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from shadow_core import config
from shadow_core.app import Handler
from shadow_core.brain import chat, draft_reply_from_instruction, inspect_uploaded_file, safe_eval_math
from shadow_core.comms import approve_and_send_queued, ingest_incoming_message, list_inbox, prepare_smart_reply
from shadow_core.crypto import decrypt_secret, encrypt_secret, mask_secret
from shadow_core.database import (
    create_backup,
    database_stats,
    delete_secret,
    get_secret,
    initialize,
    list_backups,
    restore_backup,
    set_permission,
    set_secret,
)
from shadow_core.devices import approve_device, list_authorized_files, register_device, verify_device_token
from shadow_core.errors import list_errors, record_error, resolve_error, run_syntax_check
from shadow_core.language import detect_language
from shadow_core.master_prompt import ensure_registered, reject_modification
from shadow_core.memory import approve, delete_memory, pending, propose, search
from shadow_core.modules import approve_and_toggle_module, inspect_module_source, remove_module, run_module, stage_module
from shadow_core.owner import create_session, get_session, is_owner_configured, revoke_session, rotate_owner_pin, security_locked, set_security_lock, setup_owner, verify_owner
from shadow_core.security import check_target, run_config_audit
from shadow_core.terminal import execute_command
from shadow_core.train_mode import add_record, delete_record, export_jsonl, import_jsonl, list_records


class ShadowCoreUpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="shadow_test_"))
        cls._orig = (
            config.DATA_DIR, config.BACKUPS_DIR, config.UPLOADS_DIR,
            config.MODULES_STAGING_DIR, config.MODULES_ACTIVE_DIR,
            config.APPROVED_SCRIPTS_DIR, config.KEY_PATH, config.DB_PATH,
            config.FILES_ROOT,
        )
        config.DATA_DIR = cls.tmp
        config.BACKUPS_DIR = cls.tmp / "backups"
        config.UPLOADS_DIR = cls.tmp / "uploads"
        config.MODULES_STAGING_DIR = cls.tmp / "modules_staging"
        config.MODULES_ACTIVE_DIR = cls.tmp / "modules_active"
        config.APPROVED_SCRIPTS_DIR = cls.tmp / "approved_scripts"
        config.KEY_PATH = cls.tmp / ".master.key"
        config.DB_PATH = cls.tmp / "shadow_core.db"
        config.FILES_ROOT = cls.tmp
        config.ensure_dirs()
        initialize()
        ensure_registered()

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        (
            config.DATA_DIR, config.BACKUPS_DIR, config.UPLOADS_DIR,
            config.MODULES_STAGING_DIR, config.MODULES_ACTIVE_DIR,
            config.APPROVED_SCRIPTS_DIR, config.KEY_PATH, config.DB_PATH,
            config.FILES_ROOT,
        ) = cls._orig
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _http_json(self, method: str, path: str, body=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            hdrs["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8")), dict(r.headers)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="ignore")
            try:
                return e.code, json.loads(raw), dict(e.headers)
            except Exception:
                return e.code, {"raw": raw}, dict(e.headers)

    def test_01_crypto_secrets_vault(self):
        ct, backend = encrypt_secret("super-secret-api-token-12345")
        self.assertNotIn("super-secret-api-token-12345", ct)
        self.assertEqual(decrypt_secret(ct, backend), "super-secret-api-token-12345")
        self.assertTrue(mask_secret("super-secret-api-token-12345").startswith("su"))
        set_secret("test_key", "my-token-xyz")
        self.assertEqual(get_secret("test_key"), "my-token-xyz")
        delete_secret("test_key")
        self.assertEqual(get_secret("test_key"), "")

    def test_02_master_prompt_integrity(self):
        mp = ensure_registered()
        self.assertTrue(mp["exists"])
        self.assertTrue(mp["integrity_ok"])
        with self.assertRaises(PermissionError):
            reject_modification()

    def test_03_owner_setup_auth_sessions(self):
        self.assertFalse(is_owner_configured())
        with self.assertRaises(ValueError):
            setup_owner("Owner", "123")  # too short
        prof = setup_owner("Test Owner", "StrongPass#2026", "owner-test")
        self.assertTrue(prof["configured"])
        self.assertTrue(verify_owner("StrongPass#2026", "127.0.0.1"))
        self.assertFalse(verify_owner("WrongPass", "127.0.0.2"))
        sess = create_session("owner", "127.0.0.1")
        self.assertIsNotNone(get_session(sess["token"]))
        revoke_session(sess["token"])
        self.assertIsNone(get_session(sess["token"]))
        rotate_owner_pin("StrongPass#2026", "NewStrong#2027", "127.0.0.1")
        self.assertTrue(verify_owner("NewStrong#2027", "127.0.0.1"))

    def test_04_language_detection_multilingual(self):
        self.assertEqual(detect_language("Hello, how can I help you today?")["code"], "en")
        self.assertEqual(detect_language("नमस्ते, आप कैसे हैं?")["code"], "hi")
        self.assertEqual(detect_language("Shadow, is client ko politely bata do hum samajh gaye")["code"], "hi-latn")
        self.assertEqual(detect_language("آپ کیسے ہیں، شکریہ")["code"], "ur")

    def test_05_brain_truthfulness_and_math(self):
        self.assertEqual(safe_eval_math("125 * 48"), 6000)
        self.assertIsNone(safe_eval_math("__import__('os').system('id')"))
        res = chat("calculate 250 * 4")
        self.assertIn("1000", res["assistant_message"]["content"])
        sys_res = chat("system status")
        self.assertIn("Hostname", sys_res["assistant_message"]["content"])
        wa_res = chat("Shadow, WhatsApp par client ka message padhkar jawab do")
        self.assertIn("WhatsApp", wa_res["assistant_message"]["content"])
        # File inspection
        att = inspect_uploaded_file("notes.txt", b"Hello SHADOW test document")
        self.assertEqual(att["kind"], "text")
        self.assertIn("Hello SHADOW", att["preview"])

    def test_06_memory_workflow(self):
        self.assertTrue(propose("Owner prefers concise answers", "prefs"))
        pend = pending()
        self.assertEqual(len(pend), 1)
        self.assertTrue(approve(pend[0]["id"]))
        found = search("concise")
        self.assertEqual(len(found), 1)
        self.assertTrue(delete_memory(found[0]["id"]))

    def test_07_comms_whatsapp_handoff_no_fake_send(self):
        ing = ingest_incoming_message("whatsapp", "Client A", "+919800000001", "Hello, what is the price for your project?")
        self.assertEqual(ing["category"], "inquiry")
        self.assertEqual(ing["language"]["code"], "en")
        inbox = list_inbox("whatsapp", unanswered_only=True)
        self.assertTrue(any(c["id"] == ing["conversation_id"] for c in inbox))
        prep = prepare_smart_reply(ing["conversation_id"], "is client ko politely bata do ki hum samajh gaye hain")
        qid = prep["queued"]["id"]
        self.assertIn("wa.me/919800000001", prep["queued"]["handoff_url"])
        # Must NOT fake sending when API is unconfigured!
        send_res = approve_and_send_queued(qid)
        self.assertFalse(send_res["sent"])
        self.assertEqual(send_res["status"], "manual_handoff_required")

    def test_08_devices_and_path_traversal_guard(self):
        dev = register_device("Test Phone", "android", "Android 14")
        self.assertIsNone(verify_device_token(dev["pairing_token"]))  # unapproved
        self.assertTrue(approve_device(dev["id"], True))
        self.assertIsNotNone(verify_device_token(dev["pairing_token"]))
        (config.FILES_ROOT / "safe_note.txt").write_text("ok", encoding="utf-8")
        listing = list_authorized_files("")
        self.assertTrue(any(e["name"] == "safe_note.txt" for e in listing["entries"]))
        with self.assertRaises(PermissionError):
            list_authorized_files("../../etc")

    def test_09_module_manager_quarantine_and_ast_check(self):
        risky = "import subprocess\ndef run(ctx):\n    return subprocess.call(['ls'])"
        rep = inspect_module_source(risky)
        self.assertEqual(rep["risk_level"], "high")
        self.assertTrue(rep["warnings"])

        safe_src = (
            'MODULE_INFO = {"name": "greeter", "version": "1.0.0", "description": "test"}\n'
            'def run(ctx):\n'
            '    return {"hi": ctx["payload"].get("who", "world")}\n'
        )
        staged = stage_module("greeter.py", safe_src)
        self.assertEqual(staged["status"], "quarantined")
        with self.assertRaises(PermissionError):
            run_module("greeter", {"who": "shadow"})  # blocked before approval
        approve_and_toggle_module("greeter", True)
        res = run_module("greeter", {"who": "owner"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["output"]["hi"], "owner")
        self.assertTrue(remove_module("greeter"))
        # Built-in modules
        self.assertTrue(run_module("system_brief")["ok"])
        self.assertEqual(run_module("unit_calculator", {"value": 0, "conversion": "c_to_f"})["output"]["result"], 32.0)

    def test_10_train_mode_and_jsonl(self):
        rec = add_record("Greeting Policy", "Always greet clients warmly.", kind="instruction", tags="support")
        self.assertTrue(list_records("Greeting"))
        exp = export_jsonl()
        self.assertGreaterEqual(exp["count"], 1)
        imp = import_jsonl(exp["jsonl"])
        self.assertGreaterEqual(imp["added"], 1)
        with self.assertRaises(PermissionError):
            add_record("Bad", "test", source_file="MASTER_PROMPT.md")
        self.assertTrue(delete_record(rec["id"]))

    def test_11_terminal_security_and_errors(self):
        self.assertTrue(execute_command("help")["ok"])
        self.assertTrue(execute_command("status")["ok"])
        self.assertFalse(execute_command("rm -rf /")["ok"])
        self.assertFalse(execute_command("os uname", is_owner_authenticated=False)["ok"])
        self.assertTrue(run_syntax_check()["ok"])
        eid = record_error("unit_test", ValueError("sample test error"))
        self.assertTrue(any(e["id"] == eid for e in list_errors()))
        self.assertTrue(resolve_error(eid))

    def test_12_backup_restore_and_audit(self):
        bk = create_backup("test_snap")
        self.assertTrue(any(b["filename"] == bk["filename"] for b in list_backups()))
        res = restore_backup(bk["filename"])
        self.assertEqual(res["restored"], bk["filename"])
        self.assertIn("memory", database_stats()["tables"])
        audit = run_config_audit()
        self.assertIn("score", audit)

    def test_13_http_api_auth_csrf_and_ui(self):
        # Dashboard HTML served with security headers
        with urllib.request.urlopen(self.base_url + "/", timeout=5) as r:
            html_body = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("MATRIX TERMINAL", html_body)
            self.assertIn("BLUE HUD", html_body)
            self.assertNotIn("DUAL SCREEN", html_body)
            self.assertEqual(r.headers.get("X-Frame-Options"), "DENY")

        # Static assets served
        with urllib.request.urlopen(self.base_url + "/static/styles.css", timeout=5) as r:
            self.assertEqual(r.status, 200)
        with urllib.request.urlopen(self.base_url + "/static/app.js", timeout=5) as r:
            self.assertEqual(r.status, 200)

        # Unauthenticated protected POST must return 403
        st, _, _ = self._http_json("POST", "/api/owner/lock", {"locked": True})
        self.assertEqual(st, 403)

        # Login with current rotated PIN
        st, data, hdrs = self._http_json("POST", "/api/owner/login", {"pin": "NewStrong#2027"})
        self.assertEqual(st, 200)
        cookie = hdrs.get("Set-Cookie", "").split(";")[0]
        csrf = data["csrf_token"]

        # Missing CSRF must fail
        st, _, _ = self._http_json("POST", "/api/owner/lock", {"locked": True}, headers={"Cookie": cookie})
        self.assertEqual(st, 403)

        # Valid Cookie + CSRF succeeds
        st, lock_data, _ = self._http_json(
            "POST", "/api/owner/lock", {"locked": True},
            headers={"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st, 200)
        self.assertTrue(lock_data["security_locked"])

        # Unlock again
        st, lock_data, _ = self._http_json(
            "POST", "/api/owner/lock", {"locked": False},
            headers={"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st, 200)
        self.assertFalse(lock_data["security_locked"])

        # Legacy endpoint check
        st, status_data, _ = self._http_json("GET", "/api/status")
        self.assertEqual(st, 200)
        self.assertEqual(status_data["version"], config.VERSION)

    def test_14_updater_and_version_api(self):
        st, ver, _ = self._http_json("GET", "/api/version")
        self.assertEqual(st, 200)
        self.assertEqual(ver["version"], "3.7.0")
        self.assertTrue(ver["compatibility"]["python_ok"])
        self.assertIn("release_notes_preview", ver)

        st, data, hdrs = self._http_json("POST", "/api/owner/login", {"pin": "NewStrong#2027"})
        self.assertEqual(st, 200)
        cookie = hdrs.get("Set-Cookie", "").split(";")[0]
        csrf = data["csrf_token"]

        st, bk, _ = self._http_json(
            "POST", "/api/updates/backup", {},
            headers={"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st, 200)
        self.assertIn("backup", bk)
        self.assertIn("rollback_commit", bk)

        st, prefs, _ = self._http_json(
            "POST", "/api/updates/prefs", {"auto_update_check": True, "auto_update_enabled": False},
            headers={"Cookie": cookie, "X-CSRF-Token": csrf},
        )
        self.assertEqual(st, 200)
        self.assertTrue(prefs["auto_update_check"])
        self.assertFalse(prefs["auto_update_enabled"])

    def test_15_own_engine_and_terminal_chat(self):
        # Direct Hinglish conversation right inside terminal — NO Ollama mention!
        hi = execute_command("hi shadow")
        self.assertTrue(hi["ok"])
        self.assertEqual(hi.get("mode"), "chat")
        self.assertNotIn("ollama", hi["output"].lower())

        # Cyber-defense refusal on unauthorized hack request
        hack = execute_command("Hack the device")
        self.assertTrue(hack["ok"])
        self.assertIn("security", hack["output"].lower())
        self.assertNotIn("i don't have a verified offline answer", hack["output"].lower())

        # Jarvis v3.5.0 tasks, briefing, planner, passgen, sha256, sqrt, storage & unit conversions
        tk = execute_command("task add Finish UI review")
        self.assertTrue(tk["ok"])
        self.assertIn("Finish UI review", execute_command("tasks")["output"])
        brief = execute_command("briefing")
        self.assertIn("BRIEFING", brief["output"])
        plan = execute_command("plan Launch my app")
        self.assertIn("Execution Plan", plan["output"])
        pw = execute_command("passgen 20")
        self.assertIn("20 chars", pw["output"])
        sh = execute_command("sha256: shadow")
        self.assertIn("SHA-256", sh["output"])
        self.assertIn("12", execute_command("sqrt(144)")["output"])
        self.assertIn("90", execute_command("500 ka 18%")["output"])
        self.assertIn("6.2137", execute_command("10 km to miles")["output"])
        self.assertIn("10240", execute_command("10 gb to mb")["output"])

        # Teach SHADOW right from the terminal and verify retrieval
        learned = execute_command("seekh lo mera favourite color neon green hai")
        self.assertTrue(learned["ok"])
        recall = execute_command("mera favourite color kya hai")
        self.assertTrue(recall["ok"])
        self.assertIn("neon green", recall["output"].lower())

        # Destructive shell commands stay blocked
        blocked = execute_command("rm -rf /")
        self.assertFalse(blocked["ok"])


if __name__ == "__main__":
    unittest.main()
