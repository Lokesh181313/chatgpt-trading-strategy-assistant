import json
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone

from data_quality import assess_historical_data_quality, validate_expected_candle_schedule
from exchange_sessions import build_expected_candle_times, build_expected_candle_times_for_date, resolve_calendar_date, resolve_regular_session_windows


class HistoricalDataQualityTests(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 10, 9, 15, tzinfo=timezone.utc)
        self.candles = []
        for index in range(60):
            stamp = start + timedelta(minutes=5 * index)
            price = 100.0 + index
            self.candles.append({
                "time": stamp.isoformat(),
                "open": price,
                "high": price + 1,
                "low": price - 1,
                "close": price + 0.5,
                "volume": 1000,
            })
        self.kwargs = {
            "provider": "FYERS",
            "candles": self.candles,
            "interval": "5minute",
            "source_time": self.candles[-1]["time"],
            "received_at": datetime.now(timezone.utc).isoformat(),
            "entitlement_verified": True,
            "timestamps_verified": True,
            "completed_candles": True,
            "gaps_valid": True,
            "start_time": self.candles[0]["time"],
            "end_time": self.candles[-1]["time"],
        }

    def test_all_explicit_evidence_is_signal_eligible(self):
        result = assess_historical_data_quality(**self.kwargs)
        self.assertEqual(result.quality_status, "VERIFIED")
        self.assertTrue(result.signal_eligible)
        self.assertEqual(result.candle_count, 60)
        self.assertEqual(result.rejection_reasons, ())

    def test_quality_assessment_uses_explicit_expected_schedule(self):
        expected = [item["time"] for item in self.candles]
        result = assess_historical_data_quality(**dict(
            self.kwargs, gaps_valid=False, expected_candle_times=expected
        ))
        self.assertTrue(result.gaps_valid)
        self.assertTrue(result.signal_eligible)

    def test_quality_assessment_rejects_schedule_gap(self):
        expected = [item["time"] for item in self.candles]
        expected.pop(10)
        result = assess_historical_data_quality(**dict(
            self.kwargs, gaps_valid=False, expected_candle_times=expected
        ))
        self.assertFalse(result.gaps_valid)
        self.assertFalse(result.signal_eligible)
        self.assertIn("candle_schedule_mismatch", result.rejection_reasons)

    def test_default_or_unverified_entitlement_fails_closed(self):
        kwargs = dict(self.kwargs, entitlement_verified=False)
        result = assess_historical_data_quality(**kwargs)
        self.assertFalse(result.signal_eligible)
        self.assertEqual(result.quality_status, "UNVERIFIED")
        self.assertIn("entitlement_unverified", result.rejection_reasons)

    def test_unverified_timestamp_completion_and_gaps_fail_closed(self):
        kwargs = dict(
            self.kwargs,
            timestamps_verified=False,
            completed_candles=False,
            gaps_valid=False,
        )
        result = assess_historical_data_quality(**kwargs)
        self.assertFalse(result.signal_eligible)
        self.assertIn("timestamps_unverified", result.rejection_reasons)
        self.assertIn("candle_completion_unverified", result.rejection_reasons)
        self.assertIn("candle_gaps_unverified", result.rejection_reasons)

    def test_rejects_naive_or_out_of_order_candle_timestamps(self):
        candles = [dict(item) for item in self.candles]
        candles[10]["time"] = "2026-12-10T10:05:00"
        result = assess_historical_data_quality(**dict(self.kwargs, candles=candles))
        self.assertFalse(result.signal_eligible)
        self.assertIn("candle_timestamps_invalid", result.rejection_reasons)

    def test_rejects_invalid_ohlcv(self):
        candles = [dict(item) for item in self.candles]
        candles[3]["high"] = candles[3]["low"] - 1
        result = assess_historical_data_quality(**dict(self.kwargs, candles=candles))
        self.assertFalse(result.signal_eligible)
        self.assertIn("ohlcv_invalid", result.rejection_reasons)

    def test_rejects_candles_outside_requested_range(self):
        candles = [dict(item) for item in self.candles]
        candles[-1]["time"] = (
            datetime.fromisoformat(candles[-1]["time"]) + timedelta(days=1)
        ).isoformat()
        result = assess_historical_data_quality(**dict(self.kwargs, candles=candles))
        self.assertFalse(result.signal_eligible)
        self.assertIn("candle_outside_requested_range", result.rejection_reasons)

    def test_rejects_insufficient_history(self):
        result = assess_historical_data_quality(**dict(self.kwargs, candles=self.candles[:20]))
        self.assertFalse(result.signal_eligible)
        self.assertIn("insufficient_candles", result.rejection_reasons)

    def test_rejects_missing_source_time_or_requested_range(self):
        kwargs = dict(self.kwargs, source_time=None, start_time=None, end_time=None)
        result = assess_historical_data_quality(**kwargs)
        self.assertFalse(result.signal_eligible)
        self.assertIn("source_time_unverified", result.rejection_reasons)
        self.assertIn("requested_range_unverified", result.rejection_reasons)

    def test_regular_fno_profiles_require_verified_trading_day_and_product_class(self):
        calendar_path = Path(__file__).resolve().parents[1] / "calendar_data" / "nse_2026.json"
        calendar = json.loads(calendar_path.read_text(encoding="utf-8"))
        unverified = resolve_regular_session_windows(calendar=calendar, segment="NSE_FO", profile="STOCK_DERIVATIVES", trading_day_verified=False)
        stock = resolve_regular_session_windows(calendar=calendar, segment="NSE_FO", profile="STOCK_DERIVATIVES", trading_day_verified=True)
        index_expiry = resolve_regular_session_windows(calendar=calendar, segment="NSE_FO", profile="INDEX_DERIVATIVES_EXPIRY", trading_day_verified=True)
        self.assertEqual(unverified["status"], "UNKNOWN")
        self.assertEqual(stock["session_windows"][0]["close"], "15:45:00")
        self.assertEqual(index_expiry["session_windows"][0]["close"], "15:30:00")

    def test_versioned_nse_calendar_resolves_holiday_special_and_unknown_dates(self):
        calendar_path = Path(__file__).resolve().parents[1] / "calendar_data" / "nse_2026.json"
        calendar = json.loads(calendar_path.read_text(encoding="utf-8"))
        holiday = resolve_calendar_date(calendar=calendar, segment="NSE_CM", session_date="2026-12-25")
        special = resolve_calendar_date(calendar=calendar, segment="NSE_FO", session_date="2026-11-08")
        unknown = resolve_calendar_date(calendar=calendar, segment="NSE_CM", session_date="2027-01-01")
        self.assertEqual(holiday["status"], "CLOSED")
        self.assertEqual(special["status"], "SPECIAL_SESSION")
        self.assertEqual(unknown["status"], "UNKNOWN")

    def test_date_specific_calendar_schedule_requires_verified_trading_day_and_profile(self):
        calendar_path = Path(__file__).resolve().parents[1] / "calendar_data" / "nse_2026.json"
        calendar = json.loads(calendar_path.read_text(encoding="utf-8"))
        unknown = build_expected_candle_times_for_date(
            calendar=calendar, segment="NSE_CM", session_date="2026-12-14",
            interval_minutes=5, trading_day_verified=False, profile="NON_CAS_EQUITY",
        )
        self.assertEqual(unknown["status"], "UNKNOWN")
        regular = build_expected_candle_times_for_date(
            calendar=calendar, segment="NSE_CM", session_date="2026-12-14",
            interval_minutes=5, trading_day_verified=True, profile="NON_CAS_EQUITY",
        )
        self.assertEqual(regular["status"], "REGULAR_SESSION")
        self.assertEqual(len(regular["expected_candle_times"]), 75)
        holiday = build_expected_candle_times_for_date(
            calendar=calendar, segment="NSE_CM", session_date="2026-12-25",
            interval_minutes=5, trading_day_verified=True, profile="NON_CAS_EQUITY",
        )
        self.assertEqual(holiday["status"], "CLOSED")
        muhurat_ambiguous = build_expected_candle_times_for_date(
            calendar=calendar, segment="NSE_CM", session_date="2026-11-08",
            interval_minutes=5, trading_day_verified=True,
        )
        self.assertEqual(muhurat_ambiguous["status"], "UNKNOWN")
        muhurat_cas = build_expected_candle_times_for_date(
            calendar=calendar, segment="NSE_CM", session_date="2026-11-08",
            interval_minutes=5, trading_day_verified=True, security_group="CAS",
        )
        self.assertEqual(muhurat_cas["status"], "SPECIAL_SESSION")
        self.assertEqual(len(muhurat_cas["expected_candle_times"]), 11)

    def test_build_expected_candle_starts_for_explicit_session_window(self):
        times = build_expected_candle_times(
            session_windows=[{"open": "2026-12-10T09:15:00+05:30", "close": "2026-12-10T09:30:00+05:30"}],
            interval_minutes=5,
        )
        self.assertEqual(len(times), 3)
        self.assertTrue(times[0].endswith("03:45:00+00:00"))

    def test_build_expected_schedule_rejects_naive_or_uneven_window(self):
        with self.assertRaises(ValueError):
            build_expected_candle_times(
                session_windows=[{"open": "2026-12-10T09:15:00", "close": "2026-12-10T09:31:00"}],
                interval_minutes=5,
            )

    def test_expected_schedule_detects_missing_candle(self):
        result = validate_expected_candle_schedule(
            observed_candle_times=["2026-12-10T09:15:00+05:30", "2026-12-10T09:25:00+05:30"],
            expected_candle_times=["2026-12-10T09:15:00+05:30", "2026-12-10T09:20:00+05:30", "2026-12-10T09:25:00+05:30"],
        )
        self.assertTrue(result["verified"])
        self.assertFalse(result["valid"])
        self.assertEqual(len(result["missing_candle_times"]), 1)

    def test_expected_schedule_accepts_exact_session_match(self):
        times = ["2026-12-10T09:15:00+05:30", "2026-12-10T09:20:00+05:30"]
        result = validate_expected_candle_schedule(observed_candle_times=times, expected_candle_times=times)
        self.assertTrue(result["verified"])
        self.assertTrue(result["valid"])

    def test_expected_schedule_rejects_naive_timestamps(self):
        result = validate_expected_candle_schedule(
            observed_candle_times=["2026-12-10T09:15:00"],
            expected_candle_times=["2026-12-10T09:15:00+05:30"],
        )
        self.assertFalse(result["verified"])

    def test_assessment_serializes_reasons_as_json_friendly_list(self):
        result = assess_historical_data_quality(**dict(self.kwargs, entitlement_verified=False))
        self.assertIsInstance(result.to_dict()["rejection_reasons"], list)


if __name__ == "__main__":
    unittest.main()
