"""Fail-closed quality assessment for historical market data.

This module is deliberately separate from scanner and alert paths until its
contract and tests are reviewed. It never infers provider entitlement,
timestamp trust, candle completion, or session-aware gap validity.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite
from typing import Any, Sequence


@dataclass(frozen=True)
class DataQualityAssessment:
    provider: str
    source_time: str | None
    received_at: str | None
    interval: str
    candle_count: int
    range_valid: bool
    gaps_valid: bool
    ohlcv_valid: bool
    timestamps_valid: bool
    completed_candles: bool
    entitlement_verified: bool
    quality_status: str
    signal_eligible: bool
    rejection_reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["rejection_reasons"] = list(self.rejection_reasons)
        return result


def _parse_aware_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def assess_historical_data_quality(
    *,
    provider: str,
    candles: Sequence[dict[str, Any]],
    interval: str,
    source_time: str | None,
    received_at: str | None,
    entitlement_verified: bool,
    timestamps_verified: bool,
    completed_candles: bool,
    gaps_valid: bool,
    expected_candle_times: Sequence[str] | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    minimum_candles: int = 55,
) -> DataQualityAssessment:
    """Assess evidence supplied by adapters; unknown evidence fails closed."""
    reasons: list[str] = []
    count = len(candles) if isinstance(candles, (list, tuple)) else 0

    if not isinstance(provider, str) or not provider.strip():
        reasons.append("provider_missing")
    if not isinstance(interval, str) or not interval.strip():
        reasons.append("interval_missing")
    if not isinstance(minimum_candles, int) or minimum_candles < 1:
        raise ValueError("minimum_candles must be a positive integer")
    if count < minimum_candles:
        reasons.append("insufficient_candles")

    parsed_source = _parse_aware_timestamp(source_time)
    parsed_received = _parse_aware_timestamp(received_at)
    if parsed_source is None:
        reasons.append("source_time_unverified")
    if parsed_received is None:
        reasons.append("received_at_invalid")
    if not timestamps_verified:
        reasons.append("timestamps_unverified")
    if not entitlement_verified:
        reasons.append("entitlement_unverified")
    if not completed_candles:
        reasons.append("candle_completion_unverified")
    if expected_candle_times is not None:
        observed = [candle.get("time") for candle in candles if isinstance(candle, dict)]
        schedule_check = validate_expected_candle_schedule(
            observed_candle_times=observed,
            expected_candle_times=expected_candle_times,
        )
        gaps_valid = schedule_check["verified"] and schedule_check["valid"]
        if not schedule_check["verified"]:
            reasons.append("expected_candle_schedule_unverified")
        elif not schedule_check["valid"]:
            reasons.append("candle_schedule_mismatch")
    if not gaps_valid:
        reasons.append("candle_gaps_unverified")

    start = _parse_aware_timestamp(start_time) if start_time is not None else None
    end = _parse_aware_timestamp(end_time) if end_time is not None else None
    range_valid = start_time is not None and end_time is not None and start is not None and end is not None and start <= end
    if not range_valid:
        reasons.append("requested_range_unverified")

    timestamps_valid = True
    ohlcv_valid = True
    previous: datetime | None = None
    if not isinstance(candles, (list, tuple)):
        timestamps_valid = False
        ohlcv_valid = False
    else:
        for index, candle in enumerate(candles):
            if not isinstance(candle, dict):
                timestamps_valid = False
                ohlcv_valid = False
                continue
            stamp = _parse_aware_timestamp(candle.get("time"))
            if stamp is None or (previous is not None and stamp <= previous):
                timestamps_valid = False
            if stamp is not None:
                previous = stamp
                if range_valid and (stamp < start or stamp > end):
                    range_valid = False
            try:
                open_, high, low, close, volume = (
                    float(candle[key]) for key in ("open", "high", "low", "close", "volume")
                )
                values = (open_, high, low, close, volume)
                valid = all(isfinite(value) for value in values)
                valid = valid and min(open_, high, low, close) > 0 and volume >= 0
                valid = valid and high >= max(open_, close, low) and low <= min(open_, close, high)
                if not valid:
                    ohlcv_valid = False
            except (KeyError, TypeError, ValueError, OverflowError):
                ohlcv_valid = False

    if not timestamps_valid:
        reasons.append("candle_timestamps_invalid")
    if not ohlcv_valid:
        reasons.append("ohlcv_invalid")
    if not range_valid and "requested_range_unverified" not in reasons:
        reasons.append("candle_outside_requested_range")

    eligible = not reasons
    return DataQualityAssessment(
        provider=provider.strip().lower() if isinstance(provider, str) else "",
        source_time=source_time,
        received_at=received_at,
        interval=interval,
        candle_count=count,
        range_valid=range_valid,
        gaps_valid=bool(gaps_valid),
        ohlcv_valid=ohlcv_valid,
        timestamps_valid=timestamps_valid,
        completed_candles=bool(completed_candles),
        entitlement_verified=bool(entitlement_verified),
        quality_status="VERIFIED" if eligible else "UNVERIFIED",
        signal_eligible=eligible,
        rejection_reasons=tuple(dict.fromkeys(reasons)),
    )


def validate_expected_candle_schedule(
    *,
    observed_candle_times: Sequence[str],
    expected_candle_times: Sequence[str],
) -> dict[str, Any]:
    """Compare observed candle starts with an externally verified session schedule.

    This function does not create a calendar or infer holidays. The caller must
    supply expected timestamps from a trusted exchange/session calendar.
    """
    def normalized(values: Sequence[str]) -> list[str] | None:
        parsed = [_parse_aware_timestamp(value) for value in values]
        if not parsed or any(value is None for value in parsed):
            return None
        utc_values = [value.astimezone(__import__("datetime").timezone.utc) for value in parsed]
        if any(current <= previous for previous, current in zip(utc_values, utc_values[1:])):
            return None
        return [value.isoformat() for value in utc_values]

    observed = normalized(observed_candle_times)
    expected = normalized(expected_candle_times)
    if observed is None or expected is None:
        return {
            "valid": False,
            "verified": False,
            "reason": "timestamps_missing_invalid_or_not_strictly_increasing",
            "missing_candle_times": [],
            "unexpected_candle_times": [],
        }

    observed_set, expected_set = set(observed), set(expected)
    missing = [stamp for stamp in expected if stamp not in observed_set]
    unexpected = [stamp for stamp in observed if stamp not in expected_set]
    return {
        "valid": not missing and not unexpected,
        "verified": True,
        "reason": None if not missing and not unexpected else "observed_schedule_does_not_match_expected",
        "missing_candle_times": missing,
        "unexpected_candle_times": unexpected,
    }
