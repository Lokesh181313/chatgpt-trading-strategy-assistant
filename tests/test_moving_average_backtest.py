import unittest
from datetime import datetime, timedelta
from strategy_backtests import run_moving_average_pullback

class MovingAverageBacktestTests(unittest.TestCase):
    def test_research_result_never_authorizes_trade(self):
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        values = [100 + i * 0.4 for i in range(100)]
        rows = [{"time": (start + timedelta(minutes=i)).isoformat(), "open": x,
                 "high": x + 0.2, "low": x - 0.2, "close": x} for i, x in enumerate(values)]
        result = run_moving_average_pullback(rows, fast_period=3, slow_period=8)
        self.assertEqual(result["strategy"], "MOVING_AVERAGE_PULLBACK")
        self.assertFalse(result["trade_decision_allowed"])
        self.assertEqual(result["execution_model"], "COMPLETED_CLOSE_SIGNAL_NEXT_BAR_OPEN_FILL")

    def test_invalid_periods_and_short_history_rejected(self):
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        rows = [{"time": (start + timedelta(minutes=i)).isoformat(), "open": 100, "high": 101, "low": 99, "close": 100} for i in range(20)]
        with self.assertRaisesRegex(ValueError, "fast_period"):
            run_moving_average_pullback(rows, fast_period=10, slow_period=10)
        with self.assertRaisesRegex(ValueError, "Not enough candles"):
            run_moving_average_pullback(rows, fast_period=10, slow_period=30)

if __name__ == "__main__":
    unittest.main()