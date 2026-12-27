"""Authorized Call/SMS/Third-party adapter status & Termux bridge helper."""

import json
import shutil
import subprocess

from .database import get_permission


class CallAdapter:
    """Call control requires native Android Telecom / default-dialer integration or Termux API."""

    def detect_termux(self) -> dict:
        return {
            "termux_call_log": bool(shutil.which("termux-call-log")),
            "termux_telephony_call": bool(shutil.which("termux-telephony-call")),
            "termux_sms_list": bool(shutil.which("termux-sms-list")),
            "termux_sms_send": bool(shutil.which("termux-sms-send")),
            "termux_notification": bool(shutil.which("termux-notification")),
            "termux_notification_list": bool(shutil.which("termux-notification-list")),
        }

    def status(self) -> dict:
        tools = self.detect_termux()
        has_sms = tools["termux_sms_list"] or tools["termux_sms_send"]
        has_call_log = tools["termux_call_log"]
        return {
            "normal_calls": "Termux call-log available" if has_call_log else "Android Telecom integration required",
            "sms": "Termux SMS API detected" if has_sms else "Termux API or Android companion required",
            "whatsapp_instagram_snapchat": "No universal public call-control API",
            "termux_tools": tools,
            "permissions": {
                "sms_read": get_permission("comms.sms_read"),
                "sms_send": get_permission("comms.sms_send"),
                "calls_read": get_permission("comms.calls_read"),
                "calls_screen": get_permission("comms.calls_screen"),
            },
            "note": "This Python dashboard never bypasses Android permissions, never secretly records calls, and cannot answer third-party calls by itself.",
        }

    def read_termux_call_log(self, limit: int = 20) -> dict:
        if not get_permission("comms.calls_read"):
            return {"ok": False, "error": "Permission 'comms.calls_read' is disabled."}
        exe = shutil.which("termux-call-log")
        if not exe:
            return {"ok": False, "error": "termux-call-log not installed (install Termux:API app & pkg install termux-api)."}
        try:
            res = subprocess.run([exe, "-l", str(max(1, min(int(limit), 100)))], capture_output=True, text=True, timeout=15)
            if res.returncode != 0:
                return {"ok": False, "error": res.stderr.strip() or "termux-call-log failed"}
            return {"ok": True, "calls": json.loads(res.stdout or "[]")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def read_termux_sms(self, limit: int = 20) -> dict:
        if not get_permission("comms.sms_read"):
            return {"ok": False, "error": "Permission 'comms.sms_read' is disabled."}
        exe = shutil.which("termux-sms-list")
        if not exe:
            return {"ok": False, "error": "termux-sms-list not installed (install Termux:API app & pkg install termux-api)."}
        try:
            res = subprocess.run([exe, "-l", str(max(1, min(int(limit), 100)))], capture_output=True, text=True, timeout=15)
            if res.returncode != 0:
                return {"ok": False, "error": res.stderr.strip() or "termux-sms-list failed"}
            return {"ok": True, "messages": json.loads(res.stdout or "[]")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def send_termux_sms(self, number: str, text: str) -> dict:
        if not get_permission("comms.sms_send"):
            return {"ok": False, "error": "Permission 'comms.sms_send' is disabled."}
        exe = shutil.which("termux-sms-send")
        if not exe:
            return {"ok": False, "error": "termux-sms-send not installed."}
        clean_num = "".join(ch for ch in (number or "") if ch.isdigit() or ch == "+")
        if len(clean_num) < 3:
            return {"ok": False, "error": "Invalid recipient phone number."}
        try:
            res = subprocess.run([exe, "-n", clean_num, text[:1000]], capture_output=True, text=True, timeout=15)
            if res.returncode != 0:
                return {"ok": False, "error": res.stderr.strip() or "SMS send failed"}
            return {"ok": True, "sent_to": clean_num}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
