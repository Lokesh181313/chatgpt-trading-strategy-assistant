import unittest

from provider_registry import get_provider_statuses


class ProviderRegistryTests(unittest.TestCase):
    def test_groww_is_implemented_but_connection_is_not_assumed(self):
        result = get_provider_statuses({"GROWW_ACCESS_TOKEN": "dummy"})
        groww = result["providers"]["groww"]
        self.assertEqual(groww["integration_status"], "IMPLEMENTED")
        self.assertTrue(groww["credentials_configured"])
        self.assertEqual(groww["connection_status"], "NOT_CHECKED_CREDENTIAL_CONFIGURED")
        self.assertEqual(groww["account_permissions"], "NOT_VERIFIED")

    def test_missing_groww_credential_is_reported(self):
        result = get_provider_statuses({})
        groww = result["providers"]["groww"]
        self.assertFalse(groww["credentials_configured"])
        self.assertEqual(groww["connection_status"], "CREDENTIAL_NOT_CONFIGURED")

    def test_fyers_is_not_claimed_as_integrated(self):
        result = get_provider_statuses({})
        fyers = result["providers"]["fyers"]
        self.assertEqual(fyers["integration_status"], "NOT_IMPLEMENTED")
        self.assertEqual(
            fyers["connection_status"],
            "NOT_AVAILABLE_INTEGRATION_NOT_IMPLEMENTED",
        )

    def test_order_execution_is_disabled_for_every_provider(self):
        result = get_provider_statuses({"GROWW_ACCESS_TOKEN": "dummy"})
        for provider in result["providers"].values():
            self.assertEqual(provider["capabilities"]["order_execution"], "DISABLED")


if __name__ == "__main__":
    unittest.main()
