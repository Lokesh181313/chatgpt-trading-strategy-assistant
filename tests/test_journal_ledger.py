import unittest

from journal_ledger import build_portfolio_snapshot, build_portfolio_snapshot_from_events


BASE = {
    "as_of_date": "2026-12-11",
    "closed_trades": [
        {"closed_date": "2026-12-11", "side": "LONG", "entry_price": 100, "exit_price": 110, "quantity": 2, "total_costs_rupees": 5},
        {"closed_date": "2026-12-10", "side": "SHORT", "entry_price": 200, "exit_price": 190, "quantity": 1, "total_costs_rupees": 2},
        {"closed_date": "2026-12-08", "side": "LONG", "entry_price": 100, "exit_price": 95, "quantity": 1, "total_costs_rupees": 1},
    ],
    "open_positions": [
        {"side": "LONG", "entry_price": 100, "stop_loss": 95, "quantity": 2, "estimated_exit_costs_rupees": 4},
        {"side": "SHORT", "entry_price": 200, "stop_loss": 205, "quantity": 1},
    ],
}


class JournalLedgerTests(unittest.TestCase):
    def test_derives_daily_weekly_pnl_open_risk_and_trade_count(self):
        result = build_portfolio_snapshot(BASE)
        self.assertEqual(result["status"], "SNAPSHOT_CALCULATED")
        self.assertEqual(result["realized_daily_pnl_rupees"], 15.0)
        self.assertEqual(result["realized_weekly_pnl_rupees"], 17.0)
        self.assertEqual(result["current_open_risk_rupees"], 19.0)
        self.assertEqual(result["trades_taken_today"], 1)
        self.assertEqual(result["consecutive_losses"], 0)
        self.assertFalse(result["trade_decision_allowed"])

    def test_counts_loss_streak_in_reverse_close_order(self):
        data = {**BASE, "closed_trades": [
            {"closed_date": "2026-12-11", "side": "LONG", "entry_price": 100, "exit_price": 90, "quantity": 1, "total_costs_rupees": 0},
            {"closed_date": "2026-12-10", "side": "LONG", "entry_price": 100, "exit_price": 95, "quantity": 1, "total_costs_rupees": 0},
        ]}
        self.assertEqual(build_portfolio_snapshot(data)["consecutive_losses"], 2)

    def test_invalid_dates_sides_and_stop_orientation_block(self):
        invalid = [
            {**BASE, "as_of_date": "yesterday"},
            {**BASE, "closed_trades": [{**BASE["closed_trades"][0], "side": "BUY"}]},
            {**BASE, "open_positions": [{**BASE["open_positions"][0], "stop_loss": 101}]},
            {**BASE, "closed_trades": [{**BASE["closed_trades"][0], "total_costs_rupees": -1}]},
        ]
        for data in invalid:
            with self.subTest(data=data):
                self.assertEqual(build_portfolio_snapshot(data)["status"], "BLOCKED")


    def test_event_history_builds_portfolio_snapshot(self):
        events = [
            {"event_id": "E1", "event_type": "OPENED", "payload": {
                "trade_id": "T1", "occurred_at": "2026-12-11T09:30:00+05:30",
                "symbol": "NIFTY", "product": "FUT", "side": "LONG",
                "entry_price": 100, "stop_loss": 95, "quantity": 2}},
            {"event_id": "E2", "event_type": "CLOSED", "payload": {
                "trade_id": "T1", "occurred_at": "2026-12-11T10:00:00+05:30",
                "exit_price": 110, "total_costs_rupees": 5}},
        ]
        result = build_portfolio_snapshot_from_events(events, "2026-12-11")
        self.assertEqual(result["status"], "SNAPSHOT_CALCULATED")
        self.assertEqual(result["realized_daily_pnl_rupees"], 15.0)
        self.assertEqual(result["trades_taken_today"], 1)
        self.assertEqual(result["source_status"], "USER_REPORTED_UNVERIFIED")
        self.assertFalse(result["trade_decision_allowed"])

    def test_open_trade_counts_toward_daily_trade_cap(self):
        events = [{"event_id": "E1", "event_type": "OPENED", "payload": {
            "trade_id": "T1", "occurred_at": "2026-12-11T09:30:00+05:30",
            "symbol": "NIFTY", "product": "FUT", "side": "LONG",
            "entry_price": 100, "stop_loss": 95, "quantity": 2}}]
        result = build_portfolio_snapshot_from_events(events, "2026-12-11")
        self.assertEqual(result["trades_taken_today"], 1)
        self.assertEqual(result["current_open_risk_rupees"], 10.0)

    def test_invalid_event_history_blocks_snapshot(self):
        events = [{"event_id": "E1", "event_type": "CLOSED", "payload": {
            "trade_id": "missing", "occurred_at": "2026-12-11T10:00:00+05:30",
            "exit_price": 100, "total_costs_rupees": 0}}]
        result = build_portfolio_snapshot_from_events(events, "2026-12-11")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["trade_decision_allowed"])

    def test_missing_records_block(self):
        result = build_portfolio_snapshot({"as_of_date": "2026-12-11"})
        self.assertEqual(result["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
