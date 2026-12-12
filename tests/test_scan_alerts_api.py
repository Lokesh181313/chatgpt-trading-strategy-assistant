import os
import tempfile
import unittest
from unittest.mock import patch

import app as api
from scan_alerts import ScanAlertStore


class ScanAlertsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = ScanAlertStore(os.path.join(self.temp.name, "alerts.sqlite3"))
        self.store.record_scan_results("fyers", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 80, "as_of": "bar-1"}
        ])

    def tearDown(self):
        self.temp.cleanup()

    def test_returns_persistent_review_alerts(self):
        with patch.object(api, "scan_alert_store", self.store):
            response = api.get_scan_alerts(limit=10, provider="fyers", severity="HIGH")
        self.assertEqual(len(response["alerts"]), 1)
        self.assertEqual(response["alerts"][0]["symbol"], "ABC")
        self.assertEqual(response["notification_delivery"], "NOT_CONFIGURED")

    def test_invalid_limit_returns_http_400(self):
        from fastapi import HTTPException
        with patch.object(api, "scan_alert_store", self.store):
            with self.assertRaises(HTTPException) as raised:
                api.get_scan_alerts(limit=0)
        self.assertEqual(raised.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
