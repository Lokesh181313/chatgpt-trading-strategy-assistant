import tempfile
import unittest
from pathlib import Path

from journal_events import append_trade_event, list_trade_events, reconstruct_trades


class JournalEventTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "events.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def opened(self):
        return {"trade_id": "T1", "occurred_at": "2026-12-11T09:30:00+05:30",
                "symbol": "NIFTY", "product": "OPT", "side": "LONG",
                "entry_price": 100, "stop_loss": 80, "quantity": 50}

    def test_append_and_reconstruct_trade_lifecycle(self):
        append_trade_event(self.db, "E1", "OPENED", self.opened())
        append_trade_event(self.db, "E2", "STOP_UPDATED",
                           {"trade_id": "T1", "occurred_at": "2026-12-11T09:40:00+05:30", "stop_loss": 90})
        append_trade_event(self.db, "E3", "CLOSED",
                           {"trade_id": "T1", "occurred_at": "2026-12-11T09:50:00+05:30",
                            "exit_price": 110, "total_costs_rupees": 12})
        result = reconstruct_trades(list_trade_events(self.db))
        self.assertEqual(result["trades"][0]["status"], "CLOSED")
        self.assertEqual(result["trades"][0]["stop_loss"], "90")
        self.assertEqual(result["trades"][0]["exit_price"], "110")
        self.assertEqual(result["errors"], [])
        self.assertFalse(result["trade_decision_allowed"])

    def test_duplicate_event_id_is_rejected(self):
        append_trade_event(self.db, "E1", "OPENED", self.opened())
        with self.assertRaisesRegex(ValueError, "already exists"):
            append_trade_event(self.db, "E1", "OPENED", self.opened())

    def test_stop_cannot_widen_risk_or_close_without_open(self):
        append_trade_event(self.db, "E1", "OPENED", self.opened())
        append_trade_event(self.db, "E2", "STOP_UPDATED",
                           {"trade_id": "T1", "occurred_at": "2026-12-11T09:40:00+05:30", "stop_loss": 90})
        append_trade_event(self.db, "E3", "STOP_UPDATED",
                           {"trade_id": "T1", "occurred_at": "2026-12-11T09:45:00+05:30", "stop_loss": 85})
        append_trade_event(self.db, "E4", "CLOSED",
                           {"trade_id": "UNKNOWN", "occurred_at": "2026-12-11T09:50:00+05:30",
                            "exit_price": 110, "total_costs_rupees": 0})
        result = reconstruct_trades(list_trade_events(self.db))
        self.assertEqual(len(result["errors"]), 2)
        self.assertEqual(result["trades"][0]["stop_loss"], "90")

    def test_timezone_and_secret_validation(self):
        with self.assertRaisesRegex(ValueError, "timezone"):
            append_trade_event(self.db, "E1", "OPENED", {**self.opened(), "occurred_at": "2026-12-11T09:30:00"})
        with self.assertRaisesRegex(ValueError, "not allowed"):
            append_trade_event(self.db, "E2", "OPENED", {**self.opened(), "api_key": "nope"})
        with self.assertRaisesRegex(ValueError, "non-negative"):
            append_trade_event(self.db, "E3", "CLOSED", {"trade_id": "T1", "occurred_at": "2026-12-11T09:40:00+05:30", "exit_price": 90, "total_costs_rupees": -1})


if __name__ == "__main__":
    unittest.main()
