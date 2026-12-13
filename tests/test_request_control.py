import unittest

from request_control import ProviderRequestController


class RequestControllerTests(unittest.TestCase):
    def test_retries_rate_limit_then_succeeds(self):
        sleeps = []
        controller = ProviderRequestController(
            min_interval_seconds=0, max_attempts=3,
            base_backoff_seconds=0.1, sleep=sleeps.append,
        )
        attempts = {"n": 0}

        def operation():
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise RuntimeError("Groww HTTP 429: rate limit")
            return {"ok": True}

        self.assertEqual(controller.call("groww", operation), {"ok": True})
        self.assertEqual(attempts["n"], 3)
        self.assertEqual(sleeps, [0.1, 0.2])

    def test_does_not_retry_authentication_failure(self):
        controller = ProviderRequestController(
            min_interval_seconds=0, sleep=lambda _: self.fail("unexpected sleep")
        )
        attempts = {"n": 0}

        def operation():
            attempts["n"] += 1
            raise RuntimeError("FYERS HTTP 403 response.")

        with self.assertRaisesRegex(RuntimeError, "403"):
            controller.call("fyers", operation)
        self.assertEqual(attempts["n"], 1)

    def test_stops_after_maximum_attempts(self):
        controller = ProviderRequestController(
            min_interval_seconds=0, max_attempts=2, sleep=lambda _: None
        )
        attempts = {"n": 0}

        def operation():
            attempts["n"] += 1
            raise RuntimeError("HTTP 503 temporarily unavailable")

        with self.assertRaisesRegex(RuntimeError, "503"):
            controller.call("groww", operation)
        self.assertEqual(attempts["n"], 2)

    def test_classifies_transient_transport_and_server_failures(self):
        controller = ProviderRequestController(min_interval_seconds=0)
        for message in (
            "FYERS HTTP 408 response.",
            "FYERS HTTP 429 response.",
            "FYERS HTTP 503 response.",
            "Unable to reach FYERS market-data API.",
            "Groww API request timed out",
            "Connection reset by peer",
        ):
            with self.subTest(message=message):
                self.assertTrue(controller.retryable(RuntimeError(message)))

    def test_does_not_classify_auth_or_validation_as_retryable(self):
        controller = ProviderRequestController(min_interval_seconds=0)
        for message in (
            "FYERS HTTP 401 response.",
            "FYERS HTTP 403 response.",
            "Invalid symbol",
            "Unsupported FYERS candle resolution.",
            "Historical data failed quality validation",
        ):
            with self.subTest(message=message):
                self.assertFalse(controller.retryable(RuntimeError(message)))

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):
            ProviderRequestController(max_attempts=0)


if __name__ == "__main__":
    unittest.main()
