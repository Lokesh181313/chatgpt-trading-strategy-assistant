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


if __name__ == "__main__":
    unittest.main()
