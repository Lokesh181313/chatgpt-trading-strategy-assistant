import math
import pytest

from risk_engine import preview_long_trade


BASE = {
    "direction": "LONG",
    "entry_price": 100.0,
    "stop_loss": 95.0,
    "target1": 110.0,
    "target2": 120.0,
    "lot_size": 10,
    "tick_size": 0.05,
    "risk_budget_rupees": 1200.0,
    "estimated_round_trip_cost_per_lot": 20.0,
    "data_freshness": "VERIFIED",
    "contract_verified": True,
}


def test_sizes_whole_lots_and_includes_costs():
    result = preview_long_trade(BASE)
    assert result["status"] == "PREVIEW_READY"
    assert result["position"] == {"lots": 2, "quantity_units": 20, "lot_size": 10}
    assert result["estimated_max_loss_rupees"] == 1040.0
    assert result["trade_decision_allowed"] is False


def test_insufficient_budget_blocks_quantity():
    data = {**BASE, "risk_budget_rupees": 69}
    result = preview_long_trade(data)
    assert result["status"] == "BLOCKED"
    assert result["position"]["quantity_units"] == 0


@pytest.mark.parametrize("change", [
    {"data_freshness": "UNVERIFIED"},
    {"contract_verified": False},
    {"lot_size": None},
    {"estimated_round_trip_cost_per_lot": None},
    {"entry_price": float("nan")},
    {"entry_price": float("inf")},
    {"entry_price": 0},
    {"stop_loss": 100},
    {"target1": 100},
    {"target2": 109},
    {"tick_size": 0},
    {"entry_price": 100.03},
    {"direction": "SHORT"},
])
def test_invalid_or_unverified_inputs_block(change):
    result = preview_long_trade({**BASE, **change})
    assert result["status"] == "BLOCKED"
    assert result["position"]["quantity_units"] == 0
    assert result["trade_decision_allowed"] is False


def test_negative_costs_block():
    result = preview_long_trade({**BASE, "estimated_round_trip_cost_per_lot": -1})
    assert result["status"] == "BLOCKED"


def test_second_target_net_reward_is_reported():
    result = preview_long_trade(BASE)
    assert result["targets"]["target2"]["estimated_net_reward_rupees"] == 1960.0
    assert result["targets"]["target2"]["net_reward_to_risk"] == 1.8846
