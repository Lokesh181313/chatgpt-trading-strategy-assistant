import os
import tempfile
import unittest
from unittest.mock import patch

import app as api
from notification_delivery import NotificationDeliveryStore


class NotificationPreferencesApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = NotificationDeliveryStore(os.path.join(self.temp.name, "notifications.sqlite3"))

    def tearDown(self):
        self.temp.cleanup()

    def test_settings_require_configured_secret(self):
        from fastapi import HTTPException
        request = api.NotificationPreferencesRequest(enabled=True, min_severity="HIGH", channels=["email"])
        with patch.object(api, "notification_delivery_store", self.store), patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                api.update_scanner_notification_preferences(request, "anything")
        self.assertEqual(raised.exception.status_code, 503)

    def test_settings_reject_wrong_secret(self):
        from fastapi import HTTPException
        request = api.NotificationPreferencesRequest(enabled=True, min_severity="HIGH", channels=["email"])
        with patch.object(api, "notification_delivery_store", self.store), patch.dict(os.environ, {"NOTIFICATION_SETTINGS_KEY": "secret"}):
            with self.assertRaises(HTTPException) as raised:
                api.update_scanner_notification_preferences(request, "wrong")
        self.assertEqual(raised.exception.status_code, 401)

    def test_settings_update_with_private_secret(self):
        request = api.NotificationPreferencesRequest(enabled=True, min_severity="HIGH", channels=["email"])
        with patch.object(api, "notification_delivery_store", self.store), patch.dict(os.environ, {"NOTIFICATION_SETTINGS_KEY": "secret"}):
            response = api.update_scanner_notification_preferences(request, "secret")
        self.assertTrue(response["enabled"])
        self.assertEqual(response["min_severity"], "HIGH")
        self.assertEqual(response["channels"], ["email"])


if __name__ == "__main__":
    unittest.main()
