import os
import tempfile
import unittest

from notification_delivery import NotificationDeliveryStore


VERIFIED_QUALITY = {"quality_status": "VERIFIED", "signal_eligible": True,
    "entitlement_verified": True, "timestamps_valid": True,
    "completed_candles": True, "gaps_valid": True,
    "ohlcv_valid": True, "range_valid": True}


class NotificationDeliveryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = NotificationDeliveryStore(os.path.join(self.temp.name, "notifications.sqlite3"))

    def tearDown(self):
        self.temp.cleanup()

    def test_defaults_disabled_and_does_not_queue(self):
        self.assertFalse(self.store.preferences()["enabled"])
        result = self.store.enqueue([{"fingerprint": "a", "severity": "HIGH", "data_quality": VERIFIED_QUALITY}])
        self.assertEqual(result["queued"], 0)

    def test_preferences_filter_severity_and_enqueue_deduplicated_channels(self):
        self.store.update_preferences(True, "HIGH", ["email", "email", "push"])
        alerts = [
            {"fingerprint": "medium", "severity": "MEDIUM", "data_quality": VERIFIED_QUALITY},
            {"fingerprint": "high", "severity": "HIGH", "data_quality": VERIFIED_QUALITY},
        ]
        first = self.store.enqueue(alerts)
        self.assertEqual(first["queued"], 2)
        second = self.store.enqueue(alerts)
        self.assertEqual(second["queued"], 0)
        self.assertEqual(second["duplicates_suppressed"], 2)

    def test_enqueue_rejects_missing_or_unverified_quality(self):
        self.store.update_preferences(True, "MEDIUM", ["push"])
        result = self.store.enqueue([
            {"fingerprint": "missing", "severity": "HIGH"},
            {"fingerprint": "false", "severity": "HIGH",
             "data_quality": {**VERIFIED_QUALITY, "entitlement_verified": False}},
        ])
        self.assertEqual(result["queued"], 0)
        self.assertEqual(result["quality_suppressed"], 2)
        self.assertEqual(self.store.status()["outbox_counts"], {})

    def test_invalid_channel_rejected(self):
        with self.assertRaises(ValueError):
            self.store.update_preferences(True, "HIGH", ["sms"])

    def test_dispatch_success_only_marks_sent_after_dispatcher_returns(self):
        self.store.update_preferences(True, "MEDIUM", ["email"])
        self.store.enqueue([{"fingerprint": "ok", "severity": "HIGH", "data_quality": VERIFIED_QUALITY}])
        result = self.store.dispatch_due({"email": lambda payload: None})
        self.assertEqual(result["sent"], 1)
        self.assertEqual(self.store.status()["outbox_counts"]["SENT"], 1)

    def test_dispatch_failure_uses_bounded_exponential_retry(self):
        self.store.update_preferences(True, "MEDIUM", ["webhook"])
        self.store.enqueue([{"fingerprint": "retry", "severity": "MEDIUM", "data_quality": VERIFIED_QUALITY}])
        def fail(_):
            raise TimeoutError("private endpoint details")
        first = self.store.dispatch_due({"webhook": fail}, max_attempts=2, base_backoff_seconds=0)
        self.assertEqual(first["retry_wait"], 1)
        self.assertEqual(self.store.status()["outbox_counts"]["RETRY_WAIT"], 1)
        second = self.store.dispatch_due({"webhook": fail}, max_attempts=2, base_backoff_seconds=0)
        self.assertEqual(second["failed"], 1)
        self.assertEqual(self.store.status()["outbox_counts"]["FAILED"], 1)

    def test_missing_dispatcher_never_claims_sent(self):
        self.store.update_preferences(True, "MEDIUM", ["push"])
        self.store.enqueue([{"fingerprint": "none", "severity": "MEDIUM", "data_quality": VERIFIED_QUALITY}])
        result = self.store.dispatch_due({})
        self.assertEqual(result["not_configured"], 1)
        self.assertEqual(self.store.status()["outbox_counts"]["NOT_CONFIGURED"], 1)
        retried = self.store.dispatch_due({"push": lambda payload: None})
        self.assertEqual(retried["sent"], 1)
        self.assertEqual(self.store.status()["outbox_counts"]["SENT"], 1)

    def test_invalid_retry_configuration_rejected(self):
        with self.assertRaises(ValueError):
            self.store.dispatch_due(max_attempts=0)


if __name__ == "__main__":
    unittest.main()
