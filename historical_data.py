"""Normalize provider-native historical candle payloads into a shared OHLCV shape."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class HistoricalDataError(ValueError):
    pass


def normalize_historical_payload(provider: str, payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        raise HistoricalDataError("Historical response payload must be an object.")
    name = provider.lower()
    if name == "groww":
        candles = payload.get("candles")
        timestamp_kind = "iso"
    elif name == "fyers":
        candles = payload.get("candles")
        timestamp_kind = "epoch"
        if payload.get("s") not in (None, "ok"):
            raise HistoricalDataError("FYERS did not return a successful candle response.")
    else:
        raise HistoricalDataError("Unsupported historical data provider.")
    if not isinstance(candles, list):
        raise HistoricalDataError("Provider response does not contain a candles array.")

    normalized = []
    for index, candle in enumerate(candles):
        if not isinstance(candle, (list, tuple)) or len(candle) < 6:
            raise HistoricalDataError(f"Malformed candle at index {index}.")
        try:
            raw_time = candle[0]
            if timestamp_kind == "epoch":
                stamp = datetime.fromtimestamp(float(raw_time), tz=timezone.utc).isoformat()
            else:
                stamp = str(raw_time).strip()
                parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    # Groww documents local exchange timestamps without an offset.
                    from zoneinfo import ZoneInfo
                    parsed = parsed.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
                stamp = parsed.astimezone(timezone.utc).isoformat()
            open_, high, low, close = (float(candle[i]) for i in range(1, 5))
            volume = int(float(candle[5]))
        except (TypeError, ValueError, OverflowError, OSError) as exc:
            raise HistoricalDataError(f"Invalid candle values at index {index}.") from exc
        normalized.append({
            "time": stamp, "open": open_, "high": high,
            "low": low, "close": close, "volume": volume
        })
    normalized.sort(key=lambda item: item["time"])
    # Duplicate timestamps can arise at chunk boundaries; keep the last provider row.
    unique = {}
    for candle in normalized:
        unique[candle["time"]] = candle
    return list(unique.values())
