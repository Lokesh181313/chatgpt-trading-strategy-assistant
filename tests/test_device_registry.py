import os
import tempfile
import unittest

from cryptography.fernet import Fernet

from device_registry import DeviceRegistryConfigurationError, DeviceTokenRegistry


class DeviceTokenRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.key = Fernet.generate_key().decode()
        self.store = DeviceTokenRegistry(os.path.join(self.temp.name, "devices.sqlite3"), self.key)

    def tearDown(self):
        self.temp.cleanup()

    def test_registration_stores_encrypted_token_and_list_hides_it(self):
        token = "a" * 80
        result = self.store.register("uid-A", "android-device-001", "android", token)
        self.assertTrue(result["registered"])
        self.assertNotIn("token", result)
        listed = self.store.list_devices("uid-A")
        self.assertEqual(len(listed), 1)
        self.assertNotIn("token", listed[0])
        self.assertEqual(self.store.get_tokens_for_user("uid-A")[0]["token"], token)

    def test_users_cannot_list_or_remove_each_others_devices(self):
        self.store.register("uid-A", "android-device-001", "android", "a" * 80)
        self.assertEqual(self.store.list_devices("uid-B"), [])
        self.assertFalse(self.store.remove("uid-B", "android-device-001"))
        self.assertEqual(len(self.store.list_devices("uid-A")), 1)

    def test_token_cannot_be_claimed_by_another_user(self):
        token = "b" * 80
        self.store.register("uid-A", "android-device-001", "android", token)
        with self.assertRaises(ValueError):
            self.store.register("uid-B", "android-device-002", "android", token)

    def test_token_rotation_replaces_existing_device_token(self):
        self.store.register("uid-A", "android-device-001", "android", "c" * 80)
        self.store.register("uid-A", "android-device-001", "android", "d" * 80)
        self.assertEqual(self.store.get_tokens_for_user("uid-A")[0]["token"], "d" * 80)

    def test_removal_revokes_device_record(self):
        self.store.register("uid-A", "android-device-001", "android", "e" * 80)
        self.assertTrue(self.store.remove("uid-A", "android-device-001"))
        self.assertEqual(self.store.get_tokens_for_user("uid-A"), [])

    def test_missing_encryption_key_fails_closed(self):
        store = DeviceTokenRegistry(os.path.join(self.temp.name, "locked.sqlite3"), "")
        with self.assertRaises(DeviceRegistryConfigurationError):
            store.register("uid-A", "android-device-001", "android", "f" * 80)

    def test_limits_registered_devices_per_user(self):
        for index in range(10):
            self.store.register(
                "uid-A", f"android-device-{index:03d}", "android",
                chr(65 + index) * 80,
            )
        with self.assertRaises(ValueError):
            self.store.register("uid-A", "android-device-999", "android", "z" * 80)

    def test_rejects_invalid_device_id_platform_and_token(self):
        with self.assertRaises(ValueError):
            self.store.register("uid-A", "bad", "android", "g" * 80)
        with self.assertRaises(ValueError):
            self.store.register("uid-A", "android-device-001", "ios", "g" * 80)
        with self.assertRaises(ValueError):
            self.store.register("uid-A", "android-device-001", "android", "short")


if __name__ == "__main__":
    unittest.main()
