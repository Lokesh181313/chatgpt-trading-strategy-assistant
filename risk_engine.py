"""Conservative, preview-only position sizing for long index derivatives."""
from decimal import Decimal, InvalidOperation
from math import isfinite


def _decimal(value, field):
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} is required and must be numeric.")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be numeric.")
    if not number.is_finite():
        raise ValueError(f"{field} must be finite.")
    return number


def _aligned(price, tick):
    return (price / tick) == (price / tick).to_integral_value()


def preview_long_trade(data):
    """Return a transparent risk estimate; this function never authorizes trading."""
    errors = []
    values = {}
    required_positive = ("entry_price", "stop_loss", "target1", "target2",
                         "lot_size", "tick_size", "risk_budget_rupees")
    for field in required_positive:
        try:
            values[field] = _decimal(data.get(field), field)
            if values[field] <= 0:
                errors.append(f"{field} must be greater than zero.")
        except ValueError as exc:
            errors.append(str(exc))

    try:
        costs = _decimal(data.get("estimated_round_trip_cost_per_lot"), "estimated_round_trip_cost_per_lot")
        if costs < 0:
            errors.append("estimated_round_trip_cost_per_lot cannot be negative.")
    except ValueError as exc:
        costs = None
        errors.append(str(exc))

    if values.get("lot_size") is not None and values["lot_size"] != values["lot_size"].to_integral_value():
        errors.append("lot_size must be a whole number of units.")
    if values.get("entry_price") and values.get("stop_loss") and values["stop_loss"] >= values["entry_price"]:
        errors.append("Long-only preview requires stop_loss below entry_price.")
    for target in ("target1", "target2"):
        if values.get(target) and values.get("entry_price") and values[target] <= values["entry_price"]:
            errors.append(f"{target} must be above entry_price for a long trade.")
    if values.get("target1") and values.get("target2") and values["target2"] <= values["target1"]:
        errors.append("target2 must be above target1.")
    tick = values.get("tick_size")
    if tick and tick > 0:
        for field in ("entry_price", "stop_loss", "target1", "target2"):
            price = values.get(field)
            if price and price > 0 and not _aligned(price, tick):
                errors.append(f"{field} is not aligned to tick_size.")

    if data.get("direction", "LONG") != "LONG":
        errors.append("Only LONG positions are supported in this initial risk preview.")
    if data.get("data_freshness") != "VERIFIED":
        errors.append("Market-data freshness is not verified; position sizing is blocked.")
    if data.get("contract_verified") is not True:
        errors.append("Contract metadata is not verified; position sizing is blocked.")

    if errors:
        return {
            "status": "BLOCKED",
            "errors": errors,
            "position": {"lots": 0, "quantity_units": 0},
            "risk_budget_rupees": float(values["risk_budget_rupees"]) if values.get("risk_budget_rupees") else None,
            "trade_decision_allowed": False,
            "note": "Preview only. Resolve every blocker before considering any manual trade.",
        }

    entry, stop = values["entry_price"], values["stop_loss"]
    lot_size, budget = values["lot_size"], values["risk_budget_rupees"]
    per_lot_stop_loss = (entry - stop) * lot_size
    per_lot_max_loss = per_lot_stop_loss + costs
    if per_lot_max_loss <= 0:
        return {"status": "BLOCKED", "errors": ["Per-lot risk must be positive."],
                "position": {"lots": 0, "quantity_units": 0}, "trade_decision_allowed": False}
    lots = int(budget // per_lot_max_loss)
    quantity = lots * int(lot_size)
    selected_risk = per_lot_max_loss * lots
    targets = {}
    for label in ("target1", "target2"):
        gross = (values[label] - entry) * lot_size * lots
        net = gross - costs * lots
        targets[label] = {
            "gross_reward_rupees": round(float(gross), 2),
            "estimated_net_reward_rupees": round(float(net), 2),
            "net_reward_to_risk": round(float(net / selected_risk), 4) if selected_risk > 0 else None,
        }
    return {
        "status": "PREVIEW_READY" if lots > 0 else "BLOCKED",
        "errors": [] if lots > 0 else ["Risk budget is insufficient for one lot including estimated costs."],
        "position": {"lots": lots, "quantity_units": quantity, "lot_size": int(lot_size)},
        "per_lot": {
            "stop_loss_rupees_before_costs": round(float(per_lot_stop_loss), 2),
            "estimated_round_trip_cost_rupees": round(float(costs), 2),
            "maximum_loss_rupees_including_estimated_costs": round(float(per_lot_max_loss), 2),
        },
        "risk_budget_rupees": round(float(budget), 2),
        "estimated_max_loss_rupees": round(float(selected_risk), 2),
        "unused_risk_budget_rupees": round(float(budget - selected_risk), 2),
        "targets": targets,
        "trade_decision_allowed": False,
        "note": "Costs are caller estimates, not a live broker/exchange fee calculation. Gaps, slippage and execution may exceed the planned loss. Manual execution only.",
    }
