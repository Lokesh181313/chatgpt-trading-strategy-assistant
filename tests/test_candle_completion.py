import unittest
from candle_completion import assess_candle_completion, interval_duration


class CandleCompletionTests(unittest.TestCase):
    def test_recognizes_minute_interval(self):
        self.assertEqual(interval_duration("5minute").total_seconds(), 300)

    def test_accepts_candle_ended_before_request_boundary(self):
        result = assess_candle_completion(
            candles=[{"time": "2026-12-11T09:15:00+05:30"}],
            interval="5minute", requested_end="2026-12-11T09:20:00+05:30",
            checked_at="2026-12-13T10:00:00+05:30",
        )
        self.assertTrue(result["verified"])
        self.assertTrue(result["completed"])

    def test_rejects_candle_starting_at_request_end(self):
        result = assess_candle_completion(
            candles=[{"time": "2026-12-11T15:30:00+05:30"}],
            interval="5minute", requested_end="2026-12-11T15:30:00+05:30",
            checked_at="2026-12-13T10:00:00+05:30",
        )
        self.assertTrue(result["verified"])
        self.assertFalse(result["completed"])
        self.assertEqual(result["reason"], "candle_extends_beyond_requested_end")

    def test_rejects_still_forming_candle(self):
        result = assess_candle_completion(
            candles=[{"time": "2026-12-13T09:15:00+05:30"}],
            interval="5minute", requested_end="2026-12-13T09:20:00+05:30",
            checked_at="2026-12-13T09:18:00+05:30",
        )
        self.assertFalse(result["completed"])
        self.assertEqual(result["reason"], "candle_still_forming")

    def test_unknown_interval_fails_closed(self):
        result = assess_candle_completion(
            candles=[{"time": "2026-12-11T09:15:00+05:30"}],
            interval="5m", requested_end="2026-12-11T09:20:00+05:30",
        )
        self.assertFalse(result["verified"])


if __name__ == "__main__":
    unittest.main()
