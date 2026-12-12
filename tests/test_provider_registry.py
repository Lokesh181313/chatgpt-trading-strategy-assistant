import unittest

from provider_registry import get_provider_statuses


class ProviderRegistryTests(unittest.TestCase):
    def test_fyers_is_default_primary_market_data_provider(self):
        result = get_provider_statuses({})
        self.assertEqual(result["selected_provider"], "fyers")
        self.assertEqual(result["mode"], "READ_ONLY")

    def test_primary_market_data_provider_can_be_overridden(self):
        result = get_provider_statuses({"PRIMARY_MARKET_DATA_PROVIDER": "groww"})
        self.assertEqual(result["selected_provider"], "groww")

    def test_invalid_primary_market_data_provider_is_not_selected(self):
        result = get_provider_statuses({"PRIMARY_MARKET_DATA_PROVIDER": "unknown"})
        self.assertIsNone(result["selected_provider"])

    def test_groww_is_implemented_but_connection_is_not_assumed(self):
        result = get_provider_statuses({"GROWW_ACCESS_TOKEN": "dummy"})
        groww = result["providers"]["groww"]
        self.assertEqual(groww["integration_status"], "IMPLEMENTED")
        self.assertTrue(groww["credentials_configured"])
        self.assertEqual(groww["connection_status"], "NOT_CHECKED_CREDENTIALS_CONFIGURED")
        self.assertEqual(groww["account_permissions"], "NOT_VERIFIED")

    def test_missing_groww_credential_is_reported(self):
        result = get_provider_statuses({})
        groww = result["providers"]["groww"]
        self.assertFalse(groww["credentials_configured"])
        self.assertEqual(groww["connection_status"], "CREDENTIALS_NOT_CONFIGURED")

    def test_fyers_is_implemented_but_requires_both_credentials(self):
        result = get_provider_statuses({"FYERS_CLIENT_ID": "APP-100"})
        fyers = result["providers"]["fyers"]
        self.assertEqual(fyers["integration_status"], "IMPLEMENTED")
        self.assertFalse(fyers["credentials_configured"])
        self.assertEqual(fyers["connection_status"], "CREDENTIALS_NOT_CONFIGURED")
        self.assertEqual(fyers["capabilities"]["streaming_websocket"], "IMPLEMENTED_ADAPTER_PENDING_ACCOUNT_VERIFICATION")

    def test_fyers_credentials_do_not_claim_live_connection_or_permission(self):
        result = get_provider_statuses({
            "FYERS_CLIENT_ID": "APP-100",
            "FYERS_APP_SECRET": "dummy-secret",
            "FYERS_REDIRECT_URI": "https://example.test/fyers/auth/callback",
        })
        fyers = result["providers"]["fyers"]
        self.assertTrue(fyers["credentials_configured"])
        self.assertEqual(fyers["connection_status"], "AUTH_REQUIRED")
        self.assertEqual(fyers["account_permissions"], "NOT_VERIFIED")
        self.assertEqual(fyers["capabilities"]["streaming_websocket"], "IMPLEMENTED_ADAPTER_PENDING_ACCOUNT_VERIFICATION")
        self.assertEqual(fyers["capabilities"]["market_depth"], "IMPLEMENTED_VIA_FEED_ADAPTER_PENDING_ACCOUNT_VERIFICATION")

    def test_order_execution_is_disabled_for_every_provider(self):
        result = get_provider_statuses({
            "GROWW_ACCESS_TOKEN": "dummy",
            "FYERS_CLIENT_ID": "APP-100",
            "FYERS_ACCESS_TOKEN": "dummy",
        })
        for provider in result["providers"].values():
            self.assertEqual(provider["capabilities"]["order_execution"], "DISABLED")


if __name__ == "__main__":
    unittest.main()
