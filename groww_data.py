"""Normalize documented Groww historical-candle payloads for research validation."""
from datetime import datetime, timezone
from analysis import validate_candles

INTERVAL_TO_TIMEFRAME = {
    "1minute": "M5",  # freshness gate is conservative for the intraday engine
    "5minute": "M5",
    "10minute": "M15",
    "15minute": "M15",
    "30minute": "H1",
    "60minute": "H1",
    "day": "D1",
}


def _timestamp(value):
    if isinstance(value, bool):
        raise ValueError("Invalid candle timestamp.")
    if isinstance(value, (int, float)):
        # Groww historical examples use epoch seconds. Reject millisecond-like values.
        if value > 100000000000:
            raise ValueError("Expected epoch seconds, not milliseconds.")
        return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("Empty candle timestamp.")
        if text.isdigit():
            return _timestamp(int(text))
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            # Groww examples can omit the offset; preserve the documented exchange-local time.
            return parsed.isoformat()
        return parsed.isoformat()
    raise ValueError("Unsupported candle timestamp type.")


def normalize_groww_historical_payload(payload, candle_interval, as_of):
    """Return normalized OHLCV candles and validation; never authorize trading."""
    if not isinstance(payload, dict):
        return {"valid": False, "errors": [{"code": "INVALID_PAYLOAD", "message": "Expected Groww payload object."}], "candles": [], "trade_decision_allowed": False}
    raw_candles = payload.get("candles")
    if not isinstance(raw_candles, list):
        return {"valid": False, "errors": [{"code": "MISSING_CANDLES", "message": "Groww payload must contain a candles array."}], "candles": [], "trade_decision_allowed": False}
    interval = str(candle_interval).lower()
    timeframe = INTERVAL_TO_TIMEFRAME.get(interval)
    if timeframe is None:
        return {"valid": False, "errors": [{"code": "UNSUPPORTED_INTERVAL", "message": "Unsupported Groww candle interval."}], "candles": [], "trade_decision_allowed": False}
    normalized = []
    errors = []
    for index, row in enumerate(raw_candles):
        if not isinstance(row, (list, tuple)) or len(row) < 6:
            errors.append({"code": "INVALID_CANDLE_ROW", "index": index, "message": "Each Groww candle needs timestamp, OHLC and volume."})
            continue
        try:
            candle = {
                "time": _timestamp(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": int(row[5]),
            }
            if len(row) > 6 and row[6] is not None:
                candle["open_interest"] = float(row[6])
            normalized.append(candle)
        except (TypeError, ValueError, OverflowError, OSError):
            errors.append({"code": "INVALID_CANDLE_ROW", "index": index, "message": "Candle contains an invalid timestamp or numeric field."})
    validation = validate_candles(normalized, timeframe=timeframe, as_of=as_of)
    errors.extend(validation["errors"])
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": validation["warnings"],
        "candles": normalized,
        "candle_count": len(normalized),
        "timeframe": timeframe,
        "freshness": validation["freshness"],
        "trade_decision_allowed": False,
        "source": "groww",
        "note": "Normalization and structural/freshness checks only. No exchange-calendar, instrument identity, feed entitlement or tradability guarantee.",
    }