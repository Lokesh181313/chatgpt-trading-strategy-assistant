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

    def test_cursor_rebases_when_universe_shrinks(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        original = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(
            key, original["offset"], original["next_offset"],
            expected_cursor=original["expected_cursor"],
        ))
        second = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(
            key, second["offset"], second["next_offset"],
            expected_cursor=second["expected_cursor"],
        ))
        # Durable cursor is 10; with only 8 instruments it safely rebases to 2.
        rebased = self.coordinator.reserve_page(key, 8, 3)
        self.assertEqual(rebased["offset"], 2)
        self.assertEqual(rebased["expected_cursor"], 10)
        self.assertTrue(self.coordinator.commit_page(
            key, rebased["offset"], rebased["next_offset"],
            expected_cursor=rebased["expected_cursor"],
        ))
        self.assertEqual(self.coordinator.reserve_page(key, 8, 3)["offset"], 5)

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


    def test_retry_queue_persists_retryable_errors_and_ignores_permanent(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        queued = self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True,
             "error_category": "transient_provider_failure", "error": "HTTP 503"},
            {"symbol": "NSE:BBB-EQ", "retryable": False,
             "error_category": "data_quality_rejection", "error": "Unverified data"},
        ], retry_delay_seconds=0)
        self.assertEqual(queued, {"queued": 1, "ignored_non_retryable": 1})
        restarted = ScanCoordinator(database_path=self.db)
        due = restarted.claim_due_retries(key)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0]["symbol"], "NSE:AAA-EQ")
        self.assertEqual(due[0]["status"], "CLAIMED")
        self.assertEqual(restarted.retry_queue_status(key)["claimed"], 1)

    def test_retry_queue_can_resolve_or_terminally_fail_items(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "timeout"},
            {"symbol": "NSE:BBB-EQ", "retryable": True, "error": "timeout"},
        ], retry_delay_seconds=0)
        due = self.coordinator.claim_due_retries(key)
        by_symbol = {item["symbol"]: item for item in due}
        self.assertTrue(self.coordinator.finish_retry(by_symbol["NSE:AAA-EQ"]["id"], success=True))
        self.assertTrue(self.coordinator.finish_retry(
            by_symbol["NSE:BBB-EQ"]["id"], success=False, terminal=True
        ))
        status = self.coordinator.retry_queue_status(key)
        self.assertEqual(
            {k: status[k] for k in ("pending", "claimed", "resolved", "failed_terminal")},
            {"pending": 0, "claimed": 0, "resolved": 1, "failed_terminal": 1},
        )
        self.assertEqual(status["queue_health"], "HEALTHY")
        self.assertEqual(status["expired_claims"], 0)

    def test_retry_queue_reschedules_nonterminal_failure(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "timeout"},
        ], retry_delay_seconds=0)
        retry = self.coordinator.claim_due_retries(key)[0]
        self.assertTrue(self.coordinator.finish_retry(
            retry["id"], success=False, retry_delay_seconds=0
        ))
        again = self.coordinator.claim_due_retries(key)[0]
        self.assertEqual(again["attempts"], 1)
        self.assertEqual(again["status"], "CLAIMED")



    def test_retry_queue_status_reports_oldest_pending_and_expired_claims(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "timeout"},
        ], retry_delay_seconds=0)
        pending = self.coordinator.retry_queue_status()
        self.assertEqual(pending["pending"], 1)
        self.assertIsNotNone(pending["oldest_pending_created_at"])
        self.assertIsNotNone(pending["oldest_pending_age_seconds"])
        self.assertEqual(pending["queue_health"], "HEALTHY")
        claimed = self.coordinator.claim_due_retries(key, lease_seconds=1)[0]
        with self.coordinator._connect() as db:
            db.execute(
                "UPDATE scan_retry_queue SET lease_until='2000-01-01T00:00:00+00:00' WHERE id=?",
                (claimed["id"],),
            )
        status = self.coordinator.retry_queue_status()
        self.assertEqual(status["expired_claims"], 1)
        self.assertEqual(status["queue_health"], "RECOVERY_REQUIRED")

    def test_duplicate_enqueue_does_not_reset_pending_retry_delay_or_claim(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        error = {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "timeout"}
        self.coordinator.enqueue_retries(key, [error], retry_delay_seconds=300)
        self.coordinator.enqueue_retries(key, [error], retry_delay_seconds=0)
        self.assertEqual(self.coordinator.due_retries(key), [])
        claimed = self.coordinator.claim_due_retries(key)
        self.assertEqual(len(claimed), 0)

    def test_retry_claim_is_exclusive_and_requires_claim_to_finish(self):
        key = self.coordinator.key("fyers", "NSE", "EQUITY", None)
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "timeout"},
        ], retry_delay_seconds=0)
        self.assertEqual(self.coordinator.due_retries(key)[0]["status"], "PENDING")
        self.assertFalse(self.coordinator.finish_retry(
            self.coordinator.due_retries(key)[0]["id"], success=True
        ))
        claimed = self.coordinator.claim_due_retries(key)
        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["status"], "CLAIMED")
        self.assertEqual(self.coordinator.claim_due_retries(key), [])
        self.assertTrue(self.coordinator.finish_retry(
            claimed[0]["id"], success=False, retry_delay_seconds=0
        ))
        self.assertEqual(len(self.coordinator.claim_due_retries(key)), 1)

    def test_empty_universe_does_not_advance_cursor(self):
        key = self.coordinator.key("groww", "NSE", "EQUITY", None)
        self.coordinator.reserve_page(key, 0, 5)
        self.assertEqual(self.coordinator.reserve_page(key, 8, 5)["offset"], 0)


if __name__ == "__main__":
    unittest.main()
