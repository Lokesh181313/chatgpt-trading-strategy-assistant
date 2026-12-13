"""Build multi-date candle schedules from explicit per-date exchange evidence.

The caller supplies every date in the requested range and independently
verified trading-day/profile evidence. This module never infers weekdays,
holidays, expiry status, or omitted dates.
"""
from __future__ import annotations

from typing import Any, Sequence

from exchange_sessions import build_expected_candle_times_for_date


def build_expected_candle_times_for_range(
    *,
    calendar: dict[str, Any],
    segment: str,
    date_evidence: Sequence[dict[str, Any]],
    interval_minutes: int,
) -> dict[str, Any]:
    """Combine date schedules; fail closed if any supplied date is UNKNOWN.

    Each item must contain session_date, trading_day_verified, and, for
    regular sessions, an explicit profile. Special sessions may supply
    security_group. The caller is responsible for supplying all dates in
    the requested range and for verifying their status from trusted sources.
    """
    if not isinstance(date_evidence, (list, tuple)) or not date_evidence:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "date_evidence_missing", "expected_candle_times": []}

    seen: set[str] = set()
    combined: list[str] = []
    date_results: list[dict[str, Any]] = []
    for evidence in date_evidence:
        if not isinstance(evidence, dict):
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "date_evidence_invalid", "expected_candle_times": []}
        session_date = evidence.get("session_date")
        if not isinstance(session_date, str) or not session_date:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "session_date_missing", "expected_candle_times": []}
        if session_date in seen:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "duplicate_session_date", "expected_candle_times": []}
        seen.add(session_date)
        result = build_expected_candle_times_for_date(
            calendar=calendar,
            segment=segment,
            session_date=session_date,
            interval_minutes=interval_minutes,
            trading_day_verified=evidence.get("trading_day_verified") is True,
            profile=evidence.get("profile"),
            security_group=evidence.get("security_group"),
        )
        date_results.append({"session_date": session_date, **result})
        if result.get("status") == "UNKNOWN":
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "one_or_more_dates_unverified",
                    "expected_candle_times": [], "date_results": date_results}
        combined.extend(result.get("expected_candle_times", []))

    combined.sort()
    if len(combined) != len(set(combined)):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "overlapping_or_duplicate_range_schedule",
                "expected_candle_times": [], "date_results": date_results}
    return {
        "status": "VERIFIED",
        "verified": True,
        "reason": "all_explicit_dates_resolved",
        "expected_candle_times": combined,
        "date_results": date_results,
    }
