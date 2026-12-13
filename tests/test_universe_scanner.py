import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import scan_instrument_universe
from market_data_contracts import ProviderResponse


def candle_payload():
    candles, price = [], 100.0
    for i in range(70):
        close = price + 0.25
        candles.append([1760000000 + i * 300, price, close + .2, price - .2,
                        close, 500 if i < 69 else 1500])
        price = close
    return {"s": "ok", "candles": candles}


class FakeHistoryProvider:
    def get_historical_candles(self, **kwargs):
        return ProviderResponse.wrap("fyers", "HISTORICAL_CANDLES", candle_payload())


class UniverseScannerTests(unittest.TestCase):
    @patch("app.get_market_data_provider", return_value=FakeHistoryProvider())
    @patch("app.instrument_master.list_instruments")
    def test_scans_only_selected_page_of_official_instruments(self, list_instruments, get_provider):
        instrument = {
            "symbol": "NSE:TEST-EQ", "provider": "fyers",
            "exchange": "NSE", "instrument_type": "EQUITY",
        }
        list_instruments.return_value = {
            "provider": "fyers", "exchange": "NSE", "instrument_type": "EQUITY",
            "total": 1, "offset": 0, "limit": 20, "has_more": False,
            "results": [instrument],
        }
        req = SimpleNamespace(
            provider="fyers", exchange="NSE", instrument_type="EQUITY",
            query=None, offset=0, max_symbols=20, start_time="2026-01-01",
            end_time="2026-01-10", interval="5minute", segment="CASH",
            capital=100000, risk_percent=.5, breakout_lookback=20, limit=20,
        )
        result = scan_instrument_universe(req)
        self.assertEqual(result["valid"], 0)
        self.assertEqual(result["requested"], 1)
        self.assertEqual(result["all_results"], [])
        self.assertEqual(result["ranked_setups"], [])
        self.assertIn("quality gate", result["errors"][0]["error"])
        self.assertFalse(result["errors"][0]["data_quality"]["signal_eligible"])
        self.assertIn(
            "entitlement_unverified",
            result["errors"][0]["data_quality"]["rejection_reasons"],
        )
        get_provider.assert_called_once_with("fyers")

    @patch("app.instrument_master.list_instruments")
    def test_empty_universe_returns_no_trade_data(self, list_instruments):
        list_instruments.return_value = {
            "provider": "groww", "exchange": "NSE", "instrument_type": "EQUITY",
            "total": 0, "offset": 0, "limit": 10, "has_more": False, "results": [],
        }
        req = SimpleNamespace(
            provider="groww", exchange="NSE", instrument_type="EQUITY",
            query=None, offset=0, max_symbols=10, start_time="2026-01-01",
            end_time="2026-01-10", interval="5minute", segment="CASH",
            capital=100000, risk_percent=.5, breakout_lookback=20, limit=10,
        )
        result = scan_instrument_universe(req)
        self.assertEqual(result["status"], "no_matching_instruments")
        self.assertEqual(result["ranked_setups"], [])


if __name__ == "__main__":
    unittest.main()
