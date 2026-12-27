#!/usr/bin/env python3
"""Optional Android/Termux companion bridge for SHADOW-CORE-AI v3.

Reads ONLY explicitly permitted Termux:API data (battery, SMS inbox, call log)
and pushes it to your paired SHADOW-CORE-AI server using a registered device token.

Usage:
  export SHADOW_SERVER_URL='http://127.0.0.1:8000'
  export SHADOW_DEVICE_TOKEN='sct-your-token-from-device-manager'
  python termux_bridge.py --battery
  python termux_bridge.py --sms --limit 10
  python termux_bridge.py --calls --limit 10
"""

import argparse
import json
import os
import shutil
import subprocess
import urllib.request


def run_termux_json(binary: str, args: list[str]):
    exe = shutil.which(binary)
    if not exe:
        raise RuntimeError(f"'{binary}' not found. Install Termux:API app and run: pkg install termux-api")
    res = subprocess.run([exe, *args], capture_output=True, text=True, timeout=20)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"{binary} exited with {res.returncode}")
    return json.loads(res.stdout or "[]")


def post_event(server: str, token: str, payload: dict):
    url = server.rstrip("/") + "/api/android/event"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="SHADOW-CORE-AI Termux companion bridge")
    parser.add_argument("--server", default=os.getenv("SHADOW_SERVER_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--token", default=os.getenv("SHADOW_DEVICE_TOKEN", ""))
    parser.add_argument("--battery", action="store_true", help="Report battery status")
    parser.add_argument("--sms", action="store_true", help="Sync recent authorized SMS")
    parser.add_argument("--calls", action="store_true", help="Sync recent authorized call log")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    if not args.token:
        raise SystemExit("Set SHADOW_DEVICE_TOKEN (register & approve this phone in SHADOW Devices tab).")

    if args.battery:
        data = run_termux_json("termux-battery-status", [])
        print("Battery:", post_event(args.server, args.token, {"type": "battery", "data": data}))
    if args.sms:
        msgs = run_termux_json("termux-sms-list", ["-l", str(args.limit)])
        print("SMS:", post_event(args.server, args.token, {"type": "sms_batch", "messages": msgs}))
    if args.calls:
        calls = run_termux_json("termux-call-log", ["-l", str(args.limit)])
        print("Calls:", post_event(args.server, args.token, {"type": "call_log", "calls": calls}))


if __name__ == "__main__":
    main()
