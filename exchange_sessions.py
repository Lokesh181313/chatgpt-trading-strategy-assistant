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
