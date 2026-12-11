"""Conservative, descriptive market-regime classification.

This module labels a supplied window; it does not predict returns or emit trades.
Use completed, chronological candles only. Thresholds are transparent heuristics,
not calibrated probabilities and must be validated per instrument/timeframe.
"""
import math


def _number(value, field):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be finite and numeric.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{field} must be finite and numeric.")
    return result


def classify_market_regime(candles, window=30,
                           trend_efficiency_min=0.55,
                           range_efficiency_max=0.25,
                           min_trend_atr_multiple=2.5,
                           max_range_atr_multiple=6.0):
    """Classify trailing OHLC candles as TRENDING, RANGING or UNCERTAIN."""
    if isinstance(window, bool) or not isinstance(window, int) or window < 10:
        raise ValueError("window must be an integer of at least 10.")
    for name, value in (("trend_efficiency_min", trend_efficiency_min),
                        ("range_efficiency_max", range_efficiency_max)):
        value = _number(value, name)
        if not 0 < value < 1:
            raise ValueError(f"{name} must be between 0 and 1.")
    if trend_efficiency_min <= range_efficiency_max:
        raise ValueError("trend threshold must be greater than range threshold.")
    min_trend_atr_multiple = _number(min_trend_atr_multiple, "min_trend_atr_multiple")
    max_range_atr_multiple = _number(max_range_atr_multiple, "max_range_atr_multiple")
    if min_trend_atr_multiple <= 0 or max_range_atr_multiple <= 0:
        raise ValueError("ATR multiples must be positive.")
    if not isinstance(candles, list) or len(candles) < window + 1:
        return {"regime": "UNCERTAIN", "direction": "NEUTRAL",
                "reason": "INSUFFICIENT_CANDLES", "candle_count": len(candles) if isinstance(candles, list) else 0,
                "trade_decision_allowed": False}
    rows = candles[-(window + 1):]
    parsed, seen = [], set()
    for i, candle in enumerate(rows):
        try:
            stamp = str(candle["time"])
            if stamp in seen:
                raise ValueError("duplicate timestamps")
            seen.add(stamp)
            o = _number(candle["open"], "open")
            h = _number(candle["high"], "high")
            l = _number(candle["low"], "low")
            c = _number(candle["close"], "close")
            if min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h):
                raise ValueError("invalid OHLC relationship")
            parsed.append((stamp, o, h, l, c))
        except (KeyError, TypeError) as exc:
            raise ValueError(f"invalid candle at window index {i}") from exc
    if any(parsed[i][0] >= parsed[i + 1][0] for i in range(len(parsed) - 1)):
        raise ValueError("candles must have strictly increasing timestamps.")
    closes = [r[4] for r in parsed]
    true_ranges = []
    for i, row in enumerate(parsed[1:], start=1):
        prev_close = closes[i - 1]
        true_ranges.append(max(row[2] - row[3], abs(row[2] - prev_close),
                               abs(row[3] - prev_close)))
    atr = sum(true_ranges) / len(true_ranges) if true_ranges else 0.0
    path = sum(abs(closes[i] - closes[i - 1]) for i in range(1, len(closes)))
    displacement = closes[-1] - closes[0]
    efficiency = abs(displacement) / path if path > 0 else 0.0
    span = max(r[2] for r in parsed) - min(r[3] for r in parsed)
    span_atr = span / atr if atr > 0 else math.inf
    displacement_atr = abs(displacement) / atr if atr > 0 else 0.0
    if efficiency >= trend_efficiency_min and displacement_atr >= min_trend_atr_multiple:
        regime = "TRENDING"
        direction = "BULLISH" if displacement > 0 else "BEARISH"
        reason = "HIGH_DIRECTIONAL_EFFICIENCY_AND_DISPLACEMENT"
    elif efficiency <= range_efficiency_max and span_atr <= max_range_atr_multiple:
        regime, direction, reason = "RANGING", "NEUTRAL", "LOW_DIRECTIONAL_EFFICIENCY_AND_CONTAINED_RANGE"
    else:
        regime, direction, reason = "UNCERTAIN", "NEUTRAL", "MIXED_OR_TRANSITIONAL_STRUCTURE"
    return {
        "regime": regime, "direction": direction, "reason": reason,
        "window": window, "candle_count": len(rows),
        "efficiency_ratio": round(efficiency, 4),
        "net_displacement": round(displacement, 4),
        "average_true_range": round(atr, 4),
        "displacement_atr": round(displacement_atr, 4),
        "range_atr": round(span_atr, 4) if math.isfinite(span_atr) else None,
        "thresholds": {"trend_efficiency_min": trend_efficiency_min,
                       "range_efficiency_max": range_efficiency_max,
                       "min_trend_atr_multiple": min_trend_atr_multiple,
                       "max_range_atr_multiple": max_range_atr_multiple},
        "trade_decision_allowed": False,
        "note": "Descriptive heuristic only. Requires completed candles and instrument/timeframe-specific validation; not a signal or probability.",
    }
