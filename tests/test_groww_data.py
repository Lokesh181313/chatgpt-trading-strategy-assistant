import unittest
from groww_data import normalize_groww_historical_payload

class GrowwHistoricalDataTests(unittest.TestCase):
    def test_normalizes_epoch_second_candles_and_oi(self):
        result = normalize_groww_historical_payload({
            "candles": [[1796960700, 25000, 25010, 24990, 25005, 12345, 456789]]
        }, "5minute", "2026-12-11T10:00:00+05:30")
        self.assertEqual(result["candle_count"], 1)
        self.assertEqual(result["candles"][0]["open_interest"], 456789.0)
        self.assertEqual(result["candles"][0]["volume"], 12345)
        self.assertFalse(result["trade_decision_allowed"])

    def test_normalizes_iso_timestamp(self):
        result = normalize_groww_historical_payload({
            "candles": [["2026-12-11T09:15:00", 100, 102, 99, 101, 500]]
        }, "5minute", "2026-12-11T09:20:00+05:30")
        self.assertTrue(result["valid"])
        self.assertEqual(result["candles"][0]["time"], "2026-12-11T09:15:00")

    def test_flags_stale_candles(self):
        result = normalize_groww_historical_payload({
            "candles": [["2026-12-11T09:15:00", 100, 102, 99, 101, 500]]
        }, "5minute", "2026-12-11T10:00:00+05:30")
        self.assertIn("STALE_DATA", [item["code"] for item in result["warnings"]])

    def test_rejects_malformed_rows_and_unsupported_intervals(self):
        malformed = normalize_groww_historical_payload({"candles": [[1, 2]]}, "5minute", "2026-12-11T10:00:00+05:30")
        self.assertFalse(malformed["valid"])
        self.assertEqual(malformed["errors"][0]["code"], "INVALID_CANDLE_ROW")
        unsupported = normalize_groww_historical_payload({"candles": []}, "2minute", "2026-12-11T10:00:00+05:30")
        self.assertEqual(unsupported["errors"][0]["code"], "UNSUPPORTED_INTERVAL")

    def test_rejects_epoch_milliseconds_instead_of_misreading(self):
        result = normalize_groww_historical_payload({
            "candles": [[1796960700000, 100, 102, 99, 101, 500]]
        }, "5minute", "2026-12-11T10:00:00+05:30")
        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"][0]["code"], "INVALID_CANDLE_ROW")

if __name__ == "__main__":
    unittest.main()