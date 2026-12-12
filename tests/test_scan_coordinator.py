import unittest

from scan_coordinator import ScanCoordinator


class ScanCoordinatorTests(unittest.TestCase):
    def test_rotates_pages_and_wraps_after_last_page(self):
        c = ScanCoordinator()
        key = c.key("FYERS", "NSE", "EQUITY", None)
        self.assertEqual(c.reserve_page(key, 12, 5)["offset"], 0)
        self.assertEqual(c.reserve_page(key, 12, 5)["offset"], 5)
        last = c.reserve_page(key, 12, 5)
        self.assertEqual((last["offset"], last["limit"]), (10, 2))
        self.assertEqual(c.reserve_page(key, 12, 5)["offset"], 0)

    def test_separate_filters_have_independent_cursors(self):
        c = ScanCoordinator()
        a = c.key("groww", "NSE", "EQUITY", None)
        b = c.key("groww", "BSE", "EQUITY", None)
        c.reserve_page(a, 10, 3)
        self.assertEqual(c.reserve_page(b, 10, 3)["offset"], 0)

    def test_scan_history_suppresses_duplicate_symbols_per_batch(self):
        c = ScanCoordinator(history_limit=5)
        record = c.record("key", [
            {"symbol": "ABC", "action": "BUY_WATCH", "confluence_score": 80},
            {"symbol": "ABC", "action": "BUY_WATCH", "confluence_score": 80},
            {"symbol": "XYZ", "action": "NO_TRADE", "confluence_score": 20},
        ], [])
        self.assertEqual(record["recorded"], 2)
        self.assertEqual(record["duplicates_suppressed"], 1)
        self.assertEqual(len(c.history(10)), 2)

    def test_history_is_bounded(self):
        c = ScanCoordinator(history_limit=2)
        for symbol in ["A", "B", "C"]:
            c.record("key", [{"symbol": symbol}], [])
        self.assertEqual(len(c.history(10)), 2)
        self.assertEqual(c.history(10)[0]["symbol"], "C")

    def test_empty_universe_does_not_advance_cursor(self):
        c = ScanCoordinator()
        key = c.key("groww", "NSE", "EQUITY", None)
        self.assertEqual(c.reserve_page(key, 0, 5)["offset"], 0)
        self.assertEqual(c.reserve_page(key, 8, 5)["offset"], 0)


if __name__ == "__main__":
    unittest.main()
