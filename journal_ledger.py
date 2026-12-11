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
