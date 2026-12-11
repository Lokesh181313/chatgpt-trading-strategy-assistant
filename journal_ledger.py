"""Pure calculations for caller-supplied trade journal records.

No persistence, broker sync, account authentication or trade authorization is provided.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation


def _decimal(value, field, *, non_negative=False, positive=False):
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} is required.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be numeric.")
    if not result.is_finite():
        raise ValueError(f"{field} must be finite.")
    if positive and result <= 0:
        raise ValueError(f"{field} must be greater than zero.")
    if non_negative and result < 0:
        raise ValueError(f"{field} cannot be negative.")
    return result


def _date(value, field):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD).")


def build_portfolio_snapshot(data):
    """Derive realized P&L and open stop-risk from explicitly supplied journal rows."""
    try:
        as_of = _date(data.get("as_of_date"), "as_of_date")
        closed = data.get("closed_trades")
        open_positions = data.get("open_positions")
        if not isinstance(closed, list) or not isinstance(open_positions, list):
            raise ValueError("closed_trades and open_positions must be lists.")

        daily_pnl = Decimal("0")
        weekly_pnl = Decimal("0")
        trades_today = 0
        ordered = []
        for index, trade in enumerate(closed):
            if not isinstance(trade, dict):
                raise ValueError(f"closed_trades[{index}] must be an object.")
            trade_date = _date(trade.get("closed_date"), f"closed_trades[{index}].closed_date")
            side = trade.get("side")
            if side not in ("LONG", "SHORT"):
                raise ValueError(f"closed_trades[{index}].side must be LONG or SHORT.")
            entry = _decimal(trade.get("entry_price"), f"closed_trades[{index}].entry_price", positive=True)
            exit_price = _decimal(trade.get("exit_price"), f"closed_trades[{index}].exit_price", positive=True)
            quantity = _decimal(trade.get("quantity"), f"closed_trades[{index}].quantity", positive=True)
            costs = _decimal(trade.get("total_costs_rupees"), f"closed_trades[{index}].total_costs_rupees", non_negative=True)
            gross = (exit_price - entry) * quantity
            if side == "SHORT":
                gross = -gross
            net = gross - costs
            if trade_date > as_of:
                raise ValueError(f"closed_trades[{index}].closed_date cannot be after as_of_date.")
            if trade_date == as_of:
                daily_pnl += net
                trades_today += 1
            week_start = as_of - timedelta(days=as_of.weekday())
            if week_start <= trade_date <= as_of:
                weekly_pnl += net
            ordered.append((trade_date, net))

        open_risk = Decimal("0")
        for index, position in enumerate(open_positions):
            if not isinstance(position, dict):
                raise ValueError(f"open_positions[{index}] must be an object.")
            side = position.get("side")
            if side not in ("LONG", "SHORT"):
                raise ValueError(f"open_positions[{index}].side must be LONG or SHORT.")
            entry = _decimal(position.get("entry_price"), f"open_positions[{index}].entry_price", positive=True)
            stop = _decimal(position.get("stop_loss"), f"open_positions[{index}].stop_loss", positive=True)
            quantity = _decimal(position.get("quantity"), f"open_positions[{index}].quantity", positive=True)
            costs = _decimal(position.get("estimated_exit_costs_rupees", 0), f"open_positions[{index}].estimated_exit_costs_rupees", non_negative=True)
            if (side == "LONG" and stop >= entry) or (side == "SHORT" and stop <= entry):
                raise ValueError(f"open_positions[{index}] stop_loss must be on the loss side of entry_price.")
            open_risk += abs(entry - stop) * quantity + costs

        ordered.sort(key=lambda item: item[0])
        consecutive_losses = 0
        for _, pnl in reversed(ordered):
            if pnl >= 0:
                break
            consecutive_losses += 1

        return {
            "status": "SNAPSHOT_CALCULATED",
            "as_of_date": as_of.isoformat(),
            "realized_daily_pnl_rupees": round(float(daily_pnl), 2),
            "realized_weekly_pnl_rupees": round(float(weekly_pnl), 2),
            "current_open_risk_rupees": round(float(open_risk), 2),
            "trades_taken_today": trades_today,
            "consecutive_losses": consecutive_losses,
            "source_status": "CALLER_SUPPLIED_UNVERIFIED",
            "trade_decision_allowed": False,
            "note": "Calculated only from the rows supplied in this request. Missing trades, stale records, duplicate rows, broker positions and actual fees cannot be detected. No persistence or broker sync is performed.",
        }
    except ValueError as exc:
        return {
            "status": "BLOCKED",
            "errors": [str(exc)],
            "trade_decision_allowed": False,
        }


def build_portfolio_snapshot_from_events(events, as_of_date):
    """Derive portfolio guardrail inputs from reconstructed manual events."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from journal_events import reconstruct_trades

    reconstructed = reconstruct_trades(events)
    if reconstructed["errors"]:
        return {"status": "BLOCKED", "errors": reconstructed["errors"],
                "source_status": reconstructed["source_status"], "trade_decision_allowed": False}
    closed_trades, open_positions = [], []
    for trade in reconstructed["trades"]:
        try:
            base = {"side": trade["side"], "entry_price": trade["entry_price"],
                    "quantity": trade["quantity"]}
            if trade["status"] == "CLOSED":
                closed_local = datetime.fromisoformat(trade["closed_at"]).astimezone(ZoneInfo("Asia/Kolkata"))
                closed_trades.append({**base, "closed_date": closed_local.date().isoformat(),
                    "exit_price": trade["exit_price"], "total_costs_rupees": trade["total_costs_rupees"]})
            else:
                open_positions.append({**base, "stop_loss": trade["stop_loss"],
                    "estimated_exit_costs_rupees": trade.get("estimated_exit_costs_rupees", 0)})
        except (KeyError, ValueError, TypeError) as exc:
            return {"status": "BLOCKED", "errors": [f"Trade {trade.get('trade_id', 'unknown')}: invalid fields ({exc})."],
                    "source_status": reconstructed["source_status"], "trade_decision_allowed": False}
    result = build_portfolio_snapshot({"as_of_date": as_of_date,
        "closed_trades": closed_trades, "open_positions": open_positions})
    try:
        as_of = date.fromisoformat(as_of_date)
        opened_today = 0
        for event in events:
            if event.get("event_type") == "OPENED":
                opened_at = datetime.fromisoformat(event["payload"]["occurred_at"]).astimezone(ZoneInfo("Asia/Kolkata"))
                if opened_at.date() == as_of:
                    opened_today += 1
        result["trades_taken_today"] = opened_today
    except (KeyError, ValueError, TypeError):
        return {"status": "BLOCKED", "errors": ["Could not derive today's opened trade count."],
                "source_status": reconstructed["source_status"], "trade_decision_allowed": False}
    result["source_status"] = reconstructed["source_status"]
    result["event_count"] = len(events)
    result["trade_decision_allowed"] = False
    result["note"] = ("Derived from user-reported events only. Broker positions, missing trades, actual fees "
        "and estimated exit costs are not independently verified. This snapshot does not authorize trading.")
    return result
