import unittest

from calendar_evidence import validate_calendar_evidence


class CalendarEvidenceContractTests(unittest.TestCase):
    def setUp(self):
        self.base = {
            "exchange": "NSE",
            "segment": "NSE_CM",
            "session_date": "2026-12-14",
            "calendar_version": "NSE-2026-v1",
            "source_url": "https://www.nseindia.com/example-circular.pdf",
            "source_reference": "NSE/CMTR/EXAMPLE",
            "source_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "source_published_at": "2025-12-12T10:00:00+05:30",
            "verified_at": "2026-12-13T10:00:00+05:30",
            "status": "OPEN",
            "trading_day_verified": True,
            "session_profile": "NON_CAS_EQUITY",
            "instrument_classification": "CASH_NON_CAS",
        }

    def test_valid_open_day_requires_profile_and_instrument_classification(self):
        result = validate_calendar_evidence(self.base)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "OPEN")

    def test_open_day_without_trading_day_verification_fails_closed(self):
        record = dict(self.base, trading_day_verified=False)
        result = validate_calendar_evidence(record)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIn("trading_day_not_verified", result["reasons"])

    def test_missing_profile_or_instrument_classification_fails_closed(self):
        record = dict(self.base)
        record.pop("session_profile")
        record.pop("instrument_classification")
        result = validate_calendar_evidence(record)
        self.assertFalse(result["valid"])
        self.assertIn("session_profile_missing", result["reasons"])
        self.assertIn("instrument_classification_missing", result["reasons"])

    def test_closed_day_requires_explicit_full_day_closure(self):
        valid = validate_calendar_evidence(dict(
            self.base, status="CLOSED", closure_type="FULL_DAY"
        ))
        invalid = validate_calendar_evidence(dict(
            self.base, status="CLOSED"
        ))
        self.assertTrue(valid["valid"])
        self.assertFalse(invalid["valid"])

    def test_special_session_requires_explicit_aware_windows(self):
        valid = validate_calendar_evidence(dict(
            self.base, status="SPECIAL_SESSION",
            session_windows=[{
                "open": "2026-11-08T14:20:00+05:30",
                "close": "2026-11-08T15:15:00+05:30",
            }],
        ))
        invalid = validate_calendar_evidence(dict(
            self.base, status="SPECIAL_SESSION",
            session_windows=[{"open": "2026-11-08T14:20:00"}],
        ))
        self.assertTrue(valid["valid"])
        self.assertFalse(invalid["valid"])

    def test_unknown_date_and_untrusted_source_fail_closed(self):
        unknown = validate_calendar_evidence(dict(self.base, status="UNKNOWN"))
        insecure = validate_calendar_evidence(dict(
            self.base, source_url="http://example.com/circular"
        ))
        self.assertFalse(unknown["valid"])
        self.assertIn("calendar_status_unknown", unknown["reasons"])
        self.assertFalse(insecure["valid"])
        self.assertIn("source_url_not_https", insecure["reasons"])

    def test_naive_provenance_timestamps_fail_closed(self):
        result = validate_calendar_evidence(dict(
            self.base, verified_at="2026-12-13T10:00:00"
        ))
        self.assertFalse(result["valid"])
        self.assertIn("verified_at_invalid", result["reasons"])


    def test_record_factory_hashes_actual_document_bytes(self):
        from calendar_evidence import create_calendar_evidence_record
        import hashlib
        payload = b"official exchange circular test bytes"
        result = create_calendar_evidence_record(
            exchange="NSE", segment="NSE_CM", session_date="2026-12-14",
            calendar_version="NSE-2026-v1",
            source_url="https://www.nseindia.com/example-circular.pdf",
            source_reference="NSE/CMTR/EXAMPLE",
            source_published_at="2025-12-12T10:00:00+05:30",
            verified_at="2026-12-13T10:00:00+05:30",
            status="OPEN", source_document_bytes=payload,
            trading_day_verified=True, session_profile="NON_CAS_EQUITY",
            instrument_classification="CASH_NON_CAS",
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["evidence"]["source_sha256"],
                         hashlib.sha256(payload).hexdigest())

    def test_record_factory_rejects_missing_document_bytes(self):
        from calendar_evidence import create_calendar_evidence_record
        result = create_calendar_evidence_record(
            exchange="NSE", segment="NSE_CM", session_date="2026-12-14",
            calendar_version="NSE-2026-v1",
            source_url="https://www.nseindia.com/example-circular.pdf",
            source_reference="NSE/CMTR/EXAMPLE",
            source_published_at="2025-12-12T10:00:00+05:30",
            verified_at="2026-12-13T10:00:00+05:30",
            status="OPEN", source_document_bytes=b"",
        )
        self.assertFalse(result["valid"])
        self.assertIn("source_document_bytes_missing", result["reasons"])


if __name__ == "__main__":
    unittest.main()
