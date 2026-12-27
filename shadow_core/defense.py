"""Real-time local defensive monitor and lightweight stdlib host telemetry."""

import os
import platform
import shutil
import socket
import threading
import time
from collections import deque

from . import config
from .database import get_setting, recent_audit, set_setting
from .owner import security_locked

_BOOT_TIME = time.time()


def read_system_telemetry() -> dict:
    """Collect real OS telemetry using stdlib only; return None for unavailable metrics."""
    disk_path = config.DATA_DIR if config.DATA_DIR.exists() else Path_fallback()
    disk = shutil.disk_usage(str(disk_path))
    mem_total = None
    mem_available = None
    mem_percent = None
    load_avg = None

    try:
        meminfo = {}
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) == 2:
                        val = parts[1].strip().split()[0]
                        if val.isdigit():
                            meminfo[parts[0].strip()] = int(val) * 1024
            mem_total = meminfo.get("MemTotal")
            mem_available = meminfo.get("MemAvailable") or meminfo.get("MemFree")
            if mem_total and mem_available is not None:
                mem_percent = round(((mem_total - mem_available) / mem_total) * 100, 1)
    except OSError:
        pass

    try:
        if hasattr(os, "getloadavg"):
            load_avg = [round(v, 2) for v in os.getloadavg()]
    except OSError:
        pass

    battery = _read_linux_battery()
    return {
        "hostname": socket.gethostname(),
        "os": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count() or 1,
        "load_avg": load_avg,
        "mem_total_bytes": mem_total,
        "mem_available_bytes": mem_available,
        "mem_used_percent": mem_percent,
        "disk_total_bytes": disk.total,
        "disk_free_bytes": disk.free,
        "disk_used_percent": round(((disk.total - disk.free) / disk.total) * 100, 1) if disk.total else 0,
        "uptime_seconds": int(time.time() - _BOOT_TIME),
        "battery": battery,
    }


def Path_fallback() -> str:
    return "."


def _read_linux_battery():
    base = "/sys/class/power_supply"
    if not os.path.isdir(base):
        return None
    try:
        for name in os.listdir(base):
            if name.startswith("BAT") or name.lower().startswith("battery"):
                cap = os.path.join(base, name, "capacity")
                st = os.path.join(base, name, "status")
                if os.path.exists(cap):
                    percent = int(open(cap, "r", encoding="utf-8").read().strip())
                    status = open(st, "r", encoding="utf-8").read().strip() if os.path.exists(st) else "unknown"
                    return {"percent": percent, "status": status, "source": f"sysfs:{name}"}
    except Exception:
        return None
    return None


class RealtimeDefenseMonitor:
    """Tracks local HTTP activity and exposes defensive health alerts."""

    def __init__(self, window_seconds=300, max_events=200):
        self.window_seconds = window_seconds
        self.max_events = max_events
        self._lock = threading.Lock()
        self._requests = deque()
        self._alerts = deque(maxlen=max_events)
        self._total_requests = 0
        self._total_errors = 0

    def record_request(self, method, path, status):
        now = time.monotonic()
        with self._lock:
            self._total_requests += 1
            if status >= 400:
                self._total_errors += 1
            self._requests.append((now, method, path, status))
            cutoff = now - self.window_seconds
            while self._requests and self._requests[0][0] < cutoff:
                self._requests.popleft()
            if status >= 400:
                self._alerts.append({
                    "level": "warning" if status < 500 else "critical",
                    "message": f"{method} {path} returned HTTP {status}",
                    "timestamp": time.time(),
                })

    def acknowledge_audit_alerts(self):
        rows = recent_audit(1)
        if rows:
            set_setting("alert_ack_id", str(rows[0]["id"]))

    def snapshot(self):
        telemetry = read_system_telemetry()
        now = time.monotonic()
        with self._lock:
            cutoff = now - self.window_seconds
            while self._requests and self._requests[0][0] < cutoff:
                self._requests.popleft()
            request_count = len(self._requests)
            error_count = sum(1 for item in self._requests if item[3] >= 400)
            recent_paths = [
                {"method": m, "path": p, "status": s}
                for _, m, p, s in list(self._requests)[-12:]
            ]
            alerts = list(self._alerts)

        audit_rows = recent_audit(100)
        try:
            ack_id = int(get_setting("alert_ack_id", "0"))
        except ValueError:
            ack_id = 0
        failed_owner_auths = sum(
            1 for row in audit_rows
            if row["id"] > ack_id and row["event"] == "owner_auth" and row["detail"] == "failure"
        )
        if failed_owner_auths:
            alerts.append({
                "level": "critical",
                "message": f"{failed_owner_auths} failed owner authentication attempt(s) since last acknowledge",
                "timestamp": time.time(),
            })

        return {
            "status": "locked" if security_locked() else "protected",
            "bind_host": config.HOST,
            "loopback_only": config.HOST in ("127.0.0.1", "::1", "localhost"),
            "hostname": telemetry["hostname"],
            "request_count": request_count,
            "total_requests": self._total_requests,
            "error_count": error_count,
            "total_errors": self._total_errors,
            "disk_free_bytes": telemetry["disk_free_bytes"],
            "telemetry": telemetry,
            "failed_owner_auths": failed_owner_auths,
            "recent_requests": recent_paths,
            "alerts": alerts[-20:],
            "audit": audit_rows[:25],
        }
