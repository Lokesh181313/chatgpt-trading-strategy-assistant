import asyncio
import json
import os
import unittest
from unittest.mock import patch

import app as api


class BackgroundScannerLifespanTests(unittest.TestCase):
    def test_disabled_by_default(self):
        env = {
            "BACKGROUND_SCANNER_ENABLED": "false",
            "SCAN_STATE_DB": os.path.join(os.getcwd(), "test-data", "lifespan-disabled.sqlite3"),
        }
        with patch.dict(os.environ, env, clear=False):
            async def run():
                async with api.lifespan(api.app):
                    status = api.get_background_scan_status()
                    self.assertEqual(status["state"], "DISABLED")
            asyncio.run(run())

    def test_enabled_worker_starts_and_stops_with_app(self):
        config = {
            "provider": "fyers", "start_time": "2026-01-01",
            "end_time": "2026-01-02",
        }
        env = {
            "BACKGROUND_SCANNER_ENABLED": "true",
            "BACKGROUND_SCANNER_CONFIG": json.dumps(config),
            "BACKGROUND_SCANNER_INTERVAL_SECONDS": "10",
            "SCAN_STATE_DB": os.path.join(os.getcwd(), "test-data", "lifespan-enabled.sqlite3"),
        }
        calls = []

        async def run():
            with patch.dict(os.environ, env, clear=False), patch.object(
                api, "scan_next_universe_page", side_effect=lambda req: calls.append(req)
            ):
                async with api.lifespan(api.app):
                    worker = api.background_scan_worker
                    self.assertIsNotNone(worker)
                    for _ in range(100):
                        if calls:
                            break
                        await asyncio.sleep(0.01)
                    self.assertTrue(calls)
                    self.assertIn(api.get_background_scan_status()["state"], {"SCANNING", "WAITING"})
                self.assertEqual(api.get_background_scan_status()["state"], "STOPPED")
        asyncio.run(run())

    def test_invalid_worker_configuration_fails_closed(self):
        env = {
            "BACKGROUND_SCANNER_ENABLED": "true",
            "BACKGROUND_SCANNER_CONFIG": "{invalid",
        }
        async def run():
            with patch.dict(os.environ, env, clear=False):
                async with api.lifespan(api.app):
                    self.assertEqual(api.get_background_scan_status()["state"], "CONFIG_ERROR")
                    self.assertFalse(api.get_background_scan_status()["enabled"])
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
