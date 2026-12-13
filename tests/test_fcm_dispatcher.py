import unittest
from unittest.mock import Mock

from fcm_dispatcher import FCMConfigurationError, FCMTopicDispatcher


class FakeCredentials:
    token = "test-access-token"

    def refresh(self):
        return None


VERIFIED_EVIDENCE = {"data_quality": {
    "quality_status": "VERIFIED", "signal_eligible": True,
    "entitlement_verified": True, "timestamps_valid": True,
    "completed_candles": True, "gaps_valid": True,
    "ohlcv_valid": True, "range_valid": True,
}}


class FakeAlertStore:
    def get_alert_by_fingerprint(self, fingerprint):
        if fingerprint != "known":
            return None
        return {
            "fingerprint": "known", "symbol": "RELIANCE",
            "signal": "BUY_WATCH", "severity": "HIGH", "score": 84,
            "evidence": VERIFIED_EVIDENCE,
        }


class FCMDispatcherTests(unittest.TestCase):  # topic broadcasts require an explicit operator acknowledgement
    def test_not_configured_is_disabled(self):
        self.assertFalse(FCMTopicDispatcher.configured("", "", ""))
        dispatcher = FCMTopicDispatcher(FakeAlertStore(), "", "", "")
        with self.assertRaises(FCMConfigurationError):
            dispatcher({"alert_fingerprint": "known"})

    def test_valid_topic_requires_explicit_broadcast_acknowledgement(self):
        self.assertFalse(
            FCMTopicDispatcher.configured('{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}', "project-123", "market-alerts", False)
        )
        self.assertTrue(
            FCMTopicDispatcher.configured('{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}', "project-123", "market-alerts", True)
        )

    def test_rejects_invalid_topic(self):
        self.assertFalse(FCMTopicDispatcher.configured("{}", "project", "bad topic"))

    def test_sends_historical_review_alert_to_configured_topic(self):
        post = Mock()
        response = Mock()
        post.return_value = response
        dispatcher = FCMTopicDispatcher(
            FakeAlertStore(), '{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}', "project-123", "market-alerts", broadcast_ack=True,
            credentials_factory=lambda info: FakeCredentials(),
            http_post=post,
        )
        dispatcher({"alert_fingerprint": "known"})
        response.raise_for_status.assert_called_once()
        args, kwargs = post.call_args
        self.assertIn("/projects/project-123/messages:send", args[0])
        self.assertEqual(kwargs["json"]["message"]["topic"], "market-alerts")
        self.assertEqual(kwargs["json"]["message"]["data"]["data_freshness"], "HISTORICAL")
        self.assertIn("Manual review required", kwargs["json"]["message"]["notification"]["body"])
        self.assertEqual(kwargs["timeout"], 10)

    def test_unverified_alert_is_blocked_before_fcm_send(self):
        post = Mock()
        class UnverifiedAlerts:
            def get_alert_by_fingerprint(self, fingerprint):
                return {"fingerprint": "known", "symbol": "RELIANCE",
                        "signal": "BUY_WATCH", "severity": "HIGH", "score": 84,
                        "evidence": {}}
        dispatcher = FCMTopicDispatcher(
            UnverifiedAlerts(),
            '{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}',
            "project-123", "market-alerts", broadcast_ack=True,
            credentials_factory=lambda info: FakeCredentials(), http_post=post,
        )
        with self.assertRaisesRegex(ValueError, "quality is not verified"):
            dispatcher({"alert_fingerprint": "known"})
        post.assert_not_called()

    def test_missing_alert_fails_without_sending(self):
        post = Mock()
        dispatcher = FCMTopicDispatcher(
            FakeAlertStore(), '{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}', "project-123", "market-alerts", broadcast_ack=True,
            credentials_factory=lambda info: FakeCredentials(), http_post=post,
        )
        with self.assertRaises(ValueError):
            dispatcher({"alert_fingerprint": "missing"})
        post.assert_not_called()

    def test_http_error_propagates_for_outbox_retry(self):
        post = Mock()
        response = Mock()
        response.raise_for_status.side_effect = TimeoutError()
        post.return_value = response
        dispatcher = FCMTopicDispatcher(
            FakeAlertStore(), '{"type":"service_account","client_email":"svc@example.invalid","private_key":"test-private-key"}', "project-123", "market-alerts", broadcast_ack=True,
            credentials_factory=lambda info: FakeCredentials(), http_post=post,
        )
        with self.assertRaises(TimeoutError):
            dispatcher({"alert_fingerprint": "known"})


if __name__ == "__main__":
    unittest.main()
