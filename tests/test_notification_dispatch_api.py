import os
import tempfile
import unittest
from unittest.mock import patch

import app as api
from notification_delivery import NotificationDeliveryStore
from scan_alerts import ScanAlertStore


class NotificationDispatchApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.notifications = NotificationDeliveryStore(os.path.join(self.temp.name, "notifications.sqlite3"))
        self.alerts = ScanAlertStore(os.path.join(self.temp.name, "alerts.sqlite3"))

    def tearDown(self):
        self.temp.cleanup()

    def test_dispatch_requires_settings_secret(self):
        from fastapi import HTTPException
        with patch.object(api, "notification_delivery_store", self.notifications), patch.object(api, "scan_alert_store", self.alerts), patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                api.dispatch_scanner_notifications()
        self.assertEqual(raised.exception.status_code, 503)

    def test_dispatch_rejects_wrong_secret(self):
        from fastapi import HTTPException
        with patch.object(api, "notification_delivery_store", self.notifications), patch.object(api, "scan_alert_store", self.alerts), patch.dict(os.environ, {"NOTIFICATION_SETTINGS_KEY": "correct"}):
            with self.assertRaises(HTTPException) as raised:
                api.dispatch_scanner_notifications(x_notification_settings_key="wrong")
        self.assertEqual(raised.exception.status_code, 401)

    def test_dispatch_is_manual_and_reports_missing_provider(self):
        self.notifications.update_preferences(True, "MEDIUM", ["push"])
        self.alerts.record_scan_results("fyers", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 80, "as_of": "bar-1"}
        ])
        # Queue the just-created alert as the scanner would.
        created = self.alerts.list_alerts()[0]
        self.notifications.enqueue([{"fingerprint": created["fingerprint"], "severity": "HIGH"}])
        with patch.object(api, "notification_delivery_store", self.notifications), patch.object(api, "scan_alert_store", self.alerts), patch.object(api.FCMTopicDispatcher, "configured", return_value=False), patch.dict(os.environ, {"NOTIFICATION_SETTINGS_KEY": "correct"}):
            response = api.dispatch_scanner_notifications(x_notification_settings_key="correct")
        self.assertFalse(response["automatic_delivery"])
        self.assertEqual(response["delivery"]["not_configured"], 1)


if __name__ == "__main__":
    unittest.main()
