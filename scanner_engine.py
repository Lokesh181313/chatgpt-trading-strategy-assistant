"""Deterministic, candle-based technical screening.

This module does not fetch market data or predict future prices. It scores
completed candle history and returns conditional watchlists with explicit
invalidation and risk assumptions.
"""
from __future__ import annotations

from math import isfinite
from statistics import median
from typing import Any


class ScannerInputError(ValueError):
    pass


def _ema(values: list[float], period: int) -> float:
    if len(values) < period:
        raise ScannerInputError(f"At least {period} values are required for EMA.")
    alpha = 2.0 / (period + 1)
    value = sum(values[:period]) / period
    for price in values[period:]:
        value = alpha * price + (1 - alpha) * value
    return value


def _atr(candles: list[dict], period: int = 14) -> float:
    true_ranges = []
    previous_close = None
    for candle in candles:
        high, low, close = candle["high"], candle["low"], candle["close"]
        tr = high - low if previous_close is None else max(
            high - low, abs(high - previous_close), abs(low - previous_close)
        )
        true_ranges.append(tr)
        previous_close = close
    if len(true_ranges) < period:
        raise ScannerInputError(f"At least {period} candles are required for ATR.")
    return sum(true_ranges[-period:]) / period


def _rsi(closes: list[float], period: int = 14) -> float:
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    if len(changes) < period:
        raise ScannerInputError(f"At least {period + 1} closes are required for RSI.")
    gains = [max(change, 0.0) for change in changes[-period:]]
    losses = [max(-change, 0.0) for change in changes[-period:]]
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def validate_candles(candles: list[dict]) -> list[dict]:
    if not isinstance(candles, list) or len(candles) < 55:
        raise ScannerInputError("At least 55 chronological candles are required.")
    normalized = []
    previous_time = None
    for index, item in enumerate(candles):
        if not isinstance(item, dict):
            raise ScannerInputError(f"Candle {index} must be an object.")
        try:
            timestamp = str(item["time"])
            open_, high, low, close = (
                float(item[key]) for key in ("open", "high", "low", "close")
            )
            volume = float(item["volume"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ScannerInputError(f"Candle {index} has missing or invalid OHLCV fields.") from exc
        if not timestamp or (previous_time is not None and timestamp <= previous_time):
            raise ScannerInputError("Candle timestamps must be non-empty and strictly increasing.")
        previous_time = timestamp
        values = (open_, high, low, close, volume)
        if not all(isfinite(value) for value in values):
            raise ScannerInputError(f"Candle {index} contains a non-finite value.")
        if min(open_, high, low, close) <= 0 or volume < 0:
            raise ScannerInputError(f"Candle {index} has non-positive prices or negative volume.")
        if high < max(open_, close, low) or low > min(open_, close, high):
            raise ScannerInputError(f"Candle {index} has inconsistent OHLC values.")
        normalized.append({
            "time": timestamp, "open": open_, "high": high,
            "low": low, "close": close, "volume": volume
        })
    return normalized


def analyze_stock(
    symbol: str,
    candles: list[dict],
    capital: float = 100000.0,
    risk_percent: float = 0.5,
    breakout_lookback: int = 20,
) -> dict[str, Any]:
    if not symbol or not symbol.strip():
        raise ScannerInputError("symbol must not be empty.")
    if not isfinite(capital) or capital <= 0:
        raise ScannerInputError("capital must be a positive finite number.")
    if not isfinite(risk_percent) or not 0 < risk_percent <= 2:
        raise ScannerInputError("risk_percent must be greater than 0 and at most 2.")
    if not 10 <= breakout_lookback <= 50:
        raise ScannerInputError("breakout_lookback must be between 10 and 50.")

    data = validate_candles(candles)
    closes = [c["close"] for c in data]
    volumes = [c["volume"] for c in data]
    last = data[-1]
    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    atr = _atr(data, 14)
    rsi = _rsi(closes, 14)
    prior = data[-(breakout_lookback + 1):-1]
    prior_high = max(c["high"] for c in prior)
    prior_low = min(c["low"] for c in prior)
    baseline_volume = median(volumes[-21:-1])
    volume_ratio = last["volume"] / baseline_volume if baseline_volume > 0 else None
    bullish_breakout = last["close"] > prior_high
    bearish_breakdown = last["close"] < prior_low
    uptrend = last["close"] > ema20 > ema50
    downtrend = last["close"] < ema20 < ema50
    bullish_momentum = 50 <= rsi <= 75
    bearish_momentum = 25 <= rsi <= 50
    volume_confirmed = volume_ratio is not None and volume_ratio >= 1.5

    long_points = {
        "price_above_ema20": last["close"] > ema20,
        "ema20_above_ema50": ema20 > ema50,
        "breakout_above_prior_range": bullish_breakout,
        "rsi_supports_momentum": bullish_momentum,
        "relative_volume_at_least_1_5x": volume_confirmed,
    }
    short_points = {
        "price_below_ema20": last["close"] < ema20,
        "ema20_below_ema50": ema20 < ema50,
        "breakdown_below_prior_range": bearish_breakdown,
        "rsi_supports_downside_momentum": bearish_momentum,
        "relative_volume_at_least_1_5x": volume_confirmed,
    }
    long_score = sum(long_points.values()) * 20
    short_score = sum(short_points.values()) * 20
    direction = "LONG" if bullish_breakout and long_score >= 60 else (
        "SHORT" if bearish_breakdown and short_score >= 60 else "NONE"
    )
    score = long_score if direction == "LONG" else (
        short_score if direction == "SHORT" else max(long_score, short_score)
    )
    signal = "BUY_WATCH" if direction == "LONG" else (
        "SELL_WATCH" if direction == "SHORT" else "NO_TRADE"
    )

    entry = last["close"]
    stop_distance = max(1.5 * atr, entry * 0.002)
    stop = entry - stop_distance if direction == "LONG" else (
        entry + stop_distance if direction == "SHORT" else None
    )
    targets = (
        [round(entry + stop_distance * multiple, 2) for multiple in (1.5, 2.0, 3.0)]
        if direction == "LONG" else
        [round(entry - stop_distance * multiple, 2) for multiple in (1.5, 2.0, 3.0)]
        if direction == "SHORT" else []
    )
    risk_amount = capital * risk_percent / 100.0
    quantity = int(risk_amount // stop_distance) if direction != "NONE" else 0
    risk_reward = [1.5, 2.0, 3.0] if direction != "NONE" else []

    return {
        "symbol": symbol.strip().upper(),
        "signal": signal,
        "direction": direction,
        "score": score,
        "score_is_probability": False,
        "timeframe": "same as supplied candle interval",
        "as_of": last["time"],
        "data": {
            "candles": len(data), "last_close": round(entry, 4),
            "ema20": round(ema20, 4), "ema50": round(ema50, 4),
            "atr14": round(atr, 4), "rsi14": round(rsi, 2),
            "relative_volume": round(volume_ratio, 2) if volume_ratio is not None else None,
            "prior_range_high": round(prior_high, 4),
            "prior_range_low": round(prior_low, 4),
            "uptrend": uptrend, "downtrend": downtrend,
        },
        "evidence": {
            "long": long_points, "short": short_points,
            "breakout": bullish_breakout, "breakdown": bearish_breakdown,
        },
        "trade_plan": {
            "entry_reference": round(entry, 4) if direction != "NONE" else None,
            "stop_loss": round(stop, 4) if stop is not None else None,
            "targets": targets,
            "risk_reward_multiple": risk_reward,
            "risk_budget": round(risk_amount, 2) if direction != "NONE" else 0,
            "estimated_quantity": quantity,
            "estimated_notional": round(quantity * entry, 2),
            "sizing_note": "Quantity is a theoretical risk-budget estimate; lot sizes, liquidity, fees, slippage, gaps and short-sale rules are not included.",
            "invalidation": "A completed candle closing beyond the stop level invalidates this setup; execution is not automated.",
        },
        "limitations": [
            "Technical screening only; not a prediction or guarantee.",
            "Use completed candles with verified timestamps and current broker data.",
            "No news, fundamentals, corporate actions, market breadth or derivatives data included.",
            "No broker orders are placed.",
        ],
    }


def rank_stock_setups(results: list[dict], limit: int = 50) -> list[dict]:
    if not 1 <= limit <= 200:
        raise ScannerInputError("limit must be between 1 and 200.")
    eligible = [item for item in results if item.get("signal") in {"BUY_WATCH", "SELL_WATCH"}]
    return sorted(eligible, key=lambda item: item.get("score", 0), reverse=True)[:limit]
