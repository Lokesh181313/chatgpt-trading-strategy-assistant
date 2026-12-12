import unittest

from market_calendar import classify_indian_cash_session


class IndianCashSessionTests(unittest.TestCase):
    def test_utc_timestamp_is_converted_to_indian_market_time(self):
        result = classify_indian_cash_session("2026-12-14T04:00:00+00:00")
        self.assertEqual(result["local_timestamp"], "2026-12-14T09:30:00+05:30")
        self.assertEqual(result["session_window"], "REGULAR_SESSION_WINDOW")

    def test_pre_open_and_post_close_windows(self):
        pre = classify_indian_cash_session("2026-12-14T09:05:00+05:30")
        post = classify_indian_cash_session("2026-12-14T15:45:00+05:30", "BSE")
        self.assertEqual(pre["session_window"], "PRE_OPEN_WINDOW")
        self.assertEqual(post["session_window"], "POST_CLOSE_WINDOW")

    def test_weekend_is_not_marked_as_regular_session(self):
        result = classify_indian_cash_session("2026-12-13T11:00:00+05:30")
        self.assertEqual(result["session_window"], "WEEKEND")
        self.assertFalse(result["regular_session_clock_time"])

    def test_holiday_status_is_explicitly_unverified(self):
        result = classify_indian_cash_session("2026-12-14T11:00:00+05:30")
        self.assertFalse(result["exchange_open_confirmed"])
        self.assertEqual(
            result["calendar_status"],
            "HOLIDAY_AND_SPECIAL_SESSION_CALENDAR_NOT_CHECKED",
        )

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "timezone offset"):
            classify_indian_cash_session("2026-12-14T11:00:00")

    def test_invalid_exchange_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "NSE or BSE"):
            classify_indian_cash_session("2026-12-14T11:00:00+05:30", "NYSE")


if __name__ == "__main__":
    unittest.main()
