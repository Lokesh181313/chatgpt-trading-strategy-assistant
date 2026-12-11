import unittest
from strategy_selector import select_strategy_shortlist


class StrategySelectorTests(unittest.TestCase):
    def test_trend_family_only_in_directional_trend(self):
        candidates = [
            {"strategy_id": "trend-1", "family": "trend_following"},
            {"strategy_id": "range-1", "family": "mean_reversion", "boundary_confirmed": True},
        ]
        result = select_strategy_shortlist("TRENDING", "BULLISH", candidates)
        self.assertEqual([x["strategy_id"] for x in result["eligible_playbooks"]], ["trend-1"])
        self.assertFalse(result["trade_decision_allowed"])

    def test_mean_reversion_requires_confirmed_boundary(self):
        result = select_strategy_shortlist("RANGING", "NEUTRAL", [
            {"strategy_id": "mr-1", "family": "mean_reversion"}
        ])
        self.assertEqual(result["status"], "NO_STRATEGY_MATCH")
        self.assertIn("boundary", result["rejections"][0]["reason"])

    def test_breakout_requires_explicit_trigger(self):
        result = select_strategy_shortlist("TRENDING", "BULLISH", [
            {"strategy_id": "bo-1", "family": "breakout", "trigger_confirmed": True}
        ])
        self.assertEqual(result["status"], "RESEARCH_SHORTLIST")

    def test_uncertain_and_high_volatility_block_all_shortlists(self):
        for regime in ("UNCERTAIN", "HIGH_VOLATILITY"):
            result = select_strategy_shortlist(regime, "NEUTRAL", [
                {"strategy_id": "trend-1", "family": "trend_following"}
            ])
            self.assertEqual(result["status"], "WAIT_NO_TRADE")
            self.assertEqual(result["eligible_playbooks"], [])
            self.assertFalse(result["trade_decision_allowed"])

    def test_sweep_reversal_requires_confirmed_trigger_and_range(self):
        result = select_strategy_shortlist("RANGING", "NEUTRAL", [
            {"strategy_id": "sweep-1", "family": "liquidity_sweep_reversal",
             "trigger_confirmed": True}
        ])
        self.assertEqual(result["status"], "RESEARCH_SHORTLIST")

    def test_rejects_unknown_family_and_bad_confirmation_type(self):
        with self.assertRaisesRegex(ValueError, "unsupported family"):
            select_strategy_shortlist("TRENDING", "BULLISH", [
                {"strategy_id": "x", "family": "magic"}
            ])
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            select_strategy_shortlist("RANGING", "NEUTRAL", [
                {"strategy_id": "x", "family": "mean_reversion", "boundary_confirmed": "yes"}
            ])


if __name__ == "__main__":
    unittest.main()
