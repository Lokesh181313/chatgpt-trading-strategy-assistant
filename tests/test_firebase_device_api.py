import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from cryptography.fernet import Fernet

import app as api
from device_registry import DeviceTokenRegistry
from firebase_auth import verify_firebase_bearer


class FirebaseDeviceApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DeviceTokenRegistry(
            os.path.join(self.temp.name, "devices.sqlite3"),
            Fernet.generate_key().decode(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_bearer_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            verify_firebase_bearer(None)
        self.assertEqual(raised.exception.status_code, 401)

    def test_missing_firebase_server_configuration_returns_503(self):
        from firebase_auth import _firebase_app
        _firebase_app.cache_clear()
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                verify_firebase_bearer(
                    HTTPAuthorizationCredentials(scheme="Bearer", credentials="dummy")
                )
        self.assertEqual(raised.exception.status_code, 503)
        _firebase_app.cache_clear()

    def test_register_and_list_never_return_token(self):
        request = api.DeviceRegistrationRequest(
            device_id="android-device-001", platform="android", fcm_token="x" * 80
        )
        with patch.object(api, "device_token_registry", self.store):
            result = api.register_notification_device(request, user_id="firebase-uid-1")
            listed = api.list_notification_devices(user_id="firebase-uid-1")
        self.assertNotIn("fcm_token", result)
        self.assertNotIn("token", result)
        self.assertNotIn("token", listed["devices"][0])
        self.assertEqual(len(listed["devices"]), 1)

    def test_user_scoped_delete(self):
        self.store.register("firebase-uid-1", "android-device-001", "android", "y" * 80)
        with patch.object(api, "device_token_registry", self.store):
            from fastapi import HTTPException
            with self.assertRaises(HTTPException) as raised:
                api.remove_notification_device("android-device-001", user_id="firebase-uid-2")
            self.assertEqual(raised.exception.status_code, 404)
            result = api.remove_notification_device("android-device-001", user_id="firebase-uid-1")
        self.assertTrue(result["removed"])


if __name__ == "__main__":
    unittest.main()
