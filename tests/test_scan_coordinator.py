import os
import tempfile
import unittest

from scan_coordinator import ScanCoordinator


class ScanCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.temp.name, "state.sqlite3")
        self.coordinator = ScanCoordinator(database_path=self.db, history_limit=5)

    def tearDown(self):
        self.temp.cleanup()

    def test_rotates_pages_and_wraps_after_last_page(self):
        key = self.coordinator.key("FYERS", "NSE", "EQUITY", None)
        first = self.coordinator.reserve_page(key, 12, 5)
        self.assertEqual(first["offset"], 0)
        self.assertTrue(self.coordinator.commit_page(key, first["offset"], first["next_offset"]))
        second = self.coordinator.reserve_page(key, 12, 5)
        self.assertEqual(second["offset"], 5)
        self.assertTrue(self.coordinator.commit_page(key, second["offset"], second["next_offset"]))
        last = self.coordinator.reserve_page(key, 12, 5)
        self.assertEqual((last["offset"], last["limit"]), (10, 2))
        self.assertTrue(self.coordinator.commit_page(key, last["offset"], last["next_offset"]))
        self.assertEqual(self.coordinator.reserve_page(key, 12, 5)["offset"], 0)

    def test_separate_filters_have_independent_cursors(self):
        a = self.coordinator.key("groww", "NSE", "EQUITY", None)
        b = self.coordinator.key("groww", "BSE", "EQUITY", None)
        page = self.coordinator.reserve_page(a, 10, 3)
        self.coordinator.commit_page(a, page["offset"], page["next_offset"])
        self.assertEqual(self.coordinator.reserve_page(b, 10, 3)["offset"], 0)

    def test_cursor_survives_coordinator_restart(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        page = self.coordinator.reserve_page(key, 10, 3)
        self.assertTrue(self.coordinator.commit_page(key, page["offset"], page["next_offset"]))
        restarted = ScanCoordinator(database_path=self.db)
        self.assertEqual(restarted.reserve_page(key, 10, 3)["offset"], 3)

    def test_failed_or_uncommitted_page_does_not_advance_cursor(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        first = self.coordinator.reserve_page(key, 12, 5)
        retry = self.coordinator.reserve_page(key, 12, 5)
        self.assertEqual(first["offset"], retry["offset"])
        self.assertEqual(first["offset"], 0)
        self.assertEqual(self.coordinator.status()["cursors"], {})
        self.assertTrue(self.coordinator.commit_page(key, first["offset"], first["next_offset"]))
        self.assertEqual(self.coordinator.reserve_page(key, 12, 5)["offset"], 5)

    def test_stale_concurrent_page_commit_cannot_overwrite_cursor(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        first = self.coordinator.reserve_page(key, 12, 5)
        concurrent = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(key, first["offset"], first["next_offset"]))
        self.assertFalse(self.coordinator.commit_page(
            key, concurrent["offset"], concurrent["next_offset"]
        ))
        self.assertEqual(self.coordinator.reserve_page(key, 12, 5)["offset"], 5)

    def test_scan_history_suppresses_duplicate_symbols(self):
        result = self.coordinator.record("key", [
            {"symbol": "ABC", "action": "BUY_WATCH", "confluence_score": 80},
            {"symbol": "ABC", "action": "BUY_WATCH", "confluence_score": 80},
            {"symbol": "XYZ", "action": "NO_TRADE", "confluence_score": 20},
        ], [])
        self.assertEqual(result["recorded"], 2)
        self.assertEqual(result["duplicates_suppressed"], 1)
        self.assertEqual(len(self.coordinator.history(10)), 2)

    def test_history_survives_restart_and_is_bounded(self):
        for symbol in ["A", "B", "C", "D", "E", "F"]:
            self.coordinator.record("key", [{"symbol": symbol}], [])
        restarted = ScanCoordinator(database_path=self.db, history_limit=3)
        self.assertEqual(len(restarted.history(10)), 3)
        self.assertEqual(restarted.history(10)[0]["symbol"], "F")

    def test_empty_universe_does_not_advance_cursor(self):
        key = self.coordinator.key("groww", "NSE", "EQUITY", None)
        self.coordinator.reserve_page(key, 0, 5)
        self.assertEqual(self.coordinator.reserve_page(key, 8, 5)["offset"], 0)


if __name__ == "__main__":
    unittest.main()
