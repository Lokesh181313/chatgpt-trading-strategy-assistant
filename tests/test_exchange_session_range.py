import json
import unittest
from pathlib import Path

from exchange_session_range import build_expected_candle_times_for_range


class MultiDateSessionScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "calendar_data" / "nse_2026.json"
        cls.calendar = json.loads(path.read_text(encoding="utf-8"))

    def test_combines_explicit_regular_days_and_skips_explicit_holiday(self):
        result = build_expected_candle_times_for_range(
            calendar=self.calendar,
            segment="NSE_CM",
            interval_minutes=5,
            date_evidence=[
                {"session_date": "2026-12-24", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
                {"session_date": "2026-12-25", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
                {"session_date": "2026-12-28", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
            ],
        )
        self.assertTrue(result["verified"])
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(len(result["expected_candle_times"]), 150)
        self.assertEqual(result["date_results"][1]["status"], "CLOSED")

    def test_any_unknown_date_fails_closed_without_partial_schedule(self):
        result = build_expected_candle_times_for_range(
            calendar=self.calendar,
            segment="NSE_CM",
            interval_minutes=5,
            date_evidence=[
                {"session_date": "2026-12-24", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
                {"session_date": "2027-01-04", "trading_day_verified": False,
                 "profile": "NON_CAS_EQUITY"},
            ],
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["expected_candle_times"], [])
        self.assertEqual(result["reason"], "one_or_more_dates_unverified")

    def test_missing_or_duplicate_date_evidence_fails_closed(self):
        missing = build_expected_candle_times_for_range(
            calendar=self.calendar, segment="NSE_CM",
            date_evidence=[], interval_minutes=5,
        )
        duplicate = build_expected_candle_times_for_range(
            calendar=self.calendar, segment="NSE_CM", interval_minutes=5,
            date_evidence=[
                {"session_date": "2026-12-24", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
                {"session_date": "2026-12-24", "trading_day_verified": True,
                 "profile": "NON_CAS_EQUITY"},
            ],
        )
        self.assertFalse(missing["verified"])
        self.assertEqual(duplicate["reason"], "duplicate_session_date")
        self.assertEqual(duplicate["expected_candle_times"], [])


    def _evidence(self, day, status="OPEN"):
        base = {
            "exchange": "NSE", "segment": "NSE_CM", "session_date": day,
            "calendar_version": "NSE-2026-v1",
            "source_url": "https://www.nseindia.com/example-circular.pdf",
            "source_reference": "NSE/CMTR/EXAMPLE",\n            "source_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
            "source_published_at": "2025-12-12T10:00:00+05:30",
            "verified_at": "2026-12-13T10:00:00+05:30",
            "status": status,
        }
        if status == "OPEN":
            base.update(trading_day_verified=True,
                        session_profile="NON_CAS_EQUITY",
                        instrument_classification="CASH_NON_CAS")
        elif status == "CLOSED":
            base["closure_type"] = "FULL_DAY"
        return base

    def test_provenance_builder_requires_every_date_inclusive(self):
        from exchange_session_range import build_expected_candle_times_from_evidence
        complete = build_expected_candle_times_from_evidence(
            calendar=self.calendar, exchange="NSE", segment="NSE_CM",
            start_date="2026-12-24", end_date="2026-12-26",
            interval_minutes=5,
            date_evidence=[
                self._evidence("2026-12-24"),
                self._evidence("2026-12-25", "CLOSED"),
                self._evidence("2026-12-26", "CLOSED"),
            ],
        )
        self.assertTrue(complete["verified"])
        self.assertEqual(len(complete["expected_candle_times"]), 75)

        missing = build_expected_candle_times_from_evidence(
            calendar=self.calendar, exchange="NSE", segment="NSE_CM",
            start_date="2026-12-24", end_date="2026-12-26",
            interval_minutes=5,
            date_evidence=[self._evidence("2026-12-24"),
                           self._evidence("2026-12-26", "CLOSED")],
        )
        self.assertFalse(missing["verified"])
        self.assertEqual(missing["reason"], "date_evidence_range_incomplete_or_out_of_range")
        self.assertEqual(missing["expected_candle_times"], [])

    def test_provenance_builder_rejects_scope_version_and_unverified_records(self):
        from exchange_session_range import build_expected_candle_times_from_evidence
        wrong_scope = self._evidence("2026-12-24")
        wrong_scope["segment"] = "NSE_FO"
        result = build_expected_candle_times_from_evidence(
            calendar=self.calendar, exchange="NSE", segment="NSE_CM",
            start_date="2026-12-24", end_date="2026-12-24",
            interval_minutes=5, date_evidence=[wrong_scope],
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "calendar_evidence_scope_mismatch")

        unverified = self._evidence("2026-12-24")
        unverified["trading_day_verified"] = False
        result = build_expected_candle_times_from_evidence(
            calendar=self.calendar, exchange="NSE", segment="NSE_CM",
            start_date="2026-12-24", end_date="2026-12-24",
            interval_minutes=5, date_evidence=[unverified],
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "calendar_evidence_invalid")

    def test_provenance_builder_rejects_mixed_calendar_versions(self):
        from exchange_session_range import build_expected_candle_times_from_evidence
        second = self._evidence("2026-12-25", "CLOSED")
        second["calendar_version"] = "NSE-2026-v2"
        result = build_expected_candle_times_from_evidence(
            calendar=self.calendar, exchange="NSE", segment="NSE_CM",
            start_date="2026-12-24", end_date="2026-12-25",
            interval_minutes=5,
            date_evidence=[self._evidence("2026-12-24"), second],
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "calendar_version_mismatch")


if __name__ == "__main__":
    unittest.main()
