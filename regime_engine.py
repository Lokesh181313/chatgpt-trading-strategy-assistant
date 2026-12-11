"""Transparent, heuristic market-regime labels for research; never trade authorization."""
from __future__ import annotations
import math
from statistics import median


def classify_market_regime(candles, window=20, min_efficiency_trend=0.35,
                           max_efficiency_range=0.20, high_volatility_multiple=2.0):
    if isinstance(window, bool) or not isinstance(window, int) or window < 10:
        raise ValueError("window must be an integer of at least 10.")
    for name, value in (("min_efficiency_trend", min_efficiency_trend),
                        ("max_efficiency_range", max_efficiency_range),
                        ("high_volatility_multiple", high_volatility_multiple)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(name + " must be a finite positive number.")
    if min_efficiency_trend > 1 or max_efficiency_range >= min_efficiency_trend:
        raise ValueError("Efficiency thresholds must satisfy 0 < range < trend <= 1.")
    if high_volatility_multiple <= 1:
        raise ValueError("high_volatility_multiple must be greater than 1.")
    if not isinstance(candles, list) or len(candles) < window + 1:
        return {"regime": "UNCERTAIN", "confidence": "LOW",
                "metrics": None, "reasons": ["Insufficient candles for regime assessment."],
                "trade_decision_allowed": False}
    rows = candles[-(window + 1):]
    closes, ranges = [], []
    for idx, candle in enumerate(rows):
        try:
            o, h, l, c = (float(candle[k]) for k in ("open", "high", "low", "close"))
            if not all(math.isfinite(v) and v > 0 for v in (o, h, l, c)):
                raise ValueError()
            if h < max(o, c, l) or l > min(o, c, h):
                raise ValueError()
            closes.append(c)
            ranges.append(h - l)
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError(f"Invalid OHLC candle at index {idx}.")
    changes = [closes[i] - closes[i-1] for i in range(1, len(closes))]
    path = sum(abs(x) for x in changes)
    efficiency = abs(closes[-1] - closes[0]) / path if path else 0.0
    median_range = median(ranges[:-1]) if ranges[:-1] else 0.0
    latest_range = ranges[-1]
    volatility_ratio = latest_range / median_range if median_range > 0 else (0.0 if latest_range == 0 else math.inf)
    direction = "UP" if closes[-1] > closes[0] else "DOWN" if closes[-1] < closes[0] else "FLAT"
    reasons = []
    if volatility_ratio >= high_volatility_multiple:
        regime = "HIGH_VOLATILITY"
        reasons.append("Latest candle range is elevated versus the prior-window median.")
    elif efficiency >= min_efficiency_trend and direction != "FLAT":
        regime = "TREND_" + direction
        reasons.append("Net directional movement is large relative to the total close-to-close path.")
    elif efficiency <= max_efficiency_range:
        regime = "RANGE"
        reasons.append("Net displacement is small relative to the total close-to-close path.")
    else:
        regime = "UNCERTAIN"
        reasons.append("Directional efficiency is between trend and range thresholds.")
    confidence = "LOW" if regime in ("UNCERTAIN", "HIGH_VOLATILITY") else "MODERATE"
    return {"regime": regime, "confidence": confidence,
            "metrics": {"efficiency_ratio": round(efficiency, 4),
                        "latest_range": round(latest_range, 4),
                        "prior_median_range": round(median_range, 4),
                        "latest_to_median_range_ratio": (round(volatility_ratio, 4) if math.isfinite(volatility_ratio) else None),
                        "direction": direction, "window": window},
            "reasons": reasons,
            "method": "CLOSE_TO_CLOSE_DIRECTIONAL_EFFICIENCY_AND_LAST_BAR_RANGE_EXPANSION",
            "limitations": ["Heuristic labels, not a predictive model or validated trading edge.",
                            "A single expanded candle can trigger HIGH_VOLATILITY.",
                            "No volume, breadth, volatility index, event calendar or multi-timeframe confirmation.",
                            "Thresholds require instrument/timeframe-specific calibration and out-of-sample testing."],
            "trade_decision_allowed": False}
