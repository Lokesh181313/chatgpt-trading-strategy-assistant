"""Strict contract for provenance-backed exchange calendar evidence.

This validates supplied evidence; it does not fetch, authenticate, or infer
exchange notices, trading days, expiry status, or instrument classifications.
"""
from __future__ import annotations

from datetime import datetime, date
import re
from urllib.parse import urlsplit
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
                     "source_url", "source_reference", "source_sha256")
    reasons = [f"{key}_missing" for key in required_text
               if not isinstance(record.get(key), str) or not record[key].strip()]

    source_url = record.get("source_url")
    if isinstance(source_url, str) and source_url.strip():
        try:
            parsed_url = urlsplit(source_url)
            host = (parsed_url.hostname or "").lower()
            official_host = (
                host == "nseindia.com" or host.endswith(".nseindia.com")
                or host == "bseindia.com" or host.endswith(".bseindia.com")
            )
            if parsed_url.scheme != "https":
                reasons.append("source_url_not_https")
            if not official_host:
                reasons.append("source_host_not_official_exchange_domain")
        except ValueError:
            reasons.append("source_url_invalid")

    session_date = record.get("session_date")
    if isinstance(session_date, str) and session_date.strip():
        try:
            date.fromisoformat(session_date)
        except ValueError:
            reasons.append("session_date_invalid")

    source_hash = record.get("source_sha256")
    if isinstance(source_hash, str) and source_hash.strip():
        if re.fullmatch(r"[0-9a-fA-F]{64}", source_hash) is None:
            reasons.append("source_sha256_invalid")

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


def create_calendar_evidence_record(
    *,
    exchange: str,
    segment: str,
    session_date: str,
    calendar_version: str,
    source_url: str,
    source_reference: str,
    source_published_at: str,
    verified_at: str,
    status: str,
    source_document_bytes: bytes,
    trading_day_verified: bool | None = None,
    session_profile: str | None = None,
    instrument_classification: str | None = None,
    closure_type: str | None = None,
    session_windows: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Create a record whose document hash is computed from supplied bytes.

    The caller must obtain the bytes from the cited official source. This
    helper does not download documents or independently authenticate notices.
    """
    import hashlib

    if not isinstance(source_document_bytes, bytes) or not source_document_bytes:
        return {"valid": False, "status": "UNKNOWN",
                "reasons": ["source_document_bytes_missing"], "evidence": None}
    record: dict[str, Any] = {
        "exchange": exchange,
        "segment": segment,
        "session_date": session_date,
        "calendar_version": calendar_version,
        "source_url": source_url,
        "source_reference": source_reference,
        "source_sha256": hashlib.sha256(source_document_bytes).hexdigest(),
        "source_published_at": source_published_at,
        "verified_at": verified_at,
        "status": status,
    }
    optional = {
        "trading_day_verified": trading_day_verified,
        "session_profile": session_profile,
        "instrument_classification": instrument_classification,
        "closure_type": closure_type,
        "session_windows": session_windows,
    }
    record.update({key: value for key, value in optional.items() if value is not None})
    return validate_calendar_evidence(record)
