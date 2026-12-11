import io
import json
import unittest
from unittest.mock import patch

from groww_client import GrowwApiError, GrowwReadOnlyClient


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class GrowwReadOnlyClientTests(unittest.TestCase):
    def test_ltp_uses_documented_get_route_and_headers(self):
        client = GrowwReadOnlyClient(token="unit-test-token")
        payload = {"status": "SUCCESS", "payload": {"NSE_NIFTY": 25000.0}}
        with patch("groww_client.urlopen", return_value=FakeResponse(payload)) as mocked:
            result = client.get_ltp(["NSE_NIFTY"], segment="CASH")
        self.assertEqual(result["NSE_NIFTY"], 25000.0)
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "GET")
        self.assertIn("/v1/live-data/ltp?", request.full_url)
        self.assertEqual(request.get_header("X-api-version"), "1.0")
        self.assertEqual(request.get_header("Authorization"), "Bearer unit-test-token")

    def test_missing_token_fails_closed(self):
        client = GrowwReadOnlyClient(token="")
        with self.assertRaises(GrowwApiError):
            client.get_ltp(["NSE_NIFTY"])

    def test_ltp_rejects_more_than_fifty_symbols(self):
        client = GrowwReadOnlyClient(token="unit-test-token")
        with self.assertRaises(ValueError):
            client.get_ltp(["NSE_X"] * 51)

    def test_option_chain_rejects_unsupported_underlying(self):
        client = GrowwReadOnlyClient(token="unit-test-token")
        with self.assertRaises(ValueError):
            client.get_option_chain("NSE", "RELIANCE", "2027-01-28")

    def test_expired_authorization_error_is_sanitized(self):
        from urllib.error import HTTPError
        client = GrowwReadOnlyClient(token="secret-token-never-return-this")
        error = HTTPError("https://api.groww.in", 401, "unauthorized", {}, io.BytesIO(b""))
        with patch("groww_client.urlopen", side_effect=error):
            with self.assertRaises(GrowwApiError) as caught:
                client.get_ltp(["NSE_NIFTY"])
        self.assertNotIn("secret-token", str(caught.exception))


if __name__ == "__main__":
    unittest.main()