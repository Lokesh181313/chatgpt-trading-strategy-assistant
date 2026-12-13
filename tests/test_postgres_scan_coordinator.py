"""PostgreSQL integration tests for durable scanner state.

The suite runs against a disposable PostgreSQL database or a dedicated isolated schema.
"""
import os
import unittest
from datetime import datetime, timezone

from postgres_scan_coordinator import PostgresScanCoordinator


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
DATABASE_SCHEMA = os.getenv("TEST_DATABASE_SCHEMA", "app_private")


@unittest.skipUnless(DATABASE_URL, "TEST_DATABASE_URL is not configured")
class PostgresScanCoordinatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coordinator = PostgresScanCoordinator(
            history_limit=5, database_url=DATABASE_URL, schema=DATABASE_SCHEMA
        )

    def setUp(self):
        with self.coordinator._connect() as db:
            db.execute("TRUNCATE scan_retry_queue RESTART IDENTITY")
            db.execute("TRUNCATE scan_history RESTART IDENTITY")
            db.execute("TRUNCATE scan_cursors")

    def test_cursor_compare_and_set_survives_new_instance(self):
        key = "fyers|NSE|EQUITY|"
        first = self.coordinator.reserve_page(key, 12, 5)
        stale = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(
            key, first["offset"], first["next_offset"],
            expected_cursor=first["expected_cursor"],
        ))
        self.assertFalse(self.coordinator.commit_page(
            key, stale["offset"], stale["next_offset"],
            expected_cursor=stale["expected_cursor"],
        ))
        restarted = PostgresScanCoordinator(database_url=DATABASE_URL, schema=DATABASE_SCHEMA)
        self.assertEqual(restarted.reserve_page(key, 12, 5)["offset"], 5)

    def test_retry_claim_is_exclusive_and_can_resolve(self):
        key = "fyers|NSE|EQUITY|"
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:AAA-EQ", "retryable": True, "error": "HTTP 503"}
        ], retry_delay_seconds=0)
        worker_a = self.coordinator.claim_due_retries(key, limit=5)
        worker_b = PostgresScanCoordinator(database_url=DATABASE_URL, schema=DATABASE_SCHEMA).claim_due_retries(
            key, limit=5
        )
        self.assertEqual(len(worker_a), 1)
        self.assertEqual(worker_b, [])
        self.assertTrue(self.coordinator.finish_retry(worker_a[0]["id"], success=True))
        status = self.coordinator.retry_queue_status(key)
        self.assertEqual(status["resolved"], 1)
        self.assertEqual(status["pending"], 0)

    def test_retry_lease_recovery(self):
        key = "fyers|NSE|EQUITY|"
        self.coordinator.enqueue_retries(key, [
            {"symbol": "NSE:BBB-EQ", "retryable": True, "error": "timeout"}
        ], retry_delay_seconds=0)
        claimed = self.coordinator.claim_due_retries(key, lease_seconds=1)
        self.assertEqual(len(claimed), 1)
        with self.coordinator._connect() as db:
            db.execute(
                "UPDATE scan_retry_queue "
                "SET lease_until=%s WHERE id=%s",
                (datetime(2000, 1, 1, tzinfo=timezone.utc), claimed[0]["id"]),
            )
        recovered = self.coordinator.claim_due_retries(key)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["status"], "CLAIMED")

    def test_history_is_bounded_and_restart_persistent(self):
        recorded = self.coordinator.record(
            "key", [{"symbol": symbol} for symbol in ["A", "B", "C", "D", "E", "F"]], []
        )
        self.assertEqual(recorded["recorded"], 6)
        restarted = PostgresScanCoordinator(history_limit=3, database_url=DATABASE_URL, schema=DATABASE_SCHEMA)
        self.assertEqual(len(restarted.history(10)), 3)
        self.assertEqual(restarted.history(10)[0]["symbol"], "F")


    def test_cursor_rebases_after_universe_shrinks_and_rejects_stale_commit(self):
        key = "fyers|NSE|EQUITY|rebase"
        first = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(
            key, first["offset"], first["next_offset"],
            expected_cursor=first["expected_cursor"],
        ))
        second = self.coordinator.reserve_page(key, 12, 5)
        stale = self.coordinator.reserve_page(key, 12, 5)
        self.assertTrue(self.coordinator.commit_page(
            key, second["offset"], second["next_offset"],
            expected_cursor=second["expected_cursor"],
        ))
        self.assertFalse(self.coordinator.commit_page(
            key, stale["offset"], stale["next_offset"],
            expected_cursor=stale["expected_cursor"],
        ))
        rebased = self.coordinator.reserve_page(key, 8, 3)
        self.assertEqual((rebased["offset"], rebased["expected_cursor"]), (2, 10))
        self.assertTrue(self.coordinator.commit_page(
            key, rebased["offset"], rebased["next_offset"],
            expected_cursor=rebased["expected_cursor"],
        ))
        self.assertEqual(self.coordinator.reserve_page(key, 8, 3)["offset"], 5)

    def test_retry_reschedule_increments_attempts_and_duplicate_enqueue_preserves_delay(self):
        key = "fyers|NSE|EQUITY|retry-parity"
        error = {"symbol": "NSE:CCC-EQ", "retryable": True, "error": "timeout"}
        self.coordinator.enqueue_retries(key, [error], retry_delay_seconds=300)
        self.coordinator.enqueue_retries(key, [error], retry_delay_seconds=0)
        self.assertEqual(self.coordinator.due_retries(key), [])
        with self.coordinator._connect() as db:
            db.execute(
                "UPDATE scan_retry_queue SET next_retry_at=%s WHERE scan_key=%s",
                (datetime(2000, 1, 1, tzinfo=timezone.utc), key),
            )
        claimed = self.coordinator.claim_due_retries(key)
        self.assertEqual(len(claimed), 1)
        self.assertTrue(self.coordinator.finish_retry(
            claimed[0]["id"], success=False, retry_delay_seconds=0
        ))
        again = self.coordinator.claim_due_retries(key)
        self.assertEqual(len(again), 1)
        self.assertEqual(again[0]["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
