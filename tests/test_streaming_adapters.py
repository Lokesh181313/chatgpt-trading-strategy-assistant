import os
import unittest
from unittest.mock import patch

from streaming_adapters import (
    FyersDataStream,
    GrowwDataStream,
    StreamingConfigurationError,
)


class StreamingAdapterGuardTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_fyers_requires_credentials_before_importing_sdk(self):
        with self.assertRaisesRegex(StreamingConfigurationError, "FYERS_CLIENT_ID"):
            FyersDataStream(lambda _: None).start(["NSE:SBIN-EQ"])

    @patch.dict(os.environ, {}, clear=True)
    def test_groww_requires_token_before_importing_sdk(self):
        with self.assertRaisesRegex(StreamingConfigurationError, "GROWW_ACCESS_TOKEN"):
            GrowwDataStream(lambda _: None).start([
                {"exchange": "NSE", "segment": "CASH", "exchange_token": "2885"}
            ])

    @patch.dict(os.environ, {"FYERS_CLIENT_ID": "APP", "FYERS_ACCESS_TOKEN": "token"}, clear=True)
    def test_fyers_standard_plan_default_limit_is_100(self):
        with self.assertRaisesRegex(ValueError, "1 to 100 symbols"):
            FyersDataStream(lambda _: None).start(["NSE:SBIN-EQ"] * 101)

    @patch.dict(os.environ, {"FYERS_CLIENT_ID": "APP", "FYERS_ACCESS_TOKEN": "token", "FYERS_MAX_SYMBOLS": "5000"}, clear=True)
    def test_fyers_prime_limit_can_be_configured(self):
        # The next check is the optional SDK import; the symbol-count guard must pass.
        with self.assertRaisesRegex(StreamingConfigurationError, "Install fyers-apiv3"):
            FyersDataStream(lambda _: None).start(["NSE:SBIN-EQ"] * 101)

    @patch.dict(os.environ, {"GROWW_ACCESS_TOKEN": "token"}, clear=True)
    def test_groww_subscription_cap_is_1000(self):
        instruments = [
            {"exchange": "NSE", "segment": "CASH", "exchange_token": str(i)}
            for i in range(1001)
        ]
        with self.assertRaisesRegex(ValueError, "1 to 1000"):
            GrowwDataStream(lambda _: None).start(instruments)


if __name__ == "__main__":
    unittest.main()
