import shutil
import socket
import threading
import time
from collections import deque

from .config import HOST
from .database import recent_audit
from .owner import security_locked


class RealtimeDefenseMonitor:
    """Tracks local HTTP activity and exposes defensive health alerts."""

    def __init__(self, window_seconds=300, max_events=200):
        self.window_seconds = window_seconds
        self.max_events = max_events
        self._lock = threading.Lock()
        self._requests = deque()
        self._alerts = deque(maxlen=max_events)

    def record_request(self, method, path, status):
        now = time.monotonic()
        with self._lock:
            self._requests.append((now, method, path, status))
            cutoff = now - self.window_seconds
            while self._requests and self._requests[0][0] < cutoff:
                self._requests.popleft()
            if status >= 400:
                self._alerts.append({
                    "level": "warning",
                    "message": f"{method} {path} returned HTTP {status}",
                    "timestamp": time.time(),
                })

    def snapshot(self):
        disk = shutil.disk_usage(".")
        now = time.monotonic()
        with self._lock:
            cutoff = now - self.window_seconds
            while self._requests and self._requests[0][0] < cutoff:
                self._requests.popleft()
            request_count = len(self._requests)
            error_count = sum(1 for item in self._requests if item[3] >= 400)
            alerts = list(self._alerts)

        audit_rows = recent_audit(100)
        failed_owner_auths = sum(
            1 for row in audit_rows
            if row["event"] == "owner_auth" and row["detail"] == "failure"
        )
        if failed_owner_auths:
            alerts.append({
                "level": "critical",
                "message": f"{failed_owner_auths} failed owner authentication attempt(s)",
                "timestamp": time.time(),
            })

        return {
            "status": "protected" if not security_locked() else "locked",
            "bind_host": HOST,
            "loopback_only": HOST in ("127.0.0.1", "::1"),
            "hostname": socket.gethostname(),
            "request_count": request_count,
            "error_count": error_count,
            "disk_free_bytes": disk.free,
            "failed_owner_auths": failed_owner_auths,
            "alerts": alerts[-20:],
            "audit": audit_rows[:20],
        }
