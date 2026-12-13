"""Evidence-based completion checks for timestamped historical candles."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence


_INTERVAL = re.compile(r"^(\\d+)(minute|min|hour|day)$", re.IGNORECASE)


def interval_duration(interval: str) -> timedelta | None:
    if not isinstance(interval, str):
        return None
    match = _INTERVAL.fullmatch(interval.strip())
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2).lower()
    if amount <= 0:
        return None
    if unit in {"minute", "min"}:
        return timedelta(minutes=amount)
    if unit == "hour":
        return timedelta(hours=amount)
    if unit == "day":
        return timedelta(days=amount)
    return None


def assess_candle_completion(
    *, candles: Sequence[dict[str, Any]], interval: str,
    requested_end: str, checked_at: str | None = None,
) -> dict[str, Any]:
    """Verify every candle interval ended by both request boundary and check time.

    Candle timestamps must represent interval starts. This does not prove
    provider entitlement, exchange-session membership, or absence of gaps.
    """
    duration = interval_duration(interval)
    if duration is None:
        return {"verified": False, "completed": False, "reason": "interval_unrecognized"}
    try:
        end = datetime.fromisoformat(requested_end.replace("Z", "+00:00"))
        now = datetime.fromisoformat(checked_at.replace("Z", "+00:00")) if checked_at else datetime.now(timezone.utc)
    except (AttributeError, TypeError, ValueError):
        return {"verified": False, "completed": False, "reason": "time_boundary_invalid"}
    if end.tzinfo is None or now.tzinfo is None:
        return {"verified": False, "completed": False, "reason": "time_boundary_timezone_missing"}
    end = end.astimezone(timezone.utc)
    now = now.astimezone(timezone.utc)
    if not isinstance(candles, (list, tuple)) or not candles:
        return {"verified": False, "completed": False, "reason": "candles_missing"}
    for index, candle in enumerate(candles):
        if not isinstance(candle, dict):
            return {"verified": False, "completed": False, "reason": "candle_invalid", "index": index}
        raw = candle.get("time")
        try:
            stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except (AttributeError, TypeError, ValueError):
            return {"verified": False, "completed": False, "reason": "candle_timestamp_invalid", "index": index}
        if stamp.tzinfo is None:
            return {"verified": False, "completed": False, "reason": "candle_timestamp_timezone_missing", "index": index}
        candle_end = stamp.astimezone(timezone.utc) + duration
        if candle_end > end:
            return {"verified": True, "completed": False, "reason": "candle_extends_beyond_requested_end", "index": index,
                    "candle_end": candle_end.isoformat(), "requested_end": end.isoformat()}
        if candle_end > now:
            return {"verified": True, "completed": False, "reason": "candle_still_forming", "index": index,
                    "candle_end": candle_end.isoformat(), "checked_at": now.isoformat()}
    return {"verified": True, "completed": True, "reason": "all_candle_intervals_ended",
            "interval": interval, "candle_count": len(candles)}
