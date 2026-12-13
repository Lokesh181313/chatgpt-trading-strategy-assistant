import unittest
from datetime import datetime, timezone

from live_market import LiveMarketStore, normalize_tick


class LiveMarketTests(unittest.TestCase):
    def test_normalizes_groww_timestamp_and_ltp(self):
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        tick = normalize_tick("groww", "NSE:RELIANCE", {"ltp": "1500.5", "tsInMillis": now_ms})
        self.assertEqual(tick.ltp, 1500.5)
        self.assertEqual(tick.provider, "groww")
        self.assertEqual(tick.freshness, "FRESH")
        self.assertIsNotNone(tick.market_time)

    def test_normalizes_fyers_ltp(self):
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        tick = normalize_tick("fyers", "NSE:SBIN-EQ", {"lp": 700, "timestamp": now_ms})
        self.assertEqual(tick.ltp, 700)
        self.assertEqual(tick.freshness, "FRESH")


    def test_normalizes_fyers_last_traded_time_epoch_seconds(self):
        now_seconds = int(datetime.now(timezone.utc).timestamp())
        tick = normalize_tick(
            "fyers",
            "NSE:RELIANCE-EQ",
            {"ltp": 1284.7, "last_traded_time": now_seconds},
        )
        self.assertEqual(tick.ltp, 1284.7)
        self.assertEqual(tick.freshness, "FRESH")
        self.assertIsNotNone(tick.market_time)

    def test_missing_timestamp_is_unknown_not_live(self):
        tick = normalize_tick("fyers", "NSE:SBIN-EQ", {"lp": 700})
        self.assertEqual(tick.freshness, "UNKNOWN")
        self.assertIsNone(tick.market_time)

    def test_rejects_invalid_or_non_positive_prices(self):
        for payload in ({"lp": None}, {"lp": -1}, {}):
            with self.assertRaises(ValueError):
                normalize_tick("fyers", "NSE:SBIN-EQ", payload)

    def test_store_threshold_alert_direction(self):
        store = LiveMarketStore()
        store.set_baseline("NSE:SBIN-EQ", 100)
        store.set_threshold("NSE:SBIN-EQ", 2)
        tick = normalize_tick("fyers", "NSE:SBIN-EQ", {"lp": 103})
        store.ingest(tick)
        alerts = store.alerts()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["direction"], "UP")
        self.assertTrue(alerts[0]["requires_confirmation"])

    def test_store_deduplicates_repeated_threshold_alerts(self):
        store = LiveMarketStore()
        store.set_baseline("NSE:SBIN-EQ", 100)
        store.set_threshold("NSE:SBIN-EQ", 2)
        store.ingest(normalize_tick("fyers", "NSE:SBIN-EQ", {"lp": 103}))
        store.ingest(normalize_tick("fyers", "NSE:SBIN-EQ", {"lp": 104}))
        self.assertEqual(len(store.alerts()), 1)

    def test_status_reports_transport_connection_separately_from_ticks(self):
        store = LiveMarketStore()
        store.set_provider_connection("fyers", True)
        status = store.status()
        self.assertTrue(status["connected"])
        self.assertEqual(status["connected_providers"], ["fyers"])
        self.assertFalse(status["first_tick_received"])

    def test_latest_tick_and_status(self):
        store = LiveMarketStore()
        tick = normalize_tick("groww", "NSE:RELIANCE", {"ltp": 1500})
        store.ingest(tick)
        self.assertEqual(store.latest("NSE:RELIANCE")["ltp"], 1500)
        self.assertEqual(store.status()["symbols_seen"], 1)


if __name__ == "__main__":
    unittest.main()
