import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from fyers_client import FyersAPIError, FyersClient
from fyers_provider import FyersProvider, normalize_fyers_historical_evidence
from provider_factory import get_market_data_provider


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FyersClientTests(unittest.TestCase):
    def setUp(self):
        self.client = FyersClient(client_id="APP-100", access_token="test-token")

    @patch("fyers_client.urlopen")
    def test_quotes_builds_authorized_request(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeHTTPResponse(
            {"s": "ok", "d": [{"n": "NSE:SBIN-EQ", "s": "ok", "v": {"lp": 100}}]}
        )
        result = self.client.get_quotes(["NSE:SBIN-EQ"])
        self.assertEqual(result["s"], "ok")
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "APP-100:test-token")
        self.assertIn("/quotes?", request.full_url)

    @patch("fyers_client.urlopen")
    def test_history_maps_interval_and_fno_oi_flags(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeHTTPResponse({"s": "ok", "candles": []})
        result = self.client.get_historical_candles(
            "NSE:NIFTY26DECFUT",
            "2026-12-01",
            "2026-12-05",
            "5minute",
            segment="FNO",
        )
        self.assertEqual(result["candles"], [])
        request = mocked_urlopen.call_args.args[0]
        self.assertIn("resolution=5", request.full_url)
        self.assertIn("cont_flag=1", request.full_url)
        self.assertIn("oi_flag=1", request.full_url)

    def test_naive_datetime_is_interpreted_as_india_local_time(self):
        epoch = FyersClient._to_epoch(datetime(2026, 12, 1, 9, 15))
        expected = int(datetime(2026, 12, 1, 3, 45, tzinfo=timezone.utc).timestamp())
        self.assertEqual(epoch, expected)

    def test_invalid_resolution_rejected(self):
        with self.assertRaisesRegex(ValueError, "resolution"):
            self.client.get_historical_candles(
                "NSE:SBIN-EQ", "2026-12-01", "2026-12-02", "7minute"
            )

    def test_missing_credentials_rejected_without_network(self):
        client = FyersClient(client_id="", access_token="")
        with self.assertRaisesRegex(FyersAPIError, "must be configured"):
            client.get_quotes(["NSE:SBIN-EQ"])

    @patch("fyers_client.urlopen")
    def test_api_error_is_not_treated_as_success(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeHTTPResponse(
            {"s": "error", "code": -8, "message": "Could not authenticate the user"}
        )
        with self.assertRaisesRegex(FyersAPIError, "code=-8"):
            self.client.get_quotes(["NSE:SBIN-EQ"])


class FyersProviderTests(unittest.TestCase):
    def test_historical_evidence_validates_epoch_timestamps(self):
        payload = {"s": "ok", "candles": [[1760000000, 1, 2, 0.5, 1.5, 10], [1760000300, 1.5, 2, 1, 1.8, 20]]}
        evidence = normalize_fyers_historical_evidence(payload)
        self.assertTrue(evidence["timestamps_verified"])
        self.assertTrue(evidence["source_time"].endswith("+00:00"))
        self.assertIn("not a freshness", evidence["timestamp_evidence"])

    def test_historical_evidence_rejects_duplicate_or_out_of_order_timestamps(self):
        payload = {"s": "ok", "candles": [[1760000300, 1, 2, 0.5, 1.5, 10], [1760000300, 1.5, 2, 1, 1.8, 20]]}
        evidence = normalize_fyers_historical_evidence(payload)
        self.assertFalse(evidence["timestamps_verified"])
        self.assertIsNone(evidence["source_time"])

    def test_factory_returns_fyers_provider(self):
        self.assertIsInstance(get_market_data_provider("FYERS"), FyersProvider)

    def test_provider_wraps_quote_payload(self):
        client = Mock()
        client.get_quotes.return_value = {"s": "ok", "d": []}
        provider = FyersProvider(client=client)
        result = provider.get_ltp(["NSE:SBIN-EQ"])
        self.assertEqual(result.provider, "fyers")
        self.assertEqual(result.data_type, "QUOTE_SNAPSHOT")
        self.assertEqual(result.payload, {"s": "ok", "d": []})
        self.assertFalse(result.normalized["quote_access_confirmed"])
        self.assertEqual(result.normalized["freshness"], "UNKNOWN")

    def test_ohlc_uses_quote_snapshot_with_ohlc_fields(self):
        client = Mock()
        client.get_quotes.return_value = {"s": "ok", "d": []}
        result = FyersProvider(client=client).get_ohlc(["NSE:SBIN-EQ"])
        self.assertEqual(result.data_type, "OHLC_QUOTE_SNAPSHOT")

    def test_provider_normalizes_quote_fields_without_claiming_freshness(self):
        client = Mock()
        client.get_quotes.return_value = {
            "s": "ok", "code": 200,
            "d": [{
                "n": "NSE:RELIANCE-EQ", "s": "ok",
                "v": {
                    "lp": 1284.7, "ch": 5.9, "chp": 0.46,
                    "open_price": 1274, "high_price": 1291,
                    "low_price": 1269, "prev_close_price": 1278.8,
                    "bid": 0, "ask": 1284.7, "volume": 13572546,
                    "tt": "1797120000",
                },
            }],
        }
        result = FyersProvider(client=client).get_ltp(["NSE:RELIANCE-EQ"])
        self.assertEqual(result.normalized["quotes"][0]["last_price"], 1284.7)
        self.assertEqual(result.normalized["quotes"][0]["change_percent"], 0.46)
        self.assertEqual(result.normalized["quotes"][0]["volume"], 13572546)
        self.assertTrue(result.normalized["quote_access_confirmed"])
        self.assertEqual(result.normalized["freshness"], "UNKNOWN")
        self.assertIsNone(result.market_timestamp)

    def test_provider_keeps_per_symbol_errors_visible(self):
        client = Mock()
        client.get_quotes.return_value = {
            "s": "ok",
            "d": [{"n": "NSE:BAD", "s": "error", "v": {"errmsg": "Invalid symbol"}}],
        }
        result = FyersProvider(client=client).get_ltp(["NSE:BAD"])
        self.assertFalse(result.normalized["quote_access_confirmed"])
        self.assertEqual(result.normalized["failed_symbols"], 1)
        self.assertEqual(result.normalized["quotes"][0]["status"], "error")


if __name__ == "__main__":
    unittest.main()
