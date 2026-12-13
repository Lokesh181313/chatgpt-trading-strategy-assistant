import hashlib
import json
import unittest
from pathlib import Path

from calendar_evidence_manifest import load_calendar_evidence_manifest


class CalendarEvidenceManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "calendar_data" / "nse_2026.json"
        cls.calendar = json.loads(path.read_text(encoding="utf-8"))

    def setUp(self):
        self.document = b"reviewed official exchange circular bytes"
        self.digest = hashlib.sha256(self.document).hexdigest()
        common = {
            "exchange": "NSE", "segment": "NSE_CM",
            "calendar_version": "NSE-2026-v1",
            "source_url": "https://www.nseindia.com/example-circular.pdf",
            "source_reference": "NSE/CMTR/EXAMPLE",
            "source_sha256": self.digest,
            "source_published_at": "2025-12-12T10:00:00+05:30",
            "verified_at": "2026-12-13T10:00:00+05:30",
        }
        self.manifest = {
            "manifest_version": 1, "exchange": "NSE", "segment": "NSE_CM",
            "calendar_version": "NSE-2026-v1",
            "start_date": "2026-12-24", "end_date": "2026-12-25",
            "date_evidence": [
                {**common, "session_date": "2026-12-24", "status": "OPEN",
                 "trading_day_verified": True, "session_profile": "NON_CAS_EQUITY",
                 "instrument_classification": "CASH_NON_CAS"},
                {**common, "session_date": "2026-12-25", "status": "CLOSED",
                 "closure_type": "FULL_DAY"},
            ],
        }

    def test_valid_manifest_verifies_document_hashes_and_full_range(self):
        result = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertTrue(result["verified"])
        self.assertTrue(result["manifest_verified"])
        self.assertEqual(len(result["expected_candle_times"]), 75)

    def test_missing_document_bytes_fails_closed(self):
        result = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={}, interval_minutes=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "source_document_bytes_missing")
        self.assertEqual(result["expected_candle_times"], [])

    def test_tampered_document_fails_hash_check(self):
        result = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={self.digest: b"different document bytes"},
            interval_minutes=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "source_document_hash_mismatch")

    def test_missing_date_or_mixed_scope_fails_closed(self):
        incomplete = dict(self.manifest, date_evidence=self.manifest["date_evidence"][:1])
        result = load_calendar_evidence_manifest(
            incomplete, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "date_evidence_range_incomplete_or_out_of_range")

        wrong = json.loads(json.dumps(self.manifest))
        wrong["date_evidence"][0]["segment"] = "NSE_FO"
        result = load_calendar_evidence_manifest(
            wrong, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "manifest_scope_mismatch")

    def test_invalid_json_and_unsupported_version_fail_closed(self):
        invalid = load_calendar_evidence_manifest(
            "{bad json", calendar=self.calendar, source_documents={}, interval_minutes=5)
        self.assertFalse(invalid["verified"])
        self.assertEqual(invalid["reason"], "manifest_parse_failed")
        unsupported = dict(self.manifest, manifest_version=2)
        result = load_calendar_evidence_manifest(
            unsupported, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "manifest_version_unsupported")


if __name__ == "__main__":
    unittest.main()
