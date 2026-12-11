import unittest

from backtest_engine import chronological_split, run_donchian_backtest, run_donchian_walk_forward


def sample_candles():
    closes = [10, 10, 10, 12, 13, 14, 13, 12, 11, 10, 11, 12]
    rows = []
    for i, close in enumerate(closes):
        rows.append({"time": f"2026-01-01T09:{i:02d}:00+05:30",
                     "open": close, "high": close + 0.5,
                     "low": close - 0.5, "close": close})
    return rows


class BacktestEngineTests(unittest.TestCase):
    def test_chronological_split_does_not_shuffle(self):
        split = chronological_split(sample_candles(), 0.7)
        self.assertEqual(split["method"], "CHRONOLOGICAL_HOLDOUT")
        self.assertEqual(split["train"][-1]["time"], split["train_end"])
        self.assertEqual(split["test"][0]["time"], split["test_start"])
        self.assertLess(split["train"][-1]["time"], split["test"][0]["time"])

    def test_next_bar_execution_and_costs_are_included(self):
        candles = sample_candles()
        result = run_donchian_backtest(candles, lookback=2, quantity=2,
            point_value=50, fee_bps_per_side=2, slippage_bps_per_side=1)
        self.assertEqual(result["status"], "RESEARCH_BACKTEST_COMPLETE")
        self.assertEqual(result["execution_model"], "SIGNAL_ON_COMPLETED_CLOSE_NEXT_BAR_OPEN_FILL")
        self.assertTrue(all(t["fees_rupees"] > 0 for t in result["trades"]))
        self.assertFalse(result["trade_decision_allowed"])

    def test_invalid_or_nonchronological_candles_rejected(self):
        candles = sample_candles()
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            run_donchian_backtest([candles[0], candles[0], candles[2]])
        with self.assertRaisesRegex(ValueError, "high"):
            run_donchian_backtest([{**candles[0], "high": 1}, *candles[1:]])

    def test_bad_parameters_rejected(self):
        with self.assertRaisesRegex(ValueError, "lookback"):
            run_donchian_backtest(sample_candles(), lookback=1)
        with self.assertRaisesRegex(ValueError, "quantity"):
            run_donchian_backtest(sample_candles(), quantity=0)
        with self.assertRaisesRegex(ValueError, "slippage"):
            run_donchian_backtest(sample_candles(), slippage_bps_per_side=-1)

    def test_flat_data_does_not_create_breakout_trade(self):
        candles = [{"time": f"2026-01-01T09:{i:02d}:00+05:30",
                    "open": 100, "high": 101, "low": 99, "close": 100}
                   for i in range(8)]
        result = run_donchian_backtest(candles, lookback=3)
        self.assertEqual(result["metrics"]["trade_count"], 0)


if __name__ == "__main__":
    unittest.main()
