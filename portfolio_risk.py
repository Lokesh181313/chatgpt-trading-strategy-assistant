"""Stateless portfolio guardrails. Inputs must come from a trusted, current journal/account snapshot."""

from decimal import Decimal, InvalidOperation


def _number(data, field, *, positive=False, non_negative=False):
    value = data.get(field)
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


def _count(data, field):
    value = data.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative whole number.")
    return value


def check_portfolio_limits(data):
    """Check whether a proposed risk amount fits configured limits; never authorizes trading."""
    try:
        daily_limit = _number(data, "max_daily_loss_rupees", positive=True)
        weekly_limit = _number(data, "max_weekly_loss_rupees", positive=True)
        open_limit = _number(data, "max_open_risk_rupees", positive=True)
        proposed = _number(data, "proposed_trade_risk_rupees", positive=True)
        daily_pnl = _number(data, "realized_daily_pnl_rupees")
        weekly_pnl = _number(data, "realized_weekly_pnl_rupees")
        open_risk = _number(data, "current_open_risk_rupees", non_negative=True)
        max_trades = _count(data, "max_trades_per_day")
        trades_taken = _count(data, "trades_taken_today")
        max_losses = _count(data, "max_consecutive_losses")
        loss_streak = _count(data, "consecutive_losses")
    except ValueError as exc:
        return {
            "status": "BLOCKED",
            "errors": [str(exc)],
            "trade_allowed": False,
            "trade_decision_allowed": False,
        }

    if max_trades < 1 or max_losses < 1:
        return {
            "status": "BLOCKED",
            "errors": ["max_trades_per_day and max_consecutive_losses must be at least one."],
            "trade_allowed": False,
            "trade_decision_allowed": False,
        }

    blockers = []
    if daily_pnl <= -daily_limit:
        blockers.append("Daily realized loss limit has been reached.")
    elif daily_pnl - proposed < -daily_limit:
        blockers.append("Proposed risk could breach the remaining daily loss limit.")
    if weekly_pnl <= -weekly_limit:
        blockers.append("Weekly realized loss limit has been reached.")
    elif weekly_pnl - proposed < -weekly_limit:
        blockers.append("Proposed risk could breach the remaining weekly loss limit.")
    if open_risk >= open_limit:
        blockers.append("Maximum open-risk limit has already been reached.")
    elif open_risk + proposed > open_limit:
        blockers.append("Proposed risk would exceed the maximum open-risk limit.")
    if trades_taken >= max_trades:
        blockers.append("Maximum trades per day has been reached.")
    if loss_streak >= max_losses:
        blockers.append("Consecutive-loss cooldown is active.")

    return {
        "status": "BLOCKED" if blockers else "WITHIN_CONFIGURED_LIMITS",
        "blockers": blockers,
        "snapshot": {
            "realized_daily_pnl_rupees": round(float(daily_pnl), 2),
            "realized_weekly_pnl_rupees": round(float(weekly_pnl), 2),
            "current_open_risk_rupees": round(float(open_risk), 2),
            "proposed_trade_risk_rupees": round(float(proposed), 2),
            "trades_taken_today": trades_taken,
            "consecutive_losses": loss_streak,
        },
        "limits": {
            "max_daily_loss_rupees": round(float(daily_limit), 2),
            "max_weekly_loss_rupees": round(float(weekly_limit), 2),
            "max_open_risk_rupees": round(float(open_limit), 2),
            "max_trades_per_day": max_trades,
            "max_consecutive_losses": max_losses,
        },
        "trade_allowed": False,
        "trade_decision_allowed": False,
        "note": "Stateless guardrail preview only. It does not fetch or persist account/journal state. Verify the snapshot and all limits; this result never authorizes a trade.",
    }
