"""Load and validate versioned exchange-calendar evidence manifests.

No network access, source discovery, or calendar inference is performed here.
Callers must supply the official source-document bytes for hash verification.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from exchange_session_range import build_expected_candle_times_from_evidence


def load_calendar_evidence_manifest(
    manifest: str | bytes | dict[str, Any],
    *,
    calendar: dict[str, Any],
    source_documents: Mapping[str, bytes],
    interval_minutes: int,
) -> dict[str, Any]:
    """Validate manifest metadata, every source hash, and complete date coverage.

    source_documents maps expected SHA-256 hex digests to the exact downloaded
    official document bytes. Hashes are verified before any schedule is returned.
    """
    try:
        if isinstance(manifest, bytes):
            data = json.loads(manifest.decode("utf-8"))
        elif isinstance(manifest, str):
            data = json.loads(manifest)
        elif isinstance(manifest, dict):
            data = manifest
        else:
            raise TypeError("manifest_type_invalid")
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "manifest_parse_failed", "detail": str(exc),
                "expected_candle_times": []}

    if not isinstance(data, dict):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "manifest_object_invalid", "expected_candle_times": []}

    if not isinstance(source_documents, Mapping):
        return {"status": "UNKNOWN", "verified": False,
                "reason": "source_documents_invalid", "expected_candle_times": []}
    normalized_documents: dict[str, bytes] = {}
    for key, value in source_documents.items():
        if not isinstance(key, str):
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "source_document_digest_invalid", "expected_candle_times": []}
        normalized_key = key.lower()
        if normalized_key in normalized_documents and normalized_documents[normalized_key] != value:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "source_document_digest_ambiguous", "expected_candle_times": []}
        normalized_documents[normalized_key] = value

    required = ("manifest_version", "exchange", "segment", "calendar_version",
                "start_date", "end_date", "date_evidence")
    missing = [key for key in required if key not in data]
    if missing:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "manifest_fields_missing", "missing_fields": missing,
                "expected_candle_times": []}
    if data.get("manifest_version") != 1:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "manifest_version_unsupported", "expected_candle_times": []}
    records = data.get("date_evidence")
    if not isinstance(records, list) or not records:
        return {"status": "UNKNOWN", "verified": False,
                "reason": "date_evidence_missing", "expected_candle_times": []}

    for record in records:
        if not isinstance(record, dict):
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "date_evidence_invalid", "expected_candle_times": []}
        if record.get("exchange") != data["exchange"] or record.get("segment") != data["segment"]:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "manifest_scope_mismatch", "expected_candle_times": []}
        if record.get("calendar_version") != data["calendar_version"]:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "manifest_calendar_version_mismatch",
                    "expected_candle_times": []}
        digest = record.get("source_sha256")
        if not isinstance(digest, str) or digest.lower() not in normalized_documents:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "source_document_bytes_missing",
                    "source_reference": record.get("source_reference"),
                    "expected_candle_times": []}
        raw = normalized_documents[digest.lower()]
        if not isinstance(raw, bytes) or not raw:
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "source_document_bytes_invalid",
                    "source_reference": record.get("source_reference"),
                    "expected_candle_times": []}
        actual = hashlib.sha256(raw).hexdigest()
        if actual.lower() != digest.lower():
            return {"status": "UNKNOWN", "verified": False,
                    "reason": "source_document_hash_mismatch",
                    "source_reference": record.get("source_reference"),
                    "expected_candle_times": []}

    result = build_expected_candle_times_from_evidence(
        calendar=calendar,
        exchange=data["exchange"],
        segment=data["segment"],
        start_date=data["start_date"],
        end_date=data["end_date"],
        date_evidence=records,
        interval_minutes=interval_minutes,
    )
    if not result.get("verified"):
        return result
    return {**result, "manifest_version": data["manifest_version"],
            "manifest_verified": True}



def assess_historical_data_with_manifest(
    *,
    manifest: str | bytes | dict[str, Any],
    calendar: dict[str, Any],
    source_documents: Mapping[str, bytes],
    interval_minutes: int,
    provider: str,
    candles: list[dict[str, Any]],
    interval: str,
    source_time: str | None,
    received_at: str | None,
    entitlement_verified: bool,
    timestamps_verified: bool,
    completed_candles: bool,
    start_time: str,
    end_time: str,
    minimum_candles: int = 55,
) -> dict[str, Any]:
    """Apply manifest-backed session schedule and the shared quality contract.

    A failed manifest returns no assessment and cannot be used to authorize a
    scanner signal. Provider entitlement, timestamp trust and completion still
    require independent explicit evidence.
    """
    from data_quality import assess_historical_data_quality

    schedule = load_calendar_evidence_manifest(
        manifest,
        calendar=calendar,
        source_documents=source_documents,
        interval_minutes=interval_minutes,
    )
    if not schedule.get("verified"):
        return {
            "signal_eligible": False,
            "quality_status": "UNVERIFIED",
            "reason": "calendar_manifest_unverified",
            "calendar": schedule,
            "assessment": None,
        }
    assessment = assess_historical_data_quality(
        provider=provider,
        candles=candles,
        interval=interval,
        source_time=source_time,
        received_at=received_at,
        entitlement_verified=entitlement_verified,
        timestamps_verified=timestamps_verified,
        completed_candles=completed_candles,
        gaps_valid=False,
        expected_candle_times=schedule["expected_candle_times"],
        start_time=start_time,
        end_time=end_time,
        minimum_candles=minimum_candles,
    )
    return {
        "signal_eligible": assessment.signal_eligible,
        "quality_status": assessment.quality_status,
        "reason": None if assessment.signal_eligible else "historical_data_quality_failed",
        "calendar": schedule,
        "assessment": assessment.to_dict(),
    }
