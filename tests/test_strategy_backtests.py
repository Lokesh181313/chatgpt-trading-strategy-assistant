import unittest
from datetime import datetime, timedelta
from strategy_backtests import run_rsi_bollinger_mean_reversion

class StrategyBacktestTests(unittest.TestCase):
    def test_rsi_bollinger_backtest_is_research_only_and_costed(self):
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        closes = [100 + ((i % 12) - 6) * 2 for i in range(100)]
        rows = [{"time": (start + timedelta(minutes=i)).isoformat(), "open": c,
                 "high": c + 1, "low": c - 1, "close": c} for i, c in enumerate(closes)]
        result = run_rsi_bollinger_mean_reversion(rows, rsi_period=5, band_period=8,
                                                  oversold=45, overbought=55, fee_bps_per_side=2, stop_pct=0.015)
        self.assertEqual(result["status"], "RESEARCH_BACKTEST_COMPLETE")
        self.assertFalse(result["trade_decision_allowed"])
        self.assertEqual(result["execution_model"], "COMPLETED_CLOSE_SIGNAL_NEXT_BAR_OPEN_FILL")
        self.assertGreater(len(result["trades"]), 0)
        self.assertTrue(all(t["fees_rupees"] > 0 for t in result["trades"]))

    def test_insufficient_warmup_and_invalid_thresholds_rejected(self):
        rows = [{"time": f"2026-01-01T09:{i:02d}:00+05:30", "open": 100, "high": 101, "low": 99, "close": 100} for i in range(10)]
        with self.assertRaisesRegex(ValueError, "Not enough candles"):
            run_rsi_bollinger_mean_reversion(rows)
        with self.assertRaisesRegex(ValueError, "stop_pct"):
            run_rsi_bollinger_mean_reversion(rows * 1, rsi_period=2, band_period=3, stop_pct=1.0)
        with self.assertRaisesRegex(ValueError, "RSI thresholds"):
            run_rsi_bollinger_mean_reversion(rows * 1, rsi_period=2, band_period=3, oversold=80, overbought=70)

if __name__ == "__main__":
    unittest.main()