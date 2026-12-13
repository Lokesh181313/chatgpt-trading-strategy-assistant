"""Build expected candle starts from explicitly verified exchange sessions.

This module does not infer weekdays, holidays, or special sessions. Session
windows must come from an authoritative exchange calendar or notice.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Sequence


def build_expected_candle_times(
    *,
    session_windows: Sequence[dict[str, str]],
    interval_minutes: int,
) -> list[str]:
    """Generate candle-start timestamps for supplied [open, close) windows."""
    if not isinstance(interval_minutes, int) or isinstance(interval_minutes, bool) or interval_minutes <= 0:
        raise ValueError("interval_minutes must be a positive integer")

    expected: list[datetime] = []
    for window in session_windows:
        if not isinstance(window, dict):
            raise ValueError("Each session window must be a mapping.")
        try:
            start = datetime.fromisoformat(window["open"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(window["close"].replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Session windows require valid ISO open and close timestamps.") from exc
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Session window timestamps must include timezone offsets.")
        start = start.astimezone(timezone.utc)
        end = end.astimezone(timezone.utc)
        if end <= start:
            raise ValueError("Session close must be after session open.")
        duration_seconds = (end - start).total_seconds()
        step_seconds = interval_minutes * 60
        if duration_seconds % step_seconds:
            raise ValueError("Session duration must be divisible by the candle interval.")
        cursor = start
        while cursor < end:
            expected.append(cursor)
            cursor += timedelta(seconds=step_seconds)

    expected.sort()
    if any(current <= previous for previous, current in zip(expected, expected[1:])):
        raise ValueError("Session windows overlap or duplicate candle starts.")
    return [stamp.isoformat() for stamp in expected]


def resolve_calendar_date(*, calendar: dict[str, Any], segment: str, session_date: str) -> dict[str, Any]:
    """Resolve only dates explicitly covered by a versioned calendar fixture.

    Unknown dates return UNKNOWN; this function never infers weekdays or
    assumes that an unlisted date is a trading day.
    """
    segments = calendar.get("segments") if isinstance(calendar, dict) else None
    config = segments.get(segment) if isinstance(segments, dict) else None
    if not isinstance(config, dict):
        return {"status": "UNKNOWN", "session_windows": [], "reason": "segment_calendar_not_available"}
    holidays = config.get("full_day_holidays", [])
    if session_date in holidays:
        return {"status": "CLOSED", "session_windows": [], "reason": "official_full_day_holiday"}
    for special in config.get("special_sessions", []):
        if special.get("date") == session_date:
            return {"status": "SPECIAL_SESSION", "session_windows": special.get("sessions", []), "reason": "official_special_session"}
    return {"status": "UNKNOWN", "session_windows": [], "reason": "date_not_explicitly_covered"}


def resolve_regular_session_windows(
    *, calendar: dict[str, Any], segment: str, profile: str, trading_day_verified: bool
) -> dict[str, Any]:
    """Resolve a regular session only when the caller verifies the date is tradable.

    Profile selection is explicit (for example INDEX_DERIVATIVES_EXPIRY).
    This helper does not infer weekdays, expiry dates, or product classes.
    """
    if trading_day_verified is not True:
        return {"status": "UNKNOWN", "session_windows": [], "reason": "trading_day_not_verified"}
    segments = calendar.get("segments") if isinstance(calendar, dict) else None
    config = segments.get(segment) if isinstance(segments, dict) else None
    profiles = config.get("regular_session_profiles") if isinstance(config, dict) else None
    windows = profiles.get(profile) if isinstance(profiles, dict) else None
    if not isinstance(windows, list) or not windows:
        return {"status": "UNKNOWN", "session_windows": [], "reason": "session_profile_not_available"}
    return {"status": "REGULAR_SESSION", "session_windows": windows, "reason": "explicit_profile_and_trading_day_verified"}
