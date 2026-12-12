import unittest
from unittest.mock import Mock

from groww_provider import GrowwProvider
from market_data_contracts import ProviderResponse
from provider_factory import get_market_data_provider


class MarketDataContractTests(unittest.TestCase):
    def test_response_envelope_marks_freshness_unknown(self):
        result = ProviderResponse.wrap("test", "LTP", {"NSE_TEST": 100})
        payload = result.to_dict()
        self.assertEqual(payload["provider"], "test")
        self.assertEqual(payload["data_type"], "LTP")
        self.assertEqual(payload["freshness"], "UNKNOWN")
        self.assertIsNone(payload["market_timestamp"])
        self.assertFalse(payload["entitlement_verified"])
        self.assertTrue(payload["received_at"].endswith("+00:00"))

    def test_groww_provider_wraps_ltp_without_changing_payload(self):
        client = Mock()
        client.get_ltp.return_value = {"NSE_TEST": 123.45}
        provider = GrowwProvider(client=client)
        result = provider.get_ltp(["NSE_TEST"])
        self.assertEqual(result.provider, "groww")
        self.assertEqual(result.data_type, "LTP")
        self.assertEqual(result.payload, {"NSE_TEST": 123.45})
        client.get_ltp.assert_called_once_with(["NSE_TEST"], segment="CASH")

    def test_groww_historical_call_maps_common_arguments(self):
        client = Mock()
        client.get_historical_candles.return_value = {"candles": []}
        provider = GrowwProvider(client=client)
        result = provider.get_historical_candles(
            "NSE", "CASH", "RELIANCE", "2026-12-01 09:15:00",
            "2026-12-01 15:30:00", "5minute"
        )
        self.assertEqual(result.data_type, "HISTORICAL_CANDLES")
        client.get_historical_candles.assert_called_once_with(
            exchange="NSE", segment="CASH", groww_symbol="RELIANCE",
            start_time="2026-12-01 09:15:00",
            end_time="2026-12-01 15:30:00",
            candle_interval="5minute",
        )

    def test_factory_returns_groww_provider(self):
        self.assertIsInstance(get_market_data_provider("GROWW"), GrowwProvider)

    def test_factory_returns_fyers_provider_after_adapter_is_added(self):
        from fyers_provider import FyersProvider
        self.assertIsInstance(get_market_data_provider("fyers"), FyersProvider)

    def test_factory_rejects_unknown_provider(self):
        with self.assertRaises(ValueError):
            get_market_data_provider("unknown")


if __name__ == "__main__":
    unittest.main()
