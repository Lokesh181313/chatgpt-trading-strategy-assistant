import tempfile
import unittest
from pathlib import Path

from candle_store import read_candle_dataset, store_candles


class CandleStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "research.sqlite3")
        self.rows = [
            {"time": "2026-12-10T09:15:00+05:30", "open": 100, "high": 102, "low": 99, "close": 101, "volume": 500},
            {"time": "2026-12-10T09:20:00+05:30", "open": 101, "high": 103, "low": 100, "close": 102, "volume": 600},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_read_manifest_and_idempotency(self):
        first = store_candles(self.db, "Groww", "NIFTY", "M5", self.rows)
        second = store_candles(self.db, "groww", "nifty", "M5", self.rows)
        self.assertEqual(first["inserted_count"], 2)
        self.assertEqual(second["inserted_count"], 0)
        self.assertEqual(second["unchanged_count"], 2)
        dataset = read_candle_dataset(self.db, "groww", "nifty", "M5",
            "2026-12-10T00:00:00+00:00", "2026-12-11T00:00:00+00:00")
        self.assertEqual(dataset["candle_count"], 2)
        self.assertEqual(dataset["dataset_integrity"], "HASH_VERIFIED")
        self.assertEqual(dataset["source_timestamp_status"], ["NO_DATA"])
        self.assertFalse(dataset["trade_decision_allowed"])
        self.assertEqual(len(dataset["manifest_sha256"]), 64)

    def test_conflicting_duplicate_is_rejected(self):
        store_candles(self.db, "groww", "nifty", "M5", self.rows)
        changed = [{**self.rows[0], "close": 101.5}]
        with self.assertRaisesRegex(ValueError, "Conflicting candle"):
            store_candles(self.db, "groww", "nifty", "M5", changed)

    def test_source_timestamp_is_never_assumed_verified(self):
        result = store_candles(self.db, "groww", "nifty", "M5", self.rows,
            source_timestamp="2026-12-10T09:25:00+05:30")
        self.assertEqual(result["source_timestamp_status"], "PROVIDER_TIMESTAMP_SUPPLIED_UNVERIFIED")
        with self.assertRaisesRegex(ValueError, "required"):
            store_candles(self.db, "groww", "nifty", "M5", self.rows,
                source_timestamp_verified=True)

    def test_bad_rows_and_ranges_rejected(self):
        with self.assertRaisesRegex(ValueError, "chronological"):
            store_candles(self.db, "groww", "nifty", "M5", list(reversed(self.rows)))
        with self.assertRaisesRegex(ValueError, "high"):
            store_candles(self.db, "groww", "nifty", "M5", [{**self.rows[0], "high": 1}])
        with self.assertRaisesRegex(ValueError, "timezone"):
            store_candles(self.db, "groww", "nifty", "M5", [{**self.rows[0], "time": "2026-12-10T09:15:00"}])
        with self.assertRaisesRegex(ValueError, "after"):
            read_candle_dataset(self.db, "groww", "nifty", "M5",
                "2026-12-11T00:00:00+00:00", "2026-12-10T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
