import unittest

from backtest_engine import chronological_split, run_donchian_backtest, run_donchian_walk_forward
from analysis import classify_market_regime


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


    def test_walk_forward_selects_on_training_then_tests_unseen_data(self):
        from datetime import datetime, timedelta
        candles = []
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        for i in range(80):
            close = 100 + i
            candles.append({"time": (start + timedelta(minutes=i)).isoformat(),
                            "open": close, "high": close + 0.5,
                            "low": close - 0.5, "close": close})
        result = run_donchian_walk_forward(
            candles, lookback_candidates=[2, 3], train_size=12,
            test_size=6, step_size=6, min_training_trades=1)
        self.assertEqual(result["status"], "WALK_FORWARD_COMPLETE")
        self.assertGreater(result["tested_fold_count"], 0)
        tested = [f for f in result["folds"] if f["status"] == "OUT_OF_SAMPLE_TESTED"]
        for fold in tested:
            self.assertLess(fold["train_end"], fold["test_start"])
            self.assertIn(fold["selected_lookback"], [2, 3])
            for trade in fold["test_trades"]:
                self.assertGreaterEqual(trade["entry_time"], fold["test_start"])
        self.assertFalse(result["trade_decision_allowed"])
        self.assertIn("win_rate_95pct_wilson_interval_pct", result)
        self.assertIn("evidence_review", result)
        self.assertIn(result["evidence_review"]["status"], ["ELIGIBLE_FOR_PAPER_TRADING_REVIEW", "INSUFFICIENT_OR_WEAK_EVIDENCE"])

    def test_walk_forward_skips_folds_without_training_trades(self):
        from datetime import datetime, timedelta
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        candles = [{"time": (start + timedelta(minutes=i)).isoformat(),
                    "open": 100, "high": 101, "low": 99, "close": 100}
                   for i in range(30)]
        result = run_donchian_walk_forward(
            candles, lookback_candidates=[2], train_size=10,
            test_size=5, step_size=5, min_training_trades=1)
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")
        self.assertEqual(result["tested_fold_count"], 0)
        self.assertGreater(result["skipped_fold_count"], 0)

    def test_walk_forward_rejects_overlapping_test_folds(self):
        with self.assertRaisesRegex(ValueError, "step_size"):
            run_donchian_walk_forward(sample_candles(),
                lookback_candidates=[2], train_size=6, test_size=4, step_size=2)

    def test_walk_forward_rejects_invalid_evidence_thresholds(self):
        with self.assertRaisesRegex(ValueError, "min_oos_trades"):
            run_donchian_walk_forward(sample_candles(), min_oos_trades=0)
        with self.assertRaisesRegex(ValueError, "min_profit_factor"):
            run_donchian_walk_forward(sample_candles(), min_profit_factor=0)

    def test_walk_forward_rejects_invalid_windows(self):
        with self.assertRaisesRegex(ValueError, "train_size"):
            run_donchian_walk_forward(sample_candles(),
                lookback_candidates=[5], train_size=5)
        with self.assertRaisesRegex(ValueError, "lookback"):
            run_donchian_walk_forward(sample_candles(), lookback_candidates=[1])


    def test_regime_classifier_detects_clear_directional_trend(self):
        from datetime import datetime, timedelta
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        candles = []
        for i in range(25):
            close = 100 + i * 2
            candles.append({"time": (start + timedelta(minutes=i)).isoformat(),
                            "high": close + 0.5, "low": close - 0.5, "close": close})
        result = classify_market_regime(candles, window=20)
        self.assertEqual(result["regime"], "TRENDING")
        self.assertEqual(result["direction"], "BULLISH")
        self.assertFalse(result["trade_decision_allowed"])

    def test_regime_classifier_returns_uncertain_for_mixed_path(self):
        from datetime import datetime, timedelta
        start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
        closes = [100, 102, 99, 103, 100, 104, 101, 105, 102, 106, 103,
                  107, 104, 108, 105, 109, 106, 110, 107, 111, 108]
        candles = [{"time": (start + timedelta(minutes=i)).isoformat(),
                    "high": c + 1, "low": c - 1, "close": c} for i, c in enumerate(closes)]
        result = classify_market_regime(candles, window=20, range_slope_atr_max=0.05)
        self.assertEqual(result["regime"], "UNCERTAIN")

    def test_regime_classifier_rejects_bad_timestamps_and_window(self):
        candles = [{"time": "2026-01-01T09:00:00+05:30", "high": 101, "low": 99, "close": 100}] * 6
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            classify_market_regime(candles, window=5)
        with self.assertRaisesRegex(ValueError, "window"):
            classify_market_regime(candles, window=4)


if __name__ == "__main__":
    unittest.main()
