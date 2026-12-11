"""Conservative historical OHLCV dataset quality diagnostics.

No exchange calendar is inferred. Missing-bar checks run only when the caller
provides an explicit expected timestamp sequence. All results are research-only.
"""
import math
from datetime import datetime, timezone
from collections import Counter


def _utc(value):
    if not isinstance(value, str):
        raise ValueError("Timestamp must be an ISO-8601 string.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Timestamp must be valid ISO-8601.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat()


def _finite_positive(value):
    if isinstance(value, bool):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(number) and number > 0


def inspect_candle_dataset(candles, timeframe, expected_timestamps=None):
    if not isinstance(candles, list) or not candles or len(candles) > 20000:
        raise ValueError("candles must contain 1 to 20,000 rows.")
    timeframe = str(timeframe).upper()
    if timeframe not in {"M1", "M5", "M10", "M15", "M30", "H1", "H4", "D1"}:
        raise ValueError("Unsupported timeframe.")
    if expected_timestamps is not None and (
        not isinstance(expected_timestamps, list) or len(expected_timestamps) > 20000
    ):
        raise ValueError("expected_timestamps must be a list of at most 20,000 timestamps.")

    normalized_times = []
    invalid_rows = []
    flat_bars = 0
    zero_volume_bars = 0
    for index, row in enumerate(candles):
        if not isinstance(row, dict):
            invalid_rows.append({"index": index, "reason": "row_not_object"})
            normalized_times.append(None)
            continue
        try:
            stamp = _utc(row.get("time"))
        except ValueError as exc:
            invalid_rows.append({"index": index, "reason": str(exc)})
            normalized_times.append(None)
            continue
        normalized_times.append(stamp)
        fields = ("open", "high", "low", "close")
        if not all(_finite_positive(row.get(key)) for key in fields):
            invalid_rows.append({"index": index, "reason": "invalid_ohlc"})
            continue
        o, h, l, c = (float(row[key]) for key in fields)
        volume = row.get("volume")
        if isinstance(volume, bool):
            valid_volume = False
        else:
            try:
                v = float(volume)
                valid_volume = math.isfinite(v) and v >= 0
            except (TypeError, ValueError, OverflowError):
                valid_volume = False
        if not valid_volume:
            invalid_rows.append({"index": index, "reason": "invalid_volume"})
            continue
        if h < max(o, c, l) or l > min(o, c, h):
            invalid_rows.append({"index": index, "reason": "inconsistent_ohlc"})
            continue
        if o == h == l == c:
            flat_bars += 1
        if v == 0:
            zero_volume_bars += 1

    valid_times = [stamp for stamp in normalized_times if stamp is not None]
    counts = Counter(valid_times)
    duplicate_timestamps = sorted(stamp for stamp, count in counts.items() if count > 1)
    ordered_times = [stamp for stamp in normalized_times if stamp is not None]
    out_of_order_count = sum(
        1 for previous, current in zip(ordered_times, ordered_times[1:])
        if current <= previous
    )

    missing = None
    unexpected = None
    if expected_timestamps is not None:
        expected = [_utc(item) for item in expected_timestamps]
        if len(expected) != len(set(expected)) or expected != sorted(expected):
            raise ValueError("expected_timestamps must be unique and strictly chronological.")
        actual_set = set(valid_times)
        expected_set = set(expected)
        missing = sorted(expected_set - actual_set)
        unexpected = sorted(actual_set - expected_set)

    checks = {
        "structural_errors": len(invalid_rows),
        "duplicate_timestamps": len(duplicate_timestamps),
        "out_of_order_pairs": out_of_order_count,
        "missing_expected_bars": len(missing) if missing is not None else None,
    }
    valid = (
        not invalid_rows and not duplicate_timestamps and out_of_order_count == 0
        and (missing is None or not missing)
    )
    return {
        "status": "DATASET_QUALITY_VALID" if valid else "DATASET_QUALITY_BLOCKED",
        "timeframe": timeframe,
        "candle_count": len(candles),
        "valid_timestamp_count": len(valid_times),
        "invalid_rows": invalid_rows,
        "duplicate_timestamps": duplicate_timestamps,
        "out_of_order_pairs": out_of_order_count,
        "flat_bar_count": flat_bars,
        "zero_volume_bar_count": zero_volume_bars,
        "missing_expected_timestamps": missing,
        "unexpected_timestamps": unexpected,
        "missing_bar_check": "ASSESSED_FROM_CALLER_EXPECTED_TIMESTAMPS" if missing is not None else "NOT_ASSESSED_NO_EXCHANGE_CALENDAR_ASSUMED",
        "checks": checks,
        "data_source_status": "CALLER_SUPPLIED_UNVERIFIED",
        "trade_decision_allowed": False,
        "limitations": [
            "No NSE/BSE trading calendar or holiday schedule is inferred.",
            "Missing bars are assessed only against the caller-provided expected timestamp sequence.",
            "Flat or zero-volume bars are flagged for review but are not automatically invalid.",
            "Structural validity does not authenticate provider provenance, exchange timestamps, or tradability.",
        ],
    }
