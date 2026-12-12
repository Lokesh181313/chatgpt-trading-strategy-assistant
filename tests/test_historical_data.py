import unittest

from historical_data import HistoricalDataError, normalize_historical_payload


class HistoricalDataNormalizationTests(unittest.TestCase):
    def test_fyers_epoch_candles_normalize_to_utc_iso(self):
        result = normalize_historical_payload("fyers", {
            "s": "ok", "candles": [[1760000000, 10, 12, 9, 11, 100]]
        })
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["time"].endswith("+00:00"))
        self.assertEqual(result[0]["close"], 11.0)

    def test_groww_local_timestamp_is_interpreted_as_india_time(self):
        result = normalize_historical_payload("groww", {
            "candles": [["2026-12-12T09:15:00", 10, 12, 9, 11, 100]]
        })
        self.assertEqual(result[0]["time"], "2026-12-12T03:45:00+00:00")

    def test_duplicate_timestamps_are_deduplicated(self):
        result = normalize_historical_payload("fyers", {
            "s": "ok", "candles": [
                [1760000000, 10, 12, 9, 11, 100],
                [1760000000, 11, 13, 10, 12, 200],
            ]
        })
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["close"], 12.0)

    def test_rejects_malformed_candle(self):
        with self.assertRaises(HistoricalDataError):
            normalize_historical_payload("fyers", {"s": "ok", "candles": [[1, 2]]})


if __name__ == "__main__":
    unittest.main()
