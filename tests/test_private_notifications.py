import os
import tempfile
import unittest

from cryptography.fernet import Fernet

from device_registry import DeviceTokenRegistry
from private_notification_delivery import PrivateNotificationStore


class PrivateNotificationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = PrivateNotificationStore(os.path.join(self.temp.name, "private.sqlite3"))
        self.devices = DeviceTokenRegistry(
            os.path.join(self.temp.name, "devices.sqlite3"), Fernet.generate_key().decode()
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_preferences_are_isolated_by_user(self):
        self.store.update_preferences("user-a", True, "HIGH", ["RELIANCE"])
        self.assertEqual(self.store.preferences("user-b")["symbols"], [])
        self.assertFalse(self.store.preferences("user-b")["enabled"])

    def test_only_matching_user_watchlist_and_severity_is_queued(self):
        self.store.update_preferences("user-a", True, "HIGH", ["RELIANCE"])
        self.store.update_preferences("user-b", True, "MEDIUM", ["TCS"])
        alerts = [
            {"fingerprint": "f1", "symbol": "RELIANCE", "severity": "HIGH"},
            {"fingerprint": "f2", "symbol": "TCS", "severity": "MEDIUM"},
            {"fingerprint": "f3", "symbol": "INFY", "severity": "HIGH"},
        ]
        result = self.store.enqueue_alerts(alerts)
        self.assertEqual(result["queued"], 2)
        rows = self.store.due()
        self.assertEqual({(r["user_id"], r["alert_fingerprint"]) for r in rows},
                         {("user-a", "f1"), ("user-b", "f2")})

    def test_duplicate_alerts_are_idempotent_per_user(self):
        self.store.update_preferences("user-a", True, "MEDIUM", ["RELIANCE"])
        alert = [{"fingerprint": "f1", "symbol": "RELIANCE", "severity": "HIGH"}]
        self.assertEqual(self.store.enqueue_alerts(alert)["queued"], 1)
        self.assertEqual(self.store.enqueue_alerts(alert)["queued"], 0)

    def test_outbox_claim_is_atomic_and_leased(self):
        self.store.update_preferences("user-a", True, "HIGH", ["RELIANCE"])
        self.store.enqueue_alerts([
            {"fingerprint": "claim-1", "symbol": "RELIANCE", "severity": "HIGH"}
        ])
        first = self.store.claim_due()
        second = self.store.claim_due()
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])
        self.assertEqual(first[0]["status"], "SENDING")

    def test_private_devices_and_delivery_tracking(self):
        self.devices.register("user-a", "android-device-1", "android", "a" * 80)
        self.devices.register("user-b", "android-device-2", "android", "b" * 80)
        self.assertEqual(len(self.devices.get_tokens_for_user("user-a")), 1)
        self.assertEqual(self.devices.get_tokens_for_user("user-a")[0]["token"], "a" * 80)
        self.store.update_preferences("user-a", True, "HIGH", ["RELIANCE"])
        self.store.enqueue_alerts([{"fingerprint": "f1", "symbol": "RELIANCE", "severity": "HIGH"}])
        row = self.store.due()[0]
        self.store.mark_device(row["id"], "android-device-1", "SENT")
        self.assertEqual(self.store.device_delivery(row["id"], "android-device-1")["status"], "SENT")


if __name__ == "__main__":
    unittest.main()
