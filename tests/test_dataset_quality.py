import unittest

from dataset_quality import inspect_candle_dataset


class DatasetQualityTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"time": "2026-12-10T09:15:00+05:30", "open": 100, "high": 102, "low": 99, "close": 101, "volume": 10},
            {"time": "2026-12-10T09:20:00+05:30", "open": 101, "high": 103, "low": 100, "close": 102, "volume": 20},
            {"time": "2026-12-10T09:25:00+05:30", "open": 102, "high": 104, "low": 101, "close": 103, "volume": 30},
        ]

    def test_clean_dataset_without_calendar_does_not_guess_gaps(self):
        result = inspect_candle_dataset(self.rows, "M5")
        self.assertEqual(result["status"], "DATASET_QUALITY_VALID")
        self.assertIsNone(result["missing_expected_timestamps"])
        self.assertIn("NO_EXCHANGE_CALENDAR_ASSUMED", result["missing_bar_check"])
        self.assertFalse(result["trade_decision_allowed"])

    def test_explicit_expected_timestamps_detect_missing_bar(self):
        expected = [row["time"] for row in self.rows] + ["2026-12-10T09:30:00+05:30"]
        result = inspect_candle_dataset(self.rows, "M5", expected)
        self.assertEqual(result["status"], "DATASET_QUALITY_BLOCKED")
        self.assertEqual(len(result["missing_expected_timestamps"]), 1)

    def test_duplicate_and_out_of_order_timestamps_block(self):
        rows = [self.rows[1], self.rows[0], self.rows[0]]
        result = inspect_candle_dataset(rows, "M5")
        self.assertEqual(len(result["duplicate_timestamps"]), 1)
        self.assertEqual(result["out_of_order_pairs"], 1)
        self.assertEqual(result["status"], "DATASET_QUALITY_BLOCKED")

    def test_invalid_ohlcv_and_timezone_are_reported(self):
        rows = [self.rows[0], {**self.rows[1], "high": 1}, {**self.rows[2], "time": "2026-12-10T09:25:00"}]
        result = inspect_candle_dataset(rows, "M5")
        self.assertEqual(len(result["invalid_rows"]), 2)
        self.assertEqual(result["status"], "DATASET_QUALITY_BLOCKED")

    def test_flat_and_zero_volume_bars_are_flags_not_auto_invalid(self):
        row = {"time": "2026-12-10T09:15:00+05:30", "open": 100, "high": 100, "low": 100, "close": 100, "volume": 0}
        result = inspect_candle_dataset([row], "M1")
        self.assertEqual(result["flat_bar_count"], 1)
        self.assertEqual(result["zero_volume_bar_count"], 1)
        self.assertEqual(result["status"], "DATASET_QUALITY_VALID")

    def test_invalid_expected_timestamp_sequence_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            inspect_candle_dataset(self.rows, "M5", [self.rows[0]["time"], self.rows[0]["time"]])


if __name__ == "__main__":
    unittest.main()
