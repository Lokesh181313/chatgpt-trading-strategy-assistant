import os
import tempfile
import unittest

from scan_alerts import ScanAlertStore


class ScanAlertStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "alerts.sqlite3")
        self.store = ScanAlertStore(self.path, retention_limit=3)
        self.verified_quality = {
            "quality_status": "VERIFIED", "signal_eligible": True,
            "entitlement_verified": True, "timestamps_valid": True,
            "completed_candles": True, "gaps_valid": True,
            "ohlcv_valid": True, "range_valid": True,
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_creates_medium_and_high_review_alerts(self):
        result = self.store.record_scan_results("FYERS", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 60, "as_of": "2026-12-12T10:00:00Z", "data_quality": self.verified_quality},
            {"symbol": "XYZ", "signal": "SELL_WATCH", "score": 85, "as_of": "2026-12-12T10:00:00Z", "evidence": {"breakdown": True}, "data_quality": self.verified_quality},
            {"symbol": "NONE", "signal": "NO_TRADE", "score": 100},
        ])
        self.assertEqual(result["created"], 2)
        alerts = self.store.list_alerts()
        self.assertEqual({a["severity"] for a in alerts}, {"MEDIUM", "HIGH"})
        self.assertTrue(all(a["status"] == "REVIEW_REQUIRED" for a in alerts))
        self.assertTrue(all(a["data_freshness"] == "HISTORICAL" for a in alerts))

    def test_rejects_alert_without_verified_quality_evidence(self):
        result = self.store.record_scan_results("fyers", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 95, "as_of": "bar-1"}
        ])
        self.assertEqual(result["created"], 0)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(self.store.list_alerts(), [])

    def test_rejects_quality_claim_missing_entitlement(self):
        quality = dict(self.verified_quality)
        quality["entitlement_verified"] = False
        result = self.store.record_scan_results("fyers", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 95,
             "as_of": "bar-1", "data_quality": quality}
        ])
        self.assertEqual(result["created"], 0)
        self.assertEqual(result["skipped"], 1)

    def test_duplicate_scan_event_is_suppressed_across_calls(self):
        candidate = [{"symbol": "ABC", "signal": "BUY_WATCH", "score": 80, "as_of": "bar-1", "data_quality": self.verified_quality}]
        self.assertEqual(self.store.record_scan_results("groww", candidate)["created"], 1)
        second = self.store.record_scan_results("groww", candidate)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["duplicates_suppressed"], 1)

    def test_new_completed_bar_creates_distinct_event(self):
        for as_of in ["bar-1", "bar-2"]:
            self.store.record_scan_results("groww", [
                {"symbol": "ABC", "signal": "BUY_WATCH", "score": 80, "as_of": as_of, "data_quality": self.verified_quality}
            ])
        self.assertEqual(len(self.store.list_alerts()), 2)

    def test_retention_is_bounded(self):
        for i in range(5):
            self.store.record_scan_results("fyers", [
                {"symbol": f"S{i}", "signal": "BUY_WATCH", "score": 70, "as_of": str(i), "data_quality": self.verified_quality}
            ])
        self.assertEqual(len(self.store.list_alerts()), 3)

    def test_filtering_and_invalid_limit(self):
        self.store.record_scan_results("fyers", [
            {"symbol": "ABC", "signal": "BUY_WATCH", "score": 80, "as_of": "1", "data_quality": self.verified_quality}
        ])
        self.assertEqual(len(self.store.list_alerts(provider="groww")), 0)
        with self.assertRaises(ValueError):
            self.store.list_alerts(limit=0)


if __name__ == "__main__":
    unittest.main()
