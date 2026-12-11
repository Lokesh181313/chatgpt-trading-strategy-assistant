import unittest

from risk_engine import preview_long_trade


BASE = {
    "direction": "LONG",
    "entry_price": 100.0,
    "stop_loss": 95.0,
    "target1": 110.0,
    "target2": 120.0,
    "lot_size": 10,
    "tick_size": 0.05,
    "risk_budget_rupees": 150.0,
    "estimated_round_trip_cost_per_lot": 20.0,
    "data_freshness": "VERIFIED",
    "contract_verified": True,
}


class RiskPreviewTests(unittest.TestCase):
    def test_sizes_whole_lots_and_includes_costs(self):
        result = preview_long_trade(BASE)
        self.assertEqual(result["status"], "PREVIEW_READY")
        self.assertEqual(result["position"], {"lots": 2, "quantity_units": 20, "lot_size": 10})
        self.assertEqual(result["estimated_max_loss_rupees"], 140.0)
        self.assertFalse(result["trade_decision_allowed"])

    def test_insufficient_budget_blocks_quantity(self):
        result = preview_long_trade({**BASE, "risk_budget_rupees": 69})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["position"]["quantity_units"], 0)

    def test_invalid_or_unverified_inputs_block(self):
        changes = [
            {"data_freshness": "UNVERIFIED"}, {"contract_verified": False},
            {"lot_size": None}, {"estimated_round_trip_cost_per_lot": None},
            {"entry_price": float("nan")}, {"entry_price": float("inf")},
            {"entry_price": 0}, {"stop_loss": 100}, {"target1": 100},
            {"target2": 109}, {"tick_size": 0}, {"entry_price": 100.03},
            {"direction": "SHORT"}, {"estimated_round_trip_cost_per_lot": -1},
        ]
        for change in changes:
            with self.subTest(change=change):
                result = preview_long_trade({**BASE, **change})
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["position"]["quantity_units"], 0)
                self.assertFalse(result["trade_decision_allowed"])

    def test_second_target_net_reward_is_reported(self):
        result = preview_long_trade(BASE)
        self.assertEqual(result["targets"]["target2"]["estimated_net_reward_rupees"], 360.0)
        self.assertEqual(result["targets"]["target2"]["net_reward_to_risk"], 2.5714)


if __name__ == "__main__":
    unittest.main()
