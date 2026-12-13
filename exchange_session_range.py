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


def build_expected_candle_times_from_evidence(
    *,
    calendar: dict[str, Any],
    exchange: str,
    segment: str,
    start_date: str,
    end_date: str,
    date_evidence: Sequence[dict[str, Any]],
    interval_minutes: int,
) -> dict[str, Any]:
    """Build a schedule only when validated evidence covers every date inclusively.

    Every calendar date, including weekends and closures, needs its own
    provenance-backed record. This function never infers a closed weekend.
    """
    from datetime import date, timedelta
    from calendar_evidence import validate_calendar_evidence
    from exchange_sessions import build_expected_candle_times

    try:
        first = date.fromisoformat(start_date)
        last = date.fromisoformat(end_date)
    except (TypeError, ValueError):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "requested_date_range_invalid", "expected_candle_times": []}
    if last < first:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "requested_date_range_reversed", "expected_candle_times": []}
    if not isinstance(date_evidence, (list, tuple)):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "date_evidence_invalid", "expected_candle_times": []}

    expected_dates = []
    cursor = first
    while cursor <= last:
        expected_dates.append(cursor.isoformat())
        cursor += timedelta(days=1)

    records = {}
    for record in date_evidence:
        if not isinstance(record, dict):
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "date_evidence_invalid", "expected_candle_times": []}
        day = record.get("session_date")
        if day in records:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "duplicate_session_date", "expected_candle_times": []}
        records[day] = record

    if set(records) != set(expected_dates):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "date_evidence_range_incomplete_or_out_of_range",
                "missing_dates": sorted(set(expected_dates) - set(records)),
                "unexpected_dates": sorted(set(records) - set(expected_dates)),
                "expected_candle_times": []}

    combined = []
    date_results = []
    calendar_version = None
    for day in expected_dates:
        record = records[day]
        checked = validate_calendar_evidence(record)
        if not checked["valid"]:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "calendar_evidence_invalid", "session_date": day,
                    "validation_reasons": checked["reasons"],
                    "expected_candle_times": [], "date_results": date_results}
        if record["exchange"] != exchange or record["segment"] != segment:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "calendar_evidence_scope_mismatch",
                    "session_date": day, "expected_candle_times": []}
        if calendar_version is None:
            calendar_version = record["calendar_version"]
        elif record["calendar_version"] != calendar_version:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "calendar_version_mismatch",
                    "session_date": day, "expected_candle_times": []}

        status = record["status"]
        if status == "CLOSED":
            result = {"status": "CLOSED", "expected_candle_times": [],
                      "reason": "explicit_verified_full_day_closure"}
        elif status == "OPEN":
            result = build_expected_candle_times_for_date(
                calendar=calendar, segment=segment, session_date=day,
                interval_minutes=interval_minutes, trading_day_verified=True,
                profile=record["session_profile"],
            )
            if result.get("status") != "REGULAR_SESSION":
                return {"status": "UNKNOWN", "verified": False,
                        "reason": "open_session_profile_unavailable",
                        "session_date": day, "expected_candle_times": []}
        else:  # SPECIAL_SESSION
            try:
                times = build_expected_candle_times(
                    session_windows=record["session_windows"],
                    interval_minutes=interval_minutes,
                )
            except (KeyError, TypeError, ValueError):
                return {"status": "UNKNOWN", "verified": False,
                        "reason": "special_session_schedule_invalid",
                        "session_date": day, "expected_candle_times": []}
            result = {"status": "SPECIAL_SESSION",
                      "expected_candle_times": times,
                      "reason": "explicit_verified_special_session"}
        date_results.append({"session_date": day, **result})
        combined.extend(result.get("expected_candle_times", []))

    combined.sort()
    if len(combined) != len(set(combined)):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "overlapping_or_duplicate_range_schedule",
                "expected_candle_times": []}
    return {"status": "VERIFIED", "verified": True,
            "reason": "complete_provenance_backed_date_range",
            "calendar_version": calendar_version,
            "expected_candle_times": combined, "date_results": date_results}
