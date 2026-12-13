import os
import tempfile
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet

from device_registry import DeviceTokenRegistry
from private_fcm_dispatcher import PrivateFCMDispatcher
from private_notification_delivery import PrivateNotificationStore


class FakeCredentials:
    token = "fake-oauth-access-token"

    def refresh(self):
        return None


class FakeResponse:
    def raise_for_status(self):
        return None


VERIFIED_EVIDENCE = {"data_quality": {
    "quality_status": "VERIFIED", "signal_eligible": True,
    "entitlement_verified": True, "timestamps_valid": True,
    "completed_candles": True, "gaps_valid": True,
    "ohlcv_valid": True, "range_valid": True,
}}


class PrivateFCMDispatcherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.devices = DeviceTokenRegistry(
            os.path.join(self.temp.name, "devices.sqlite3"), Fernet.generate_key().decode()
        )
        self.store = PrivateNotificationStore(os.path.join(self.temp.name, "private.sqlite3"))

    def tearDown(self):
        self.temp.cleanup()

    def test_unverified_alert_is_blocked_before_device_lookup_or_send(self):
        class Alerts:
            def get_alert_by_fingerprint(self, fingerprint):
                return {"fingerprint": fingerprint, "symbol": "RELIANCE",
                        "signal": "BUY_WATCH", "severity": "HIGH", "score": 85.0,
                        "evidence": {}}
        class Devices:
            def get_tokens_for_user(self, user_id):
                raise AssertionError("device lookup must not happen for unverified alert")
        dispatcher = PrivateFCMDispatcher(
            Alerts(), Devices(), http_post=lambda *args, **kwargs: self.fail("must not send"),
            credentials_factory=lambda _: FakeCredentials(),
            service_account_json='{"project_id":"demo-project","client_email":"x","private_key":"y"}',
            project_id="demo-project",
        )
        with self.assertRaisesRegex(ValueError, "quality is not verified"):
            dispatcher.dispatch({"id": 1, "user_id": "user-A",
                                 "alert_fingerprint": "bad"}, self.store)

    def test_private_queue_rejects_unverified_alert(self):
        self.store.update_preferences("user-A", True, "HIGH", ["RELIANCE"])
        result = self.store.enqueue_alerts([{
            "fingerprint": "unverified-1", "symbol": "RELIANCE",
            "severity": "HIGH", "data_quality": {"quality_status": "UNVERIFIED"},
        }])
        self.assertEqual(result["queued"], 0)
        self.assertEqual(result["quality_suppressed"], 1)
        self.assertEqual(self.store.due(), [])

    def test_rejects_service_account_from_different_project(self):
        class Alerts:
            def get_alert_by_fingerprint(self, fingerprint):
                return None

        dispatcher = PrivateFCMDispatcher(
            Alerts(), self.devices,
            service_account_json='{"project_id":"wrong-project"}',
            project_id="expected-project",
        )
        with self.assertRaises(RuntimeError):
            dispatcher._credentials()

    def test_sends_only_to_tokens_owned_by_subscribed_user(self):
        self.devices.register("user-A", "android-device-1", "android", "A" * 80)
        self.devices.register("user-B", "android-device-2", "android", "B" * 80)
        alert = {
            "fingerprint": "fingerprint-1", "symbol": "RELIANCE",
            "signal": "BUY_WATCH", "severity": "HIGH", "score": 85.0,
            "evidence": VERIFIED_EVIDENCE,
        }

        class Alerts:
            def get_alert_by_fingerprint(self, fingerprint):
                return alert if fingerprint == "fingerprint-1" else None

        sent = []

        def post(url, headers, json, timeout):
            sent.append(json["message"]["token"])
            return FakeResponse()

        dispatcher = PrivateFCMDispatcher(
            Alerts(), self.devices, http_post=post,
            credentials_factory=lambda _: FakeCredentials(),
            service_account_json='{"project_id":"demo-project","client_email":"x","private_key":"y"}',
            project_id="demo-project",
        )
        self.store.update_preferences("user-A", True, "HIGH", ["RELIANCE"])
        self.store.enqueue_alerts([alert])
        row = self.store.due()[0]
        result = dispatcher.dispatch(row, self.store)
        self.assertEqual(result["status"], "SENT")
        self.assertEqual(sent, ["A" * 80])
        self.assertNotIn("B" * 80, sent)

    def test_already_sent_device_is_not_resent_on_partial_retry(self):
        self.devices.register("user-A", "android-device-1", "android", "A" * 80)
        self.devices.register("user-A", "android-device-2", "android", "B" * 80)
        alert = {
            "fingerprint": "fingerprint-2", "symbol": "TCS",
            "signal": "SELL_WATCH", "severity": "MEDIUM", "score": 70.0,
            "evidence": VERIFIED_EVIDENCE,
        }

        class Alerts:
            def get_alert_by_fingerprint(self, fingerprint):
                return alert

        self.store.update_preferences("user-A", True, "MEDIUM", ["TCS"])
        self.store.enqueue_alerts([alert])
        row = self.store.due()[0]
        self.store.mark_device(row["id"], "android-device-1", "SENT")
        sent = []

        def post(url, headers, json, timeout):
            sent.append(json["message"]["token"])
            return FakeResponse()

        dispatcher = PrivateFCMDispatcher(
            Alerts(), self.devices, http_post=post,
            credentials_factory=lambda _: FakeCredentials(),
            service_account_json='{"project_id":"demo-project","client_email":"x","private_key":"y"}',
            project_id="demo-project",
        )
        result = dispatcher.dispatch(row, self.store)
        self.assertEqual(result["status"], "SENT")
        self.assertEqual(sent, ["B" * 80])


if __name__ == "__main__":
    unittest.main()
