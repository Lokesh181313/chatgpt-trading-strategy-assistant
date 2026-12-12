import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import scan_next_universe_page
from scan_coordinator import ScanCoordinator


class RotatingScannerApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.temp.name, "rotation.sqlite3")
        self.req = SimpleNamespace(
            provider="fyers", exchange="NSE", instrument_type="EQUITY",
            query=None, max_symbols=3, start_time="2026-01-01",
            end_time="2026-01-10", interval="5minute", segment="CASH",
            capital=100000, risk_percent=.5, breakout_lookback=20, limit=10,
        )
        self.page = {
            "provider": "fyers", "exchange": "NSE", "instrument_type": "EQUITY",
            "total": 7, "offset": 0, "limit": 1, "has_more": True, "results": [{}],
        }

    def tearDown(self):
        self.temp.cleanup()

    @patch("app.scan_instrument_universe")
    @patch("app.instrument_master.list_instruments")
    @patch("app.scan_coordinator")
    def test_automatically_rotates_pages_and_wraps(self, coordinator_mock, list_instruments, scan):
        coordinator = ScanCoordinator(database_path=self.db)
        coordinator_mock.key.side_effect = coordinator.key
        coordinator_mock.reserve_page.side_effect = coordinator.reserve_page
        coordinator_mock.record.side_effect = coordinator.record
        coordinator_mock.status.side_effect = coordinator.status
        list_instruments.return_value = self.page
        scan.side_effect = lambda req: {
            "status": "completed", "all_results": [{"symbol": f"S{req.offset}"}],
            "errors": [], "ranked_setups": [], "data_note": "Historical batch.",
            "requested": req.max_symbols, "valid": 1,
        }
        offsets = []
        for _ in range(4):
            result = scan_next_universe_page(self.req)
            offsets.append(result["rotation"]["offset"])
        self.assertEqual(offsets, [0, 3, 6, 0])
        self.assertEqual(scan.call_args_list[2].args[0].max_symbols, 1)

    @patch("app.instrument_master.list_instruments")
    @patch("app.scan_coordinator")
    def test_empty_master_does_not_fetch_or_scan(self, coordinator_mock, list_instruments):
        coordinator = ScanCoordinator(database_path=self.db)
        coordinator_mock.key.side_effect = coordinator.key
        coordinator_mock.status.side_effect = coordinator.status
        list_instruments.return_value = {**self.page, "total": 0, "results": []}
        result = scan_next_universe_page(self.req)
        self.assertEqual(result["status"], "no_matching_instruments")
        self.assertEqual(coordinator.status()["history_size"], 0)


if __name__ == "__main__":
    unittest.main()
