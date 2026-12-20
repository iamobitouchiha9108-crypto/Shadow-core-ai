import unittest

from shadow_core.database import initialize
from shadow_core.defense import RealtimeDefenseMonitor
from shadow_core.owner import set_security_lock, security_locked
from shadow_core.security import check_target


class DefenseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize()

    def test_monitor_records_errors(self):
        monitor = RealtimeDefenseMonitor()
        monitor.record_request("GET", "/api/defence/status", 200)
        monitor.record_request("POST", "/approve", 400)
        snapshot = monitor.snapshot()
        self.assertGreaterEqual(snapshot["request_count"], 2)
        self.assertGreaterEqual(snapshot["error_count"], 1)
        self.assertTrue(snapshot["alerts"])

    def test_security_lock_round_trip(self):
        set_security_lock(True)
        self.assertTrue(security_locked())
        set_security_lock(False)
        self.assertFalse(security_locked())

    def test_target_validation_remains_local_only(self):
        self.assertEqual(check_target("127.0.0.1")["scope"], "private/loopback only")
        with self.assertRaises(PermissionError):
            check_target("8.8.8.8")


if __name__ == "__main__":
    unittest.main()
