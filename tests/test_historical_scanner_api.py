import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import fetch_and_scan_technical_stocks
from market_data_contracts import ProviderResponse


def make_payload(count=70):
    candles = []
    price = 100.0
    for i in range(count):
        close = price + 0.25
        candles.append([
            1760000000 + i * 300, price, close + 0.2, price - 0.2,
            close, 500 if i < count - 1 else 1500
        ])
        price = close
    return {"s": "ok", "candles": candles}


class FakeProvider:
    def get_historical_candles(self, **kwargs):
        return ProviderResponse.wrap("fyers", "HISTORICAL_CANDLES", make_payload())


class HistoricalScannerApiTests(unittest.TestCase):
    @patch("app.get_market_data_provider", return_value=FakeProvider())
    def test_rejects_unverified_history_before_scanning(self, get_provider):
        item = SimpleNamespace(
            provider="fyers", symbol="NSE:TEST-EQ", exchange="NSE", segment="CASH"
        )
        req = SimpleNamespace(
            items=[item], start_time="2026-01-01T00:00:00+00:00", end_time="2026-01-10T23:59:59+00:00",
            interval="5minute", capital=100000, risk_percent=0.5,
            breakout_lookback=20, limit=10
        )
        result = fetch_and_scan_technical_stocks(req)
        self.assertEqual(result["valid"], 0)
        self.assertEqual(result["all_results"], [])
        self.assertEqual(result["ranked_setups"], [])
        self.assertIn("quality gate", result["errors"][0]["error"])
        quality = result["errors"][0]["data_quality"]
        self.assertFalse(quality["signal_eligible"])
        self.assertFalse(quality["entitlement_verified"])
        self.assertTrue(quality["completed_candles"])
        self.assertNotIn("candle_completion_unverified", quality["rejection_reasons"])
        self.assertIn("entitlement_unverified", quality["rejection_reasons"])
        self.assertIn("source_time_unverified", quality["rejection_reasons"])
        get_provider.assert_called_once_with("fyers")

    @patch("app.get_market_data_provider", return_value=FakeProvider())
    def test_rejects_insufficient_provider_history_without_fabricating(self, get_provider):
        class ShortProvider:
            def get_historical_candles(self, **kwargs):
                return ProviderResponse.wrap("fyers", "HISTORICAL_CANDLES", {
                    "s": "ok", "candles": make_payload(20)["candles"]
                })
        get_provider.return_value = ShortProvider()
        req = SimpleNamespace(
            items=[SimpleNamespace(
                provider="fyers", symbol="NSE:TEST-EQ", exchange="NSE", segment="CASH"
            )],
            start_time="2026-01-01", end_time="2026-01-10",
            interval="5minute", capital=100000, risk_percent=0.5,
            breakout_lookback=20, limit=10
        )
        result = fetch_and_scan_technical_stocks(req)
        self.assertEqual(result["valid"], 0)
        self.assertIn("insufficient_candles", result["errors"][0]["data_quality"]["rejection_reasons"])


if __name__ == "__main__":
    unittest.main()
