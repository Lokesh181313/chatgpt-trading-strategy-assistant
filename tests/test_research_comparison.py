import unittest
from research_comparison import compare_backtest_results, dataset_fingerprint


class ResearchComparisonTests(unittest.TestCase):
    def setUp(self):
        self.context = {"dataset_sha256": "a" * 64, "symbol": "NIFTY",
                        "timeframe": "M15", "start_time": "2026-01-01",
                        "end_time": "2026-03-31", "fee_bps_per_side": 1.0,
                        "slippage_bps_per_side": 1.0, "quantity": 1,
                        "point_value": 1.0, "initial_capital": 100000.0}

    def item(self, label, pnl, expectancy):
        return {"label": label, "context": dict(self.context),
                "result": {"strategy": label, "metrics": {
                    "net_pnl_rupees": pnl, "trade_count": 40,
                    "expectancy_per_trade_rupees": expectancy,
                    "profit_factor": 1.3, "max_drawdown_pct": 8.0}}}

    def test_comparison_ranks_only_matching_context_and_is_research_only(self):
        result = compare_backtest_results([self.item("A", 5000, 125), self.item("B", 3000, 75)])
        self.assertEqual(result["results"][0]["label"], "A")
        self.assertFalse(result["trade_decision_allowed"])

    def test_mismatched_dataset_or_costs_rejected(self):
        other = self.item("B", 3000, 75)
        other["context"]["dataset_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "not directly comparable"):
            compare_backtest_results([self.item("A", 5000, 125), other])

    def test_nonfinite_metrics_rejected(self):
        other = self.item("B", 3000, 75)
        other["result"]["metrics"]["net_pnl_rupees"] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite numbers"):
            compare_backtest_results([self.item("A", 5000, 125), other])

    def test_dataset_fingerprint_is_stable_and_order_sensitive(self):
        a = [{"time": "t1", "close": 100}, {"time": "t2", "close": 101}]
        b = list(reversed(a))
        self.assertEqual(dataset_fingerprint(a), dataset_fingerprint(a))
        self.assertNotEqual(dataset_fingerprint(a), dataset_fingerprint(b))


if __name__ == "__main__":
    unittest.main()
