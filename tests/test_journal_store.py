import tempfile
import unittest
from pathlib import Path

from journal_store import add_journal_record, list_journal_records


class JournalStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "journal.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_persists_and_reads_record(self):
        payload = {"symbol": "NIFTY", "side": "LONG", "entry_price": 100.5}
        created = add_journal_record(self.db_path, "trade-001", payload)
        rows = list_journal_records(self.db_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["record_id"], created["record_id"])
        self.assertEqual(rows[0]["payload"], payload)
        self.assertTrue(rows[0]["created_at_utc"].endswith("+00:00"))

    def test_duplicate_id_is_rejected_without_overwrite(self):
        add_journal_record(self.db_path, "trade-001", {"status": "OPEN"})
        with self.assertRaisesRegex(ValueError, "already exists"):
            add_journal_record(self.db_path, "trade-001", {"status": "CLOSED"})
        self.assertEqual(list_journal_records(self.db_path)[0]["payload"], {"status": "OPEN"})

    def test_invalid_input_is_rejected(self):
        for trade_id in ("", "   ", "x" * 129, None):
            with self.subTest(trade_id=trade_id):
                with self.assertRaises(ValueError):
                    add_journal_record(self.db_path, trade_id, {})
        with self.assertRaises(ValueError):
            add_journal_record(self.db_path, "trade-002", {"bad": float("nan")})
        with self.assertRaisesRegex(ValueError, "not allowed"):
            add_journal_record(self.db_path, "trade-003", {"broker": {"api_secret": "do-not-store"}})
        with self.assertRaises(ValueError):
            list_journal_records(self.db_path, 0)


if __name__ == "__main__":
    unittest.main()
