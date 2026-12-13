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


    def test_manifest_schedule_does_not_override_missing_entitlement(self):
        from calendar_evidence_manifest import assess_historical_data_with_manifest
        from exchange_session_range import build_expected_candle_times_for_date
        schedule = build_expected_candle_times_for_date(
            calendar=self.calendar, segment="NSE_CM",
            session_date="2026-12-24", interval_minutes=5,
            trading_day_verified=True, profile="NON_CAS_EQUITY")
        candles = [{
            "time": stamp, "open": 100, "high": 101,
            "low": 99, "close": 100.5, "volume": 1000
        } for stamp in schedule["expected_candle_times"]]
        result = assess_historical_data_with_manifest(
            manifest=self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document},
            interval_minutes=5, provider="fyers", candles=candles,
            interval="5minute", source_time="2026-12-24T15:25:00+05:30",
            received_at="2026-12-24T15:31:00+05:30",
            entitlement_verified=False, timestamps_verified=True,
            completed_candles=True,
            start_time="2026-12-24T09:15:00+05:30",
            end_time="2026-12-24T15:30:00+05:30")
        self.assertTrue(result["calendar"]["verified"])
        self.assertFalse(result["signal_eligible"])
        self.assertIn("entitlement_unverified",
                      result["assessment"]["rejection_reasons"])

    def test_invalid_manifest_cannot_produce_quality_assessment(self):
        from calendar_evidence_manifest import assess_historical_data_with_manifest
        result = assess_historical_data_with_manifest(
            manifest=self.manifest, calendar=self.calendar,
            source_documents={}, interval_minutes=5,
            provider="fyers", candles=[], interval="5minute",
            source_time=None, received_at=None, entitlement_verified=False,
            timestamps_verified=False, completed_candles=False,
            start_time="2026-12-24T09:15:00+05:30",
            end_time="2026-12-24T15:30:00+05:30")
        self.assertFalse(result["signal_eligible"])
        self.assertIsNone(result["assessment"])
        self.assertEqual(result["reason"], "calendar_manifest_unverified")


    def test_uppercase_manifest_digest_matches_lowercase_document_key(self):
        manifest = json.loads(json.dumps(self.manifest))
        manifest["date_evidence"][0]["source_sha256"] = self.digest.upper()
        manifest["date_evidence"][1]["source_sha256"] = self.digest.upper()
        result = load_calendar_evidence_manifest(
            manifest, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertTrue(result["verified"])
        self.assertEqual(len(result["expected_candle_times"]), 75)


    def test_all_explicit_evidence_allows_synthetic_dataset(self):
        from calendar_evidence_manifest import assess_historical_data_with_manifest
        schedule = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        self.assertTrue(schedule["verified"])
        stamps = schedule["expected_candle_times"]
        candles = [{
            "time": stamp, "open": 100, "high": 101,
            "low": 99, "close": 100.5, "volume": 1000
        } for stamp in stamps]
        result = assess_historical_data_with_manifest(
            manifest=self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document},
            interval_minutes=5, provider="fyers", candles=candles,
            interval="5minute", source_time=stamps[-1],
            received_at="2026-12-24T15:31:00+05:30",
            entitlement_verified=True, timestamps_verified=True,
            completed_candles=True,
            start_time="2026-12-24T09:15:00+05:30",
            end_time="2026-12-24T15:30:00+05:30")
        self.assertTrue(result["signal_eligible"])
        self.assertEqual(result["quality_status"], "VERIFIED")
        self.assertEqual(result["assessment"]["candle_count"], 75)
        self.assertEqual(result["assessment"]["rejection_reasons"], [])


    def test_missing_expected_candle_is_rejected_by_manifest_assessment(self):
        from calendar_evidence_manifest import assess_historical_data_with_manifest
        schedule = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        stamps = schedule["expected_candle_times"]
        candles = [{
            "time": stamp, "open": 100, "high": 101,
            "low": 99, "close": 100.5, "volume": 1000
        } for stamp in stamps if stamp != stamps[10]]
        result = assess_historical_data_with_manifest(
            manifest=self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document},
            interval_minutes=5, provider="fyers", candles=candles,
            interval="5minute", source_time=stamps[-1],
            received_at="2026-12-24T15:31:00+05:30",
            entitlement_verified=True, timestamps_verified=True,
            completed_candles=True,
            start_time="2026-12-24T09:15:00+05:30",
            end_time="2026-12-24T15:30:00+05:30")
        self.assertFalse(result["signal_eligible"])
        self.assertIn("candle_schedule_mismatch",
                      result["assessment"]["rejection_reasons"])
        self.assertFalse(result["assessment"]["gaps_valid"])

    def test_unexpected_1530_five_minute_candle_is_rejected(self):
        from calendar_evidence_manifest import assess_historical_data_with_manifest
        schedule = load_calendar_evidence_manifest(
            self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document}, interval_minutes=5)
        stamps = schedule["expected_candle_times"]
        candles = [{
            "time": stamp, "open": 100, "high": 101,
            "low": 99, "close": 100.5, "volume": 1000
        } for stamp in stamps]
        candles.append({
            "time": "2026-12-24T15:30:00+05:30",
            "open": 100, "high": 101, "low": 99,
            "close": 100.5, "volume": 1000
        })
        result = assess_historical_data_with_manifest(
            manifest=self.manifest, calendar=self.calendar,
            source_documents={self.digest: self.document},
            interval_minutes=5, provider="fyers", candles=candles,
            interval="5minute", source_time="2026-12-24T15:30:00+05:30",
            received_at="2026-12-24T15:31:00+05:30",
            entitlement_verified=True, timestamps_verified=True,
            completed_candles=True,
            start_time="2026-12-24T09:15:00+05:30",
            end_time="2026-12-24T15:30:00+05:30")
        self.assertFalse(result["signal_eligible"])
        self.assertIn("candle_schedule_mismatch",
                      result["assessment"]["rejection_reasons"])
        self.assertFalse(result["assessment"]["gaps_valid"])



if __name__ == "__main__":
    unittest.main()
