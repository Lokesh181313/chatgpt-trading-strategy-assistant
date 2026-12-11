import unittest

from portfolio_risk import check_portfolio_limits


BASE = {
    "max_daily_loss_rupees": 3000,
    "max_weekly_loss_rupees": 8000,
    "max_open_risk_rupees": 2000,
    "proposed_trade_risk_rupees": 500,
    "realized_daily_pnl_rupees": -500,
    "realized_weekly_pnl_rupees": -1000,
    "current_open_risk_rupees": 500,
    "max_trades_per_day": 3,
    "trades_taken_today": 1,
    "max_consecutive_losses": 3,
    "consecutive_losses": 1,
}


class PortfolioRiskTests(unittest.TestCase):
    def test_within_limits_is_not_trade_authorization(self):
        result = check_portfolio_limits(BASE)
        self.assertEqual(result["status"], "WITHIN_CONFIGURED_LIMITS")
        self.assertFalse(result["trade_allowed"])
        self.assertFalse(result["trade_decision_allowed"])

    def test_daily_limit_blocks_projected_breach(self):
        result = check_portfolio_limits({**BASE, "realized_daily_pnl_rupees": -2700})
        self.assertIn("Proposed risk could breach the remaining daily loss limit.", result["blockers"])

    def test_weekly_limit_blocks_projected_breach(self):
        result = check_portfolio_limits({**BASE, "realized_weekly_pnl_rupees": -7800})
        self.assertIn("Proposed risk could breach the remaining weekly loss limit.", result["blockers"])

    def test_open_risk_limit_blocks_excess(self):
        result = check_portfolio_limits({**BASE, "current_open_risk_rupees": 1600})
        self.assertIn("Proposed risk would exceed the maximum open-risk limit.", result["blockers"])

    def test_trade_count_limit_blocks(self):
        result = check_portfolio_limits({**BASE, "trades_taken_today": 3})
        self.assertIn("Maximum trades per day has been reached.", result["blockers"])

    def test_loss_streak_cooldown_blocks(self):
        result = check_portfolio_limits({**BASE, "consecutive_losses": 3})
        self.assertIn("Consecutive-loss cooldown is active.", result["blockers"])

    def test_invalid_or_missing_snapshot_blocks(self):
        for change in (
            {"realized_daily_pnl_rupees": None},
            {"proposed_trade_risk_rupees": 0},
            {"current_open_risk_rupees": -1},
            {"trades_taken_today": 1.5},
            {"max_daily_loss_rupees": float("nan")},
        ):
            with self.subTest(change=change):
                result = check_portfolio_limits({**BASE, **change})
                self.assertEqual(result["status"], "BLOCKED")
                self.assertFalse(result["trade_allowed"])


if __name__ == "__main__":
    unittest.main()
