import ipaddress, socket
from .database import audit

def check_target(target):
    """Safe starter: only validates a local/private IP; performs no port scan."""
    ip = ipaddress.ip_address(target)
    if not (ip.is_private or ip.is_loopback):
        raise PermissionError("Starter build only accepts private or loopback IP addresses.")
    audit("security_target_validated", str(ip))
    return {"target": str(ip), "scope": "private/loopback only",
            "result": "Target validated. No scan was performed."}

def local_diagnostics():
    host = socket.gethostname()
    return {"hostname": host, "network_scan": "not run",
            "note": "No external systems are contacted by this diagnostic."}
