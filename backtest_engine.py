"""Research-only historical backtest engine.

Baseline: long-only Donchian channel breakout on supplied OHLC candles.
Signals use completed candles; orders execute at the next candle open.
This is a futures/underlying point-value model, not an options-pricing model.
"""
from datetime import datetime
import math


def _finite_number(value, name, minimum=None, allow_zero=True):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be numeric.")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite.")
    if minimum is not None and (number < minimum if allow_zero else number <= minimum):
        comparator = "at least" if allow_zero else "greater than"
        raise ValueError(f"{name} must be {comparator} {minimum}.")
    return number


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Candle timestamps must be ISO-8601 strings.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Candle timestamps must be valid ISO-8601 strings.")
    return parsed


def validate_backtest_candles(candles):
    if not isinstance(candles, list) or len(candles) < 3:
        raise ValueError("At least three candles are required.")
    normalized = []
    previous = None
    for index, row in enumerate(candles):
        if not isinstance(row, dict):
            raise ValueError(f"Candle {index} must be an object.")
        stamp = _timestamp(row.get("time"))
        if previous is not None and stamp <= previous:
            raise ValueError("Candle timestamps must be strictly increasing and unique.")
        previous = stamp
        candle = {"time": row["time"]}
        for field in ("open", "high", "low", "close"):
            candle[field] = _finite_number(row.get(field), f"candle[{index}].{field}", 0, False)
        if candle["high"] < max(candle["open"], candle["close"], candle["low"]):
            raise ValueError(f"Candle {index} has an invalid high.")
        if candle["low"] > min(candle["open"], candle["close"], candle["high"]):
            raise ValueError(f"Candle {index} has an invalid low.")
        normalized.append(candle)
    return normalized


def chronological_split(candles, train_fraction=0.7):
    rows = validate_backtest_candles(candles)
    fraction = _finite_number(train_fraction, "train_fraction", 0, False)
    if fraction >= 1:
        raise ValueError("train_fraction must be below 1.")
    split_index = int(len(rows) * fraction)
    if split_index < 2 or len(rows) - split_index < 2:
        raise ValueError("Training and test partitions must each contain at least two candles.")
    return {
        "train": rows[:split_index],
        "test": rows[split_index:],
        "split_index": split_index,
        "train_end": rows[split_index - 1]["time"],
        "test_start": rows[split_index]["time"],
        "method": "CHRONOLOGICAL_HOLDOUT",
        "random_shuffle": False,
    }


def _metrics(trades, equity_curve, initial_capital):
    pnl = [trade["net_pnl_rupees"] for trade in trades]
    wins = [value for value in pnl if value > 0]
    losses = [value for value in pnl if value < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    peak = initial_capital
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100)
    count = len(trades)
    return {
        "trade_count": count,
        "win_rate_pct": round(len(wins) / count * 100, 4) if count else 0.0,
        "net_pnl_rupees": round(sum(pnl), 2),
        "gross_profit_rupees": round(gross_profit, 2),
        "gross_loss_rupees": round(gross_loss, 2),
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if gross_profit == 0 else "UNDEFINED_NO_LOSSES"),
        "expectancy_per_trade_rupees": round(sum(pnl) / count, 2) if count else 0.0,
        "average_win_rupees": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "average_loss_rupees": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "max_drawdown_pct": round(max_drawdown, 4),
        "ending_equity_rupees": round(equity_curve[-1] if equity_curve else initial_capital, 2),
    }


def run_donchian_backtest(candles, lookback=20, quantity=1, point_value=1,
                          fee_bps_per_side=1.0, slippage_bps_per_side=1.0,
                          initial_capital=100000.0):
    """Run a long-only breakout baseline; no orders are sent to any broker."""
    rows = validate_backtest_candles(candles)
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 2:
        raise ValueError("lookback must be an integer of at least 2.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise ValueError("quantity must be a positive whole number.")
    multiplier = _finite_number(point_value, "point_value", 0, False)
    fee_bps = _finite_number(fee_bps_per_side, "fee_bps_per_side", 0)
    slip_bps = _finite_number(slippage_bps_per_side, "slippage_bps_per_side", 0)
    capital = _finite_number(initial_capital, "initial_capital", 0, False)

    trades, equity_curve = [], [capital]
    position = None
    for index in range(lookback, len(rows)):
        candle = rows[index]
        history = rows[index - lookback:index]
        prior_high = max(item["high"] for item in history)
        prior_low = min(item["low"] for item in history)
        signal = "EXIT" if position and candle["close"] < prior_low else (
            "ENTRY" if position is None and candle["close"] > prior_high else "HOLD"
        )
        if signal == "ENTRY" and index + 1 < len(rows):
            next_open = rows[index + 1]["open"]
            fill = next_open * (1 + slip_bps / 10000)
            notional = fill * quantity * multiplier
            fee = notional * fee_bps / 10000
            position = {"entry_index": index + 1, "entry_time": rows[index + 1]["time"],
                        "entry_fill": fill, "entry_fee": fee, "entry_notional": notional}
        elif signal == "EXIT" and position and index + 1 < len(rows):
            next_open = rows[index + 1]["open"]
            exit_fill = next_open * (1 - slip_bps / 10000)
            exit_notional = exit_fill * quantity * multiplier
            exit_fee = exit_notional * fee_bps / 10000
            gross = (exit_fill - position["entry_fill"]) * quantity * multiplier
            net = gross - position["entry_fee"] - exit_fee
            trades.append({"entry_time": position["entry_time"], "exit_time": rows[index + 1]["time"],
                "entry_price": round(position["entry_fill"], 6), "exit_price": round(exit_fill, 6),
                "quantity": quantity, "point_value": multiplier, "gross_pnl_rupees": round(gross, 2),
                "fees_rupees": round(position["entry_fee"] + exit_fee, 2), "net_pnl_rupees": round(net, 2),
                "exit_reason": "DONCHIAN_LOWER_BREAK"})
            capital += net
            equity_curve.append(capital)
            position = None

    if position:
        final = rows[-1]
        exit_fill = final["close"] * (1 - slip_bps / 10000)
        exit_notional = exit_fill * quantity * multiplier
        exit_fee = exit_notional * fee_bps / 10000
        gross = (exit_fill - position["entry_fill"]) * quantity * multiplier
        net = gross - position["entry_fee"] - exit_fee
        trades.append({"entry_time": position["entry_time"], "exit_time": final["time"],
            "entry_price": round(position["entry_fill"], 6), "exit_price": round(exit_fill, 6),
            "quantity": quantity, "point_value": multiplier, "gross_pnl_rupees": round(gross, 2),
            "fees_rupees": round(position["entry_fee"] + exit_fee, 2), "net_pnl_rupees": round(net, 2),
            "exit_reason": "END_OF_DATA"})
        capital += net
        equity_curve.append(capital)

    return {
        "status": "RESEARCH_BACKTEST_COMPLETE",
        "strategy": "DONCHIAN_LONG_ONLY_BASELINE",
        "parameters": {"lookback": lookback, "quantity": quantity, "point_value": multiplier,
            "fee_bps_per_side": fee_bps, "slippage_bps_per_side": slip_bps},
        "metrics": _metrics(trades, equity_curve, _finite_number(initial_capital, "initial_capital", 0, False)),
        "trades": trades,
        "equity_curve_rupees": [round(value, 2) for value in equity_curve],
        "execution_model": "SIGNAL_ON_COMPLETED_CLOSE_NEXT_BAR_OPEN_FILL",
        "cost_model": "USER_SUPPLIED_BPS_PER_SIDE",
        "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED",
        "trade_decision_allowed": False,
        "limitations": [
            "Futures/underlying point-value model only; not an options premium or Greeks backtest.",
            "No exchange calendar, corporate actions, missing-bar inference or contract-roll model.",
            "No intrabar stop/target ordering, queue position, partial fills or market impact model.",
            "Fees and slippage are user-supplied estimates, not broker-verified charges.",
            "This baseline is not evidence of future profitability.",
        ],
    }
