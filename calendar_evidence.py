"""Strict contract for provenance-backed exchange calendar evidence.

This validates supplied evidence; it does not fetch, authenticate, or infer
exchange notices, trading days, expiry status, or instrument classifications.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any


VALID_STATUSES = {"OPEN", "CLOSED", "SPECIAL_SESSION", "UNKNOWN"}


def _aware_iso(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def validate_calendar_evidence(record: dict[str, Any]) -> dict[str, Any]:
    """Return normalized validation result; invalid/unknown evidence fails closed."""
    if not isinstance(record, dict):
        return {"valid": False, "status": "UNKNOWN", "reasons": ["record_invalid"]}

    required_text = ("exchange", "segment", "session_date", "calendar_version",
                     "source_url", "source_reference")
    reasons = [f"{key}_missing" for key in required_text
               if not isinstance(record.get(key), str) or not record[key].strip()]

    source_url = record.get("source_url")
    if isinstance(source_url, str) and source_url.strip():
        if not source_url.startswith("https://"):
            reasons.append("source_url_not_https")

    for key in ("source_published_at", "verified_at"):
        if not _aware_iso(record.get(key)):
            reasons.append(f"{key}_invalid")

    status = record.get("status")
    if status not in VALID_STATUSES:
        reasons.append("status_invalid")
        status = "UNKNOWN"

    if status == "OPEN":
        if record.get("trading_day_verified") is not True:
            reasons.append("trading_day_not_verified")
        if not isinstance(record.get("session_profile"), str) or not record["session_profile"].strip():
            reasons.append("session_profile_missing")
        if not isinstance(record.get("instrument_classification"), str) or not record["instrument_classification"].strip():
            reasons.append("instrument_classification_missing")
    elif status == "SPECIAL_SESSION":
        windows = record.get("session_windows")
        if not isinstance(windows, list) or not windows:
            reasons.append("special_session_windows_missing")
        elif any(not isinstance(w, dict) or not _aware_iso(w.get("open")) or
                 not _aware_iso(w.get("close")) for w in windows):
            reasons.append("special_session_windows_invalid")
    elif status == "CLOSED":
        if record.get("closure_type") != "FULL_DAY":
            reasons.append("closure_type_unverified")
    else:
        reasons.append("calendar_status_unknown")

    valid = not reasons
    return {
        "valid": valid,
        "status": status if valid else "UNKNOWN",
        "reasons": reasons,
        "evidence": dict(record) if valid else None,
    }
