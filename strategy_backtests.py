"""RSI/Bollinger mean-reversion research backtest; futures/underlying only."""
import math
from backtest_engine import validate_backtest_candles, _finite_number, _metrics

def _sma(values, period):
    return sum(values[-period:]) / period

def _rsi(closes, period):
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    if len(changes) < period:
        return None
    gains = [max(x, 0.0) for x in changes[-period:]]
    losses = [max(-x, 0.0) for x in changes[-period:]]
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

def run_rsi_bollinger_mean_reversion(candles, rsi_period=14, band_period=20, band_std=2.0,
                                     oversold=30.0, overbought=70.0, quantity=1, point_value=1.0,
                                     fee_bps_per_side=1.0, slippage_bps_per_side=1.0,
                                     initial_capital=100000.0, max_holding_bars=20, stop_pct=0.01):
    """Enter on close back inside a Bollinger band with RSI confirmation; fill next open.

    Exit on a close crossing the middle band, a close-based percentage stop, or time stop.
    All signals use completed candles. No options pricing or broker orders are modeled.
    """
    rows = validate_backtest_candles(candles)
    for name, value in (("rsi_period", rsi_period), ("band_period", band_period), ("max_holding_bars", max_holding_bars)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 2:
            raise ValueError(f"{name} must be an integer of at least 2.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise ValueError("quantity must be a positive integer.")
    band_std = _finite_number(band_std, "band_std", 0, False)
    oversold = _finite_number(oversold, "oversold", 0)
    overbought = _finite_number(overbought, "overbought", 0)
    if not 0 < oversold < overbought < 100:
        raise ValueError("RSI thresholds must satisfy 0 < oversold < overbought < 100.")
    point_value = _finite_number(point_value, "point_value", 0, False)
    fee_bps = _finite_number(fee_bps_per_side, "fee_bps_per_side", 0)
    slip_bps = _finite_number(slippage_bps_per_side, "slippage_bps_per_side", 0)
    capital = _finite_number(initial_capital, "initial_capital", 0, False)
    stop_pct = _finite_number(stop_pct, "stop_pct", 0, False)
    if stop_pct >= 1:
        raise ValueError("stop_pct must be below 1.")
    closes = [r["close"] for r in rows]
    warmup = max(band_period, rsi_period + 1)
    if len(rows) <= warmup + 1:
        raise ValueError("Not enough candles for indicator warmup and evaluation.")
    trades, equity = [], [capital]
    position = None
    for i in range(warmup, len(rows) - 1):
        window = closes[i - band_period + 1:i + 1]
        mean = sum(window) / band_period
        variance = sum((x - mean) ** 2 for x in window) / band_period
        deviation = math.sqrt(variance)
        upper, lower = mean + band_std * deviation, mean - band_std * deviation
        rsi = _rsi(closes[:i + 1], rsi_period)
        previous_window = closes[i - band_period:i]
        previous_mean = sum(previous_window) / band_period
        previous_dev = math.sqrt(sum((x - previous_mean) ** 2 for x in previous_window) / band_period)
        previous_lower = previous_mean - band_std * previous_dev
        previous_upper = previous_mean + band_std * previous_dev
        long_signal = closes[i - 1] < previous_lower and closes[i] >= lower and rsi <= oversold
        short_signal = closes[i - 1] > previous_upper and closes[i] <= upper and rsi >= overbought
        exit_signal = False
        if position:
            held = i - position["entry_signal_index"]
            adverse = ((closes[i] - position["entry_fill"]) / position["entry_fill"] if position["side"] == "LONG"
                       else (position["entry_fill"] - closes[i]) / position["entry_fill"])
            if adverse <= -position["stop_pct"]:
                exit_signal = "CLOSE_BASED_STOP"
            elif position["side"] == "LONG" and closes[i] >= mean:
                exit_signal = "MIDDLE_BAND_TARGET"
            elif position["side"] == "SHORT" and closes[i] <= mean:
                exit_signal = "MIDDLE_BAND_TARGET"
            elif held >= max_holding_bars:
                exit_signal = "TIME_STOP"
        if position and exit_signal:
            fill = rows[i + 1]["open"] * (1 - slip_bps / 10000 if position["side"] == "LONG" else 1 + slip_bps / 10000)
            gross = ((fill - position["entry_fill"]) if position["side"] == "LONG" else (position["entry_fill"] - fill)) * quantity * point_value
            fee = (position["entry_fill"] + fill) * quantity * point_value * fee_bps / 10000
            net = gross - fee
            trades.append({"side": position["side"], "entry_time": position["entry_time"], "exit_time": rows[i + 1]["time"],
                           "entry_price": round(position["entry_fill"], 6), "exit_price": round(fill, 6),
                           "gross_pnl_rupees": round(gross, 2), "fees_rupees": round(fee, 2),
                           "net_pnl_rupees": round(net, 2), "exit_reason": exit_signal})
            capital += net
            equity.append(capital)
            position = None
        elif position is None and (long_signal or short_signal):
            side = "LONG" if long_signal else "SHORT"
            fill = rows[i + 1]["open"] * (1 + slip_bps / 10000 if side == "LONG" else 1 - slip_bps / 10000)
            position = {"side": side, "entry_fill": fill, "entry_time": rows[i + 1]["time"],
                        "entry_signal_index": i, "stop_pct": stop_pct}
    if position:
        final = rows[-1]
        fill = final["close"] * (1 - slip_bps / 10000 if position["side"] == "LONG" else 1 + slip_bps / 10000)
        gross = ((fill - position["entry_fill"]) if position["side"] == "LONG" else (position["entry_fill"] - fill)) * quantity * point_value
        fee = (position["entry_fill"] + fill) * quantity * point_value * fee_bps / 10000
        net = gross - fee
        trades.append({"side": position["side"], "entry_time": position["entry_time"], "exit_time": final["time"],
                       "entry_price": round(position["entry_fill"], 6), "exit_price": round(fill, 6),
                       "gross_pnl_rupees": round(gross, 2), "fees_rupees": round(fee, 2),
                       "net_pnl_rupees": round(net, 2), "exit_reason": "END_OF_DATA"})
        capital += net
        equity.append(capital)
    return {"status": "RESEARCH_BACKTEST_COMPLETE", "strategy": "RSI_BOLLINGER_MEAN_REVERSION",
            "parameters": {"rsi_period": rsi_period, "band_period": band_period, "band_std": band_std,
                           "oversold": oversold, "overbought": overbought, "quantity": quantity,
                           "point_value": point_value, "fee_bps_per_side": fee_bps,
                           "slippage_bps_per_side": slip_bps, "max_holding_bars": max_holding_bars,
                           "close_based_stop_pct": stop_pct * 100},
            "metrics": _metrics(trades, equity, _finite_number(initial_capital, "initial_capital", 0, False)),
            "trades": trades, "equity_curve_rupees": [round(x, 2) for x in equity],
            "execution_model": "COMPLETED_CLOSE_SIGNAL_NEXT_BAR_OPEN_FILL",
            "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED", "trade_decision_allowed": False,
            "limitations": ["Research-only futures/underlying point-value model; not an options backtest.",
                           "Close-based 1% stop can gap; actual loss may exceed the nominal threshold.",
                           "No exchange calendar, missing-bar, contract-roll, intrabar sequencing or market-impact model.",
                           "Fees and slippage are caller-supplied; this does not establish profitability."]}

"""Moving-average pullback trend-continuation research backtest."""
from backtest_engine import validate_backtest_candles, _finite_number, _metrics

def _sma(values, end, period):
    return sum(values[end - period + 1:end + 1]) / period

def run_moving_average_pullback(candles, fast_period=10, slow_period=30, quantity=1,
                                point_value=1.0, fee_bps_per_side=1.0,
                                slippage_bps_per_side=1.0, initial_capital=100000.0,
                                stop_pct=0.01, max_holding_bars=20):
    """Trade trend-aligned pullbacks; all signals use completed closes and next-open fills."""
    rows = validate_backtest_candles(candles)
    for name, value in (("fast_period", fast_period), ("slow_period", slow_period), ("max_holding_bars", max_holding_bars)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 2:
            raise ValueError(f"{name} must be an integer of at least 2.")
    if fast_period >= slow_period:
        raise ValueError("fast_period must be smaller than slow_period.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise ValueError("quantity must be a positive integer.")
    point_value = _finite_number(point_value, "point_value", 0, False)
    fee = _finite_number(fee_bps_per_side, "fee_bps_per_side", 0)
    slip = _finite_number(slippage_bps_per_side, "slippage_bps_per_side", 0)
    capital = _finite_number(initial_capital, "initial_capital", 0, False)
    stop_pct = _finite_number(stop_pct, "stop_pct", 0, False)
    if stop_pct >= 1:
        raise ValueError("stop_pct must be below 1.")
    closes = [r["close"] for r in rows]
    warmup = slow_period + 1
    if len(rows) <= warmup + 1:
        raise ValueError("Not enough candles for moving-average warmup and evaluation.")
    trades, equity, position = [], [capital], None
    for i in range(warmup, len(rows) - 1):
        fast = _sma(closes, i, fast_period)
        slow = _sma(closes, i, slow_period)
        prior_fast = _sma(closes, i - 1, fast_period)
        prior_slow = _sma(closes, i - 1, slow_period)
        bullish = fast > slow and prior_fast > prior_slow
        bearish = fast < slow and prior_fast < prior_slow
        long_pullback = bullish and rows[i]["low"] <= fast and closes[i] > fast
        short_pullback = bearish and rows[i]["high"] >= fast and closes[i] < fast
        exit_reason = None
        if position:
            held = i - position["signal_index"]
            adverse = ((closes[i] - position["entry_fill"]) / position["entry_fill"] if position["side"] == "LONG"
                       else (position["entry_fill"] - closes[i]) / position["entry_fill"])
            if adverse <= -stop_pct:
                exit_reason = "CLOSE_BASED_STOP"
            elif position["side"] == "LONG" and not bullish:
                exit_reason = "TREND_INVALIDATION"
            elif position["side"] == "SHORT" and not bearish:
                exit_reason = "TREND_INVALIDATION"
            elif held >= max_holding_bars:
                exit_reason = "TIME_STOP"
        if position and exit_reason:
            fill = rows[i + 1]["open"] * (1 - slip / 10000 if position["side"] == "LONG" else 1 + slip / 10000)
            gross = ((fill - position["entry_fill"]) if position["side"] == "LONG" else (position["entry_fill"] - fill)) * quantity * point_value
            fees = (position["entry_fill"] + fill) * quantity * point_value * fee / 10000
            net = gross - fees
            trades.append({"side": position["side"], "entry_time": position["entry_time"], "exit_time": rows[i + 1]["time"],
                           "entry_price": round(position["entry_fill"], 6), "exit_price": round(fill, 6),
                           "gross_pnl_rupees": round(gross, 2), "fees_rupees": round(fees, 2),
                           "net_pnl_rupees": round(net, 2), "exit_reason": exit_reason})
            capital += net
            equity.append(capital)
            position = None
        elif position is None and (long_pullback or short_pullback):
            side = "LONG" if long_pullback else "SHORT"
            fill = rows[i + 1]["open"] * (1 + slip / 10000 if side == "LONG" else 1 - slip / 10000)
            position = {"side": side, "entry_fill": fill, "entry_time": rows[i + 1]["time"], "signal_index": i}
    if position:
        final = rows[-1]
        fill = final["close"] * (1 - slip / 10000 if position["side"] == "LONG" else 1 + slip / 10000)
        gross = ((fill - position["entry_fill"]) if position["side"] == "LONG" else (position["entry_fill"] - fill)) * quantity * point_value
        fees = (position["entry_fill"] + fill) * quantity * point_value * fee / 10000
        net = gross - fees
        trades.append({"side": position["side"], "entry_time": position["entry_time"], "exit_time": final["time"],
                       "entry_price": round(position["entry_fill"], 6), "exit_price": round(fill, 6),
                       "gross_pnl_rupees": round(gross, 2), "fees_rupees": round(fees, 2),
                       "net_pnl_rupees": round(net, 2), "exit_reason": "END_OF_DATA"})
        capital += net
        equity.append(capital)
    return {"status": "RESEARCH_BACKTEST_COMPLETE", "strategy": "MOVING_AVERAGE_PULLBACK",
            "parameters": {"fast_period": fast_period, "slow_period": slow_period, "quantity": quantity,
                           "point_value": point_value, "fee_bps_per_side": fee, "slippage_bps_per_side": slip,
                           "stop_pct": stop_pct, "max_holding_bars": max_holding_bars},
            "metrics": _metrics(trades, equity, _finite_number(initial_capital, "initial_capital", 0, False)),
            "trades": trades, "equity_curve_rupees": [round(x, 2) for x in equity],
            "execution_model": "COMPLETED_CLOSE_SIGNAL_NEXT_BAR_OPEN_FILL",
            "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED", "trade_decision_allowed": False,
            "limitations": ["Research-only futures/underlying point-value model; not options pricing.",
                           "Close-based stop can gap; actual loss may exceed nominal threshold.",
                           "No exchange calendar, missing-bar, contract-roll, intrabar sequencing or market-impact model.",
                           "Fees and slippage are caller-supplied; this does not establish profitability."]}
