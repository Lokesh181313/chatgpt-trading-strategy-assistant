import json
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fyers_auth import (
    FyersAuthError, configuration_status, create_login_url,
    exchange_auth_code, get_access_token,
)


class _Response:
    status_code = 200
    ok = True

    def json(self):
        return {"s": "ok", "access_token": "test-access-token"}


class FyersAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "FYERS_CLIENT_ID": "TEST-APP-100",
            "FYERS_APP_SECRET": "private-test-secret",
            "FYERS_REDIRECT_URI": "https://example.test/fyers/auth/callback",
            "FYERS_TOKEN_DB": os.path.join(self.temp.name, "tokens.sqlite3"),
        }, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_login_url_uses_registered_redirect_and_random_state(self):
        url = create_login_url()
        params = parse_qs(urlparse(url).query)
        self.assertEqual(params["client_id"], ["TEST-APP-100"])
        self.assertEqual(params["redirect_uri"], ["https://example.test/fyers/auth/callback"])
        self.assertEqual(params["response_type"], ["code"])
        self.assertTrue(params["state"][0])

    def test_exchange_stores_encrypted_token_without_exposing_it(self):
        url = create_login_url()
        state = parse_qs(urlparse(url).query)["state"][0]
        with patch("fyers_auth.requests.post", return_value=_Response()):
            result = exchange_auth_code("sample-auth-code", state)
        self.assertEqual(result, {
            "connected": True, "token_stored": True, "token_value_exposed": False
        })
        self.assertEqual(get_access_token(), "test-access-token")
        self.assertTrue(configuration_status()["stored_access_token"])

    def test_provider_http_error_is_reported_without_secrets(self):
        url = create_login_url()
        state = parse_qs(urlparse(url).query)["state"][0]
        class ErrorResponse:
            status_code = 403
            ok = False

            def json(self):
                return {
                    "code": 1010,
                    "message": "Request blocked",
                    "access_token": "must-not-be-shown",
                }

        with patch("fyers_auth.requests.post", return_value=ErrorResponse()):
            with self.assertRaisesRegex(FyersAuthError, "HTTP 403"):
                exchange_auth_code("sample-auth-code", state)

    def test_state_is_single_use(self):
        url = create_login_url()
        state = parse_qs(urlparse(url).query)["state"][0]
        with patch("fyers_auth.requests.post", return_value=_Response()):
            exchange_auth_code("sample-auth-code", state)
            with self.assertRaises(FyersAuthError):
                exchange_auth_code("sample-auth-code", state)


if __name__ == "__main__":
    unittest.main()
