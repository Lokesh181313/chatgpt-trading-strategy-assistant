from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time
from statistics import median
from typing import Optional
from zoneinfo import ZoneInfo


INDIA_TZ = ZoneInfo("Asia/Kolkata")
NSE_PRE_OPEN_START = time(9, 0)
NSE_MARKET_OPEN = time(9, 15)
NSE_OPENING_RANGE_END = time(10, 0)
NSE_MORNING_END = time(12, 0)
NSE_MIDDAY_END = time(14, 0)
NSE_MARKET_CLOSE = time(15, 30)


def india_market_datetime(timestamp: str) -> datetime:
    """Parse ISO-8601 input and normalize it to India Standard Time.

    Timezone-aware timestamps are converted to Asia/Kolkata. Naive timestamps
    are treated as India local time; providers should preferably send offsets.
    """
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=INDIA_TZ)
    return parsed.astimezone(INDIA_TZ)


def classify_india_market_session(timestamp: str) -> str:
    """Return an NSE cash/derivatives clock bucket in India local time.

    These are intraday clock labels, not an exchange holiday calendar and not
    proof that the exchange is open on the supplied date.
    """
    local_time = india_market_datetime(timestamp).time().replace(tzinfo=None)
    if NSE_PRE_OPEN_START <= local_time < NSE_MARKET_OPEN:
        return "PRE_OPEN"
    if NSE_MARKET_OPEN <= local_time < NSE_OPENING_RANGE_END:
        return "OPENING"
    if NSE_OPENING_RANGE_END <= local_time < NSE_MORNING_END:
        return "MORNING"
    if NSE_MORNING_END <= local_time < NSE_MIDDAY_END:
        return "MIDDAY"
    if NSE_MIDDAY_END <= local_time < NSE_MARKET_CLOSE:
        return "AFTERNOON"
    return "MARKET_CLOSED"


def tag_sessions_local(candles):
    """Add India-local exchange-clock labels to supplied candles."""
    return [
        {**c, "session": classify_india_market_session(c["time"])}
        for c in candles
    ]



TIMEFRAME_MAX_AGE_MINUTES = {
    "M1": 3,
    "M5": 10,
    "M10": 20,
    "M15": 30,
    "M30": 60,
    "H1": 120,
    "H4": 360,
    "D1": 2160,
}


def validate_candles(
    candles: list[dict],
    timeframe: Optional[str] = None,
    as_of: Optional[str] = None,
) -> dict:
    """Validate supplied OHLCV candles without assuming an exchange calendar."""
    import math

    errors = []
    warnings = []
    parsed_times = []
    seen = set()
    timeframe_key = timeframe.upper() if timeframe else None

    if timeframe_key and timeframe_key not in TIMEFRAME_MAX_AGE_MINUTES:
        errors.append({"code": "UNSUPPORTED_TIMEFRAME", "message": "Timeframe must be M5, M15, H1, H4 or D1."})
    if not candles:
        errors.append({"code": "EMPTY_CANDLES", "message": "No candles supplied."})

    for index, candle in enumerate(candles):
        try:
            timestamp = india_market_datetime(candle["time"])
            parsed_times.append((index, timestamp))
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append({"code": "INVALID_TIMESTAMP", "index": index, "message": "Candle time must be valid ISO-8601."})
            continue

        stamp_key = timestamp.isoformat()
        if stamp_key in seen:
            errors.append({"code": "DUPLICATE_TIMESTAMP", "index": index, "message": "Duplicate candle timestamp."})
        seen.add(stamp_key)

        values = {}
        for field in ("open", "high", "low", "close", "volume"):
            try:
                value = float(candle[field])
                if not math.isfinite(value):
                    raise ValueError("not finite")
                values[field] = value
            except (KeyError, TypeError, ValueError, OverflowError):
                errors.append({"code": "INVALID_NUMERIC_VALUE", "index": index, "field": field, "message": f"{field} must be finite and numeric."})

        if len(values) == 5:
            if values["volume"] < 0:
                errors.append({"code": "NEGATIVE_VOLUME", "index": index, "message": "Volume cannot be negative."})
            if values["high"] < max(values["open"], values["close"], values["low"]):
                errors.append({"code": "INVALID_HIGH", "index": index, "message": "High must be at least open, close and low."})
            if values["low"] > min(values["open"], values["close"], values["high"]):
                errors.append({"code": "INVALID_LOW", "index": index, "message": "Low must be at most open, close and high."})

    for previous, current in zip(parsed_times, parsed_times[1:]):
        if current[1] < previous[1]:
            errors.append({"code": "OUT_OF_ORDER_TIMESTAMP", "index": current[0], "message": "Candles must be ordered oldest to newest."})

    latest = max((item[1] for item in parsed_times), default=None)
    freshness = {
        "checked": False,
        "is_fresh": None,
        "latest_timestamp_ist": latest.isoformat() if latest else None,
        "max_age_minutes": TIMEFRAME_MAX_AGE_MINUTES.get(timeframe_key),
    }
    if as_of is not None:
        try:
            reference_time = india_market_datetime(as_of)
            freshness["checked"] = True
            if latest is not None:
                age_minutes = (reference_time - latest).total_seconds() / 60
                freshness["age_minutes"] = round(age_minutes, 2)
                if age_minutes < -1:
                    errors.append({"code": "FUTURE_CANDLE", "message": "Latest candle timestamp is in the future."})
                    freshness["is_fresh"] = False
                elif timeframe_key is None:
                    warnings.append({"code": "TIMEFRAME_REQUIRED_FOR_FRESHNESS", "message": "Supply a timeframe to evaluate freshness."})
                else:
                    freshness["is_fresh"] = age_minutes <= TIMEFRAME_MAX_AGE_MINUTES[timeframe_key]
                    if not freshness["is_fresh"]:
                        warnings.append({"code": "STALE_DATA", "message": "Latest candle exceeds the configured freshness window."})
            else:
                freshness["is_fresh"] = False
        except (TypeError, ValueError, OverflowError):
            errors.append({"code": "INVALID_AS_OF_TIMESTAMP", "message": "as_of must be valid ISO-8601."})

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "candle_count": len(candles),
        "timeframe": timeframe_key,
        "freshness": freshness,
        "trade_decision_allowed": False,
        "note": "Structural checks only. Exchange holidays, special sessions, instrument identity, provider authenticity and missing intraday bars need separate authoritative checks.",
    }

SUPPORTED_INDEX_ALIASES = {
    "NIFTY": {"NIFTY", "NIFTY50"},
    "BANKNIFTY": {"BANKNIFTY", "NIFTYBANK"},
    "SENSEX": {"SENSEX"},
}


def validate_derivative_contract(contract: dict) -> dict:
    """Validate supplied contract metadata; never invent exchange lot sizes."""
    errors = []
    warnings = []
    index = str(contract.get("underlying", "")).upper().replace(" ", "")
    product = str(contract.get("product", "")).upper()
    option_type = str(contract.get("option_type", "")).upper() or None

    if index not in SUPPORTED_INDEX_ALIASES:
        errors.append({"code": "UNSUPPORTED_UNDERLYING", "message": "Underlying must be NIFTY, BANKNIFTY or SENSEX."})
    if product not in {"FUT", "OPT"}:
        errors.append({"code": "INVALID_PRODUCT", "message": "Product must be FUT or OPT."})
    if product == "OPT" and option_type not in {"CE", "PE"}:
        errors.append({"code": "INVALID_OPTION_TYPE", "message": "Options require CE or PE."})
    if product == "FUT" and option_type is not None:
        errors.append({"code": "FUTURES_OPTION_TYPE", "message": "Futures must not specify CE or PE."})

    for field in ("exchange", "tradingsymbol", "expiry", "instrument_token", "source", "as_of"):
        if not contract.get(field):
            errors.append({"code": "MISSING_" + field.upper(), "field": field, "message": field + " is required."})

    try:
        expiry = datetime.fromisoformat(str(contract.get("expiry", ""))).date()
        if expiry.isoformat() != str(contract.get("expiry", "")):
            raise ValueError("expiry must use YYYY-MM-DD")
    except ValueError:
        expiry = None
        if contract.get("expiry"):
            errors.append({"code": "INVALID_EXPIRY", "message": "Expiry must be a valid YYYY-MM-DD date."})

    try:
        lot_size = int(contract.get("lot_size"))
        if lot_size <= 0:
            raise ValueError("lot size must be positive")
    except (TypeError, ValueError, OverflowError):
        lot_size = None
        errors.append({"code": "INVALID_LOT_SIZE", "message": "Lot size must be a positive integer from the current instrument master."})

    try:
        tick_size = float(contract.get("tick_size"))
        if tick_size <= 0:
            raise ValueError("tick size must be positive")
    except (TypeError, ValueError, OverflowError):
        tick_size = None
        errors.append({"code": "INVALID_TICK_SIZE", "message": "Tick size must be positive and provider-sourced."})

    strike = contract.get("strike")
    if product == "OPT":
        try:
            strike = float(strike)
            if strike <= 0:
                raise ValueError("strike must be positive")
        except (TypeError, ValueError, OverflowError):
            errors.append({"code": "INVALID_STRIKE", "message": "Options require a positive strike."})
    elif strike is not None:
        errors.append({"code": "FUTURES_STRIKE", "message": "Futures must not specify an option strike."})

    if contract.get("source") and str(contract.get("source")).lower() not in {"groww", "nse", "bse"}:
        warnings.append({"code": "UNVERIFIED_SOURCE", "message": "Source is not an approved exchange/provider identifier."})

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "normalized": {
            "underlying": index if index in SUPPORTED_INDEX_ALIASES else None,
            "product": product if product in {"FUT", "OPT"} else None,
            "option_type": option_type,
            "expiry": expiry.isoformat() if expiry else None,
            "strike": strike if product == "OPT" and isinstance(strike, (int, float)) else None,
            "lot_size": lot_size,
            "tick_size": tick_size,
            "tradingsymbol": contract.get("tradingsymbol"),
            "instrument_token": contract.get("instrument_token"),
            "source": contract.get("source"),
            "as_of": contract.get("as_of"),
        },
        "trade_decision_allowed": False,
        "note": "Metadata validation only. Verify contract is active, expiry is tradable, lot size is current, and quote liquidity and freshness independently.",
    }

def compute_session_levels(candles):
    session_groups = defaultdict(list)
    for candle in candles:
        session_groups[candle["session"]].append(candle)

    session_levels = {}
    for session, group in session_groups.items():
        highs = [c["high"] for c in group]
        lows = [c["low"] for c in group]
        session_levels[session] = {
            "high": max(highs) if highs else None,
            "low": min(lows) if lows else None,
        }
    return session_levels


def _range(candle: dict) -> float:
    return max(candle["high"] - candle["low"], 0.0)


def _body(candle: dict) -> float:
    return abs(candle["close"] - candle["open"])


def _is_bullish(candle: dict) -> bool:
    return candle["close"] > candle["open"]


def _is_bearish(candle: dict) -> bool:
    return candle["close"] < candle["open"]


def _close_position(candle: dict) -> float:
    candle_range = _range(candle)
    if candle_range == 0:
        return 0.5
    return (candle["close"] - candle["low"]) / candle_range


def _median_range(candles: list[dict], window: int = 20) -> float:
    sample = candles[-window:] if len(candles) > window else candles
    ranges = [_range(c) for c in sample if _range(c) > 0]
    return median(ranges) if ranges else 0.0


def _median_body(candles: list[dict], window: int = 20) -> float:
    sample = candles[-window:] if len(candles) > window else candles
    bodies = [_body(c) for c in sample if _body(c) > 0]
    return median(bodies) if bodies else 0.0


def _find_swings(candles: list[dict], window: int = 2) -> list[dict]:
    swings = []
    if len(candles) < (window * 2) + 1:
        return swings

    for idx in range(window, len(candles) - window):
        candle = candles[idx]
        left = candles[idx - window:idx]
        right = candles[idx + 1:idx + window + 1]

        if all(candle["high"] > c["high"] for c in left + right):
            swings.append(
                {
                    "kind": "high",
                    "index": idx,
                    "price": candle["high"],
                    "time": candle["time"],
                }
            )

        if all(candle["low"] < c["low"] for c in left + right):
            swings.append(
                {
                    "kind": "low",
                    "index": idx,
                    "price": candle["low"],
                    "time": candle["time"],
                }
            )

    return swings


def _find_break_events(
    candles: list[dict],
    lookback: int,
    swing_window: int,
) -> list[dict]:
    scoped = candles[-lookback:] if len(candles) > lookback else candles
    offset = len(candles) - len(scoped)
    swings = _find_swings(scoped, window=swing_window)
    events = []

    for swing in swings:
        for break_idx in range(swing["index"] + 1, len(scoped)):
            breaker = scoped[break_idx]
            if swing["kind"] == "high" and breaker["close"] > swing["price"]:
                events.append(
                    {
                        "direction": "bullish",
                        "break_index": offset + break_idx,
                        "break_time": breaker["time"],
                        "reference_index": offset + swing["index"],
                        "reference_time": swing["time"],
                        "broken_level": swing["price"],
                    }
                )
                break
            if swing["kind"] == "low" and breaker["close"] < swing["price"]:
                events.append(
                    {
                        "direction": "bearish",
                        "break_index": offset + break_idx,
                        "break_time": breaker["time"],
                        "reference_index": offset + swing["index"],
                        "reference_time": swing["time"],
                        "broken_level": swing["price"],
                    }
                )
                break

    deduped = {}
    for event in events:
        key = (event["direction"], event["reference_index"])
        existing = deduped.get(key)
        if existing is None or event["break_index"] < existing["break_index"]:
            deduped[key] = event

    return sorted(deduped.values(), key=lambda item: item["break_index"])


def _latest_choch_event(candles: list[dict], lookback: int, swing_window: int) -> Optional[dict]:
    events = _find_break_events(candles, lookback=lookback, swing_window=swing_window)
    if len(events) < 2:
        return None

    for idx in range(len(events) - 1, 0, -1):
        current = events[idx]
        previous = events[idx - 1]
        if current["direction"] != previous["direction"]:
            return {
                "time": current["break_time"],
                "direction": current["direction"],
                "break_index": current["break_index"],
                "broken_level": current["broken_level"],
                "reference_index": current["reference_index"],
                "reference_time": current["reference_time"],
            }

    return None


def _latest_bos_event(candles: list[dict], lookback: int, swing_window: int) -> Optional[dict]:
    events = _find_break_events(candles, lookback=lookback, swing_window=swing_window)
    if len(events) < 2:
        return None

    for idx in range(len(events) - 1, 0, -1):
        current = events[idx]
        previous = events[idx - 1]
        if current["direction"] == previous["direction"]:
            return {
                "time": current["break_time"],
                "direction": current["direction"],
                "break_index": current["break_index"],
                "broken_level": current["broken_level"],
                "reference_index": current["reference_index"],
                "reference_time": current["reference_time"],
            }

    return None


def _find_order_block_from_break(
    candles: list[dict],
    break_event: Optional[dict],
    search_window: int = 8,
) -> Optional[dict]:
    if not break_event:
        return None

    break_idx = break_event["break_index"]
    start = max(0, break_idx - search_window)
    impulse_slice = candles[start:break_idx]
    if not impulse_slice:
        return None

    if break_event["direction"] == "bullish":
        candidates = [
            (start + idx, candle)
            for idx, candle in enumerate(impulse_slice)
            if _is_bearish(candle)
        ]
        ob_type = "bullish"
    else:
        candidates = [
            (start + idx, candle)
            for idx, candle in enumerate(impulse_slice)
            if _is_bullish(candle)
        ]
        ob_type = "bearish"

    if not candidates:
        return None

    ob_index, ob_candle = candidates[-1]
    return {
        "type": ob_type,
        "low": ob_candle["low"],
        "high": ob_candle["high"],
        "time": ob_candle["time"],
        "broken_level": break_event["broken_level"],
        "impulse_time": candles[break_idx]["time"],
        "index": ob_index,
    }


def detect_order_block(candles: list, lookback: int = 200, macro_threshold: int = 100) -> Optional[dict]:
    if len(candles) < 8:
        return None

    macro_event = _latest_choch_event(candles, lookback=max(lookback, macro_threshold), swing_window=4)
    minor_event = _latest_choch_event(candles, lookback=lookback, swing_window=2)

    macro_ob = _find_order_block_from_break(candles, macro_event, search_window=12)
    minor_ob = _find_order_block_from_break(candles, minor_event, search_window=6)

    if macro_ob:
        macro_ob["label"] = "macro"
    if minor_ob:
        minor_ob["label"] = "minor"

    if macro_ob or minor_ob:
        return {"macro": macro_ob, "minor": minor_ob}
    return None


def detect_bos(candles: list, macro_threshold: int = 100) -> Optional[dict]:
    if len(candles) < 8:
        return None

    macro = _latest_bos_event(candles, lookback=max(macro_threshold, 120), swing_window=4)
    minor = _latest_bos_event(candles, lookback=min(len(candles), 80), swing_window=2)

    if macro:
        macro["label"] = "macro"
    if minor:
        minor["label"] = "minor"

    if macro or minor:
        return {"macro": macro, "minor": minor}
    return None


def detect_fvg(candles: list, lookback: int = 50):
    if len(candles) < 3:
        return None

    scoped = candles[-lookback:] if len(candles) > lookback else candles
    min_gap = _median_range(scoped, window=min(20, len(scoped))) * 0.15

    for idx in range(len(scoped) - 1, 1, -1):
        c0 = scoped[idx - 2]
        c1 = scoped[idx - 1]
        c2 = scoped[idx]

        up_gap = c2["low"] - c0["high"]
        if up_gap > min_gap and _body(c1) >= _median_body(scoped, 20):
            return {
                "type": "up_fvg",
                "low": c0["high"],
                "high": c2["low"],
                "base_time": c1["time"],
            }

        down_gap = c0["low"] - c2["high"]
        if down_gap > min_gap and _body(c1) >= _median_body(scoped, 20):
            return {
                "type": "down_fvg",
                "low": c2["high"],
                "high": c0["low"],
                "base_time": c1["time"],
            }

    return None


def detect_sweep(candles: list, pdh: float, pdl: float, session_levels: dict = None):
    sweeps = []
    recent = candles[-8:] if len(candles) >= 8 else candles

    for candle in recent:
        if candle["high"] > pdh and candle["close"] < pdh:
            sweeps.append("PDH sweep")
        if candle["low"] < pdl and candle["close"] > pdl:
            sweeps.append("PDL sweep")

        if session_levels:
            candle_session = candle.get("session")
            for session, levels in session_levels.items():
                if session == candle_session:
                    continue

                if levels.get("high") is not None and candle["high"] > levels["high"] and candle["close"] < levels["high"]:
                    sweeps.append(f"{session} High sweep")
                if levels.get("low") is not None and candle["low"] < levels["low"] and candle["close"] > levels["low"]:
                    sweeps.append(f"{session} Low sweep")

    unique_sweeps = sorted(set(sweeps))
    return {
        "sweeps": unique_sweeps,
        "latest": unique_sweeps[-1] if unique_sweeps else None,
    }


def detect_bullish_or_bearish_engulfing(candles: list) -> Optional[str]:
    if len(candles) < 2:
        return None

    prev = candles[-2]
    curr = candles[-1]

    if _is_bearish(prev) and _is_bullish(curr):
        if curr["open"] <= prev["close"] and curr["close"] >= prev["open"]:
            return "Bullish Engulfing"

    if _is_bullish(prev) and _is_bearish(curr):
        if curr["open"] >= prev["close"] and curr["close"] <= prev["open"]:
            return "Bearish Engulfing"

    return None


def detect_trend_bias(candles: list) -> str:
    if len(candles) < 5:
        return "neutral"

    macro_choch = _latest_choch_event(candles, lookback=min(len(candles), 250), swing_window=4)
    minor_choch = _latest_choch_event(candles, lookback=min(len(candles), 120), swing_window=2)
    recent_swings = _find_swings(candles[-80:] if len(candles) > 80 else candles, window=2)

    highs = [s for s in recent_swings if s["kind"] == "high"]
    lows = [s for s in recent_swings if s["kind"] == "low"]

    bullish_points = 0
    bearish_points = 0

    if len(highs) >= 2:
        if highs[-1]["price"] > highs[-2]["price"]:
            bullish_points += 1
        else:
            bearish_points += 1

    if len(lows) >= 2:
        if lows[-1]["price"] > lows[-2]["price"]:
            bullish_points += 1
        else:
            bearish_points += 1

    close_now = candles[-1]["close"]
    close_then = candles[-5]["close"]
    if close_now > close_then:
        bullish_points += 1
    elif close_now < close_then:
        bearish_points += 1

    if macro_choch:
        if macro_choch["direction"] == "bullish":
            bullish_points += 2
        else:
            bearish_points += 2

    if minor_choch:
        if minor_choch["direction"] == "bullish":
            bullish_points += 1
        else:
            bearish_points += 1

    if bullish_points > bearish_points:
        return "bullish"
    if bearish_points > bullish_points:
        return "bearish"
    return "neutral"


def _bullish_entry_signal(m5: list[dict]) -> bool:
    if len(m5) < 3:
        return False

    last = m5[-1]
    prev = m5[-2]
    med_body = _median_body(m5, 12)
    return (
        _is_bullish(last)
        and _close_position(last) >= 0.7
        and _body(last) >= med_body
        and last["close"] > prev["high"]
    )


def _bearish_entry_signal(m5: list[dict]) -> bool:
    if len(m5) < 3:
        return False

    last = m5[-1]
    prev = m5[-2]
    med_body = _median_body(m5, 12)
    return (
        _is_bearish(last)
        and _close_position(last) <= 0.3
        and _body(last) >= med_body
        and last["close"] < prev["low"]
    )


def detect_ltf_entry(m15: list, m5: list, pdh: float, pdl: float, session_levels: dict) -> dict:
    if len(m15) < 5 or len(m5) < 5:
        return {
            "entry_type": "none",
            "entry_price": None,
            "stop_loss": None,
            "take_profit": None,
            "notes": "Insufficient candles for LTF entry detection",
        }

    trend_bias = detect_trend_bias(m15)
    sweeps = detect_sweep(m15, pdh, pdl, session_levels).get("sweeps", [])
    last = m5[-1]
    recent_low = min(c["low"] for c in m5[-5:])
    recent_high = max(c["high"] for c in m5[-5:])
    risk_buffer = _median_range(m5, 12) * 0.15

    bullish_liquidity = any("PDL" in item or "Low sweep" in item for item in sweeps)
    bearish_liquidity = any("PDH" in item or "High sweep" in item for item in sweeps)

    if trend_bias != "bearish" and bullish_liquidity and _bullish_entry_signal(m5):
        stop_loss = recent_low - risk_buffer
        risk = max(last["close"] - stop_loss, _median_range(m5, 12) * 0.5)
        return {
            "entry_type": "bullish",
            "entry_price": last["close"],
            "stop_loss": stop_loss,
            "take_profit": last["close"] + (risk * 2.0),
            "notes": "Bullish displacement after liquidity sweep and higher-timeframe support",
        }

    if trend_bias != "bullish" and bearish_liquidity and _bearish_entry_signal(m5):
        stop_loss = recent_high + risk_buffer
        risk = max(stop_loss - last["close"], _median_range(m5, 12) * 0.5)
        return {
            "entry_type": "bearish",
            "entry_price": last["close"],
            "stop_loss": stop_loss,
            "take_profit": last["close"] - (risk * 2.0),
            "notes": "Bearish displacement after liquidity sweep and higher-timeframe resistance",
        }

    return {
        "entry_type": "none",
        "entry_price": None,
        "stop_loss": None,
        "take_profit": None,
        "notes": "No valid LTF entry confluence",
    }


def detect_choch(candles: list, macro_threshold: int = 100) -> Optional[dict]:
    if len(candles) < 8:
        return None

    macro = _latest_choch_event(candles, lookback=max(macro_threshold, 120), swing_window=4)
    minor = _latest_choch_event(candles, lookback=min(len(candles), 80), swing_window=2)

    if macro:
        macro["label"] = "macro"
    if minor:
        minor["label"] = "minor"

    if macro or minor:
        return {"macro": macro, "minor": minor}
    return None


def _direction_matches_structure(item: Optional[dict], direction: str) -> bool:
    if not item or direction not in {"bullish", "bearish"}:
        return False

    item_direction = item.get("direction") or item.get("type")
    if item_direction in {"up_fvg", "down_fvg"}:
        item_direction = "bullish" if item_direction == "up_fvg" else "bearish"

    return item_direction == direction


def _sweep_matches_direction(sweep: Optional[dict], direction: str) -> bool:
    if not sweep or direction not in {"bullish", "bearish"}:
        return False

    names = sweep.get("sweeps", [])
    if direction == "bullish":
        return any("PDL" in name or "Low sweep" in name for name in names)
    return any("PDH" in name or "High sweep" in name for name in names)


def _candle_matches_direction(candle: Optional[dict], direction: str) -> bool:
    if not candle or direction not in {"bullish", "bearish"}:
        return False

    candle_type = candle.get("type")
    if direction == "bullish":
        return candle_type in {"Bullish Engulfing", "Bullish Rejection"}
    return candle_type in {"Bearish Engulfing", "Bearish Rejection"}


def score_confluence(htf_bias: str, checklist: dict, ltf_entry: Optional[dict]) -> dict:
    direction = "neutral"
    if ltf_entry and ltf_entry.get("entry_type") in {"bullish", "bearish"}:
        direction = ltf_entry["entry_type"]
    elif htf_bias in {"bullish", "bearish"}:
        direction = htf_bias

    weights = {
        "macro_choch": 15,
        "minor_choch": 10,
        "macro_ob": 12,
        "minor_ob": 8,
        "fvg": 15,
        "sweep": 20,
        "candle_confirm": 20,
    }

    components = {
        "macro_choch": {
            "present": _direction_matches_structure((checklist.get("CHOCH") or {}).get("macro"), direction),
            "weight": weights["macro_choch"],
        },
        "minor_choch": {
            "present": _direction_matches_structure((checklist.get("CHOCH") or {}).get("minor"), direction),
            "weight": weights["minor_choch"],
        },
        "macro_ob": {
            "present": _direction_matches_structure((checklist.get("OB") or {}).get("macro"), direction),
            "weight": weights["macro_ob"],
        },
        "minor_ob": {
            "present": _direction_matches_structure((checklist.get("OB") or {}).get("minor"), direction),
            "weight": weights["minor_ob"],
        },
        "fvg": {
            "present": _direction_matches_structure(checklist.get("FVG"), direction),
            "weight": weights["fvg"],
        },
        "sweep": {
            "present": _sweep_matches_direction(checklist.get("Sweep"), direction),
            "weight": weights["sweep"],
        },
        "candle_confirm": {
            "present": _candle_matches_direction(checklist.get("Candle"), direction),
            "weight": weights["candle_confirm"],
        },
    }

    score = sum(
        component["weight"]
        for component in components.values()
        if component["present"]
    )

    threshold = 70
    eligible = (
        direction in {"bullish", "bearish"}
        and score >= threshold
        and bool(ltf_entry)
        and ltf_entry.get("entry_type") == direction
    )

    present_components = [
        key
        for key, component in components.items()
        if component["present"]
    ]

    if direction == "neutral":
        summary = "No directional confluence yet."
    elif eligible:
        summary = f"{direction.title()} setup meets confluence threshold."
    else:
        summary = f"{direction.title()} setup is below confluence threshold."

    return {
        "direction": direction,
        "score": score,
        "threshold": threshold,
        "eligible": eligible,
        "components": components,
        "present_components": present_components,
        "summary": summary,
        "htf_bias_aligned": direction == htf_bias if direction in {"bullish", "bearish"} else False,
    }


def classify_market_regime(candles, window=20, trend_efficiency_min=0.45,
                          range_efficiency_max=0.25, trend_slope_atr_min=0.35,
                          range_slope_atr_max=0.20):
    """Heuristic trend/range/uncertain context from close-path efficiency and TR."""
    import math

    if isinstance(window, bool) or not isinstance(window, int) or window < 5:
        raise ValueError("window must be an integer of at least 5.")
    for name, value in (("trend_efficiency_min", trend_efficiency_min),
                        ("range_efficiency_max", range_efficiency_max),
                        ("trend_slope_atr_min", trend_slope_atr_min),
                        ("range_slope_atr_max", range_slope_atr_max)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite non-negative number.")
    if range_efficiency_max >= trend_efficiency_min or range_slope_atr_max >= trend_slope_atr_min:
        raise ValueError("Range thresholds must be below trend thresholds.")
    if not isinstance(candles, list) or len(candles) < window + 1:
        raise ValueError("At least window + 1 candles are required.")
    rows, previous_time = [], None
    for i, candle in enumerate(candles):
        try:
            stamp = datetime.fromisoformat(str(candle["time"]).replace("Z", "+00:00"))
            high, low, close = (float(candle[k]) for k in ("high", "low", "close"))
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError(f"Invalid candle at index {i}.")
        if not all(math.isfinite(v) for v in (high, low, close)) or low <= 0 or high < low or not low <= close <= high:
            raise ValueError(f"Inconsistent OHLC values at index {i}.")
        if previous_time is not None and stamp <= previous_time:
            raise ValueError("Candle timestamps must be strictly increasing.")
        previous_time = stamp
        rows.append({"time": candle["time"], "high": high, "low": low, "close": close})
    sample = rows[-(window + 1):]
    closes = [r["close"] for r in sample]
    ranges = [max(cur["high"]-cur["low"], abs(cur["high"]-prev["close"]), abs(cur["low"]-prev["close"])) for prev, cur in zip(sample, sample[1:])]
    atr = sum(ranges) / len(ranges)
    path = sum(abs(b-a) for a,b in zip(closes, closes[1:]))
    displacement = closes[-1] - closes[0]
    efficiency = abs(displacement) / path if path else 0.0
    slope_atr = abs(displacement) / (atr * window) if atr else 0.0
    if efficiency >= trend_efficiency_min and slope_atr >= trend_slope_atr_min:
        regime, direction = "TRENDING", "BULLISH" if displacement > 0 else "BEARISH"
        guidance = ["Evaluate trend-following or pullback playbooks; require independent entry confirmation."]
    elif efficiency <= range_efficiency_max and slope_atr <= range_slope_atr_max:
        regime, direction = "RANGING", "NEUTRAL"
        guidance = ["Evaluate mean-reversion only near validated range boundaries; avoid chasing breakouts."]
    else:
        regime, direction = "UNCERTAIN", "NEUTRAL"
        guidance = ["WAIT or NO TRADE; do not force a strategy."]
    return {
        "regime": regime, "direction": direction, "window": window,
        "sample_start": sample[0]["time"], "sample_end": sample[-1]["time"],
        "metrics": {"path_efficiency": round(efficiency, 4), "displacement_atr_proxy_per_candle": round(slope_atr, 4), "mean_true_range_proxy": round(atr, 6)},
        "thresholds": {"trend_efficiency_min": trend_efficiency_min, "range_efficiency_max": range_efficiency_max, "trend_slope_atr_min": trend_slope_atr_min, "range_slope_atr_max": range_slope_atr_max},
        "strategy_guidance": guidance,
        "method": "CLOSE_PATH_EFFICIENCY_AND_MEAN_TRUE_RANGE_HEURISTIC",
        "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED",
        "trade_decision_allowed": False,
        "note": "Heuristic context only; not predictive, not calibrated across instruments/timeframes, and not trade authorization."
    }
