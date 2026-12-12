import threading
import time
import unittest

from background_scan_worker import BackgroundScanWorker


class BackgroundScanWorkerTests(unittest.TestCase):
    def test_runs_callback_and_stops_gracefully(self):
        completed = threading.Event()
        calls = []

        def callback():
            calls.append(1)
            completed.set()

        worker = BackgroundScanWorker(callback, interval_seconds=10)
        worker.start()
        self.assertTrue(completed.wait(2))
        status = worker.stop()
        self.assertEqual(status["state"], "STOPPED")
        self.assertEqual(status["runs"], 1)
        self.assertEqual(status["consecutive_failures"], 0)

    def test_records_failure_without_exposing_exception_message(self):
        attempted = threading.Event()

        def callback():
            attempted.set()
            raise RuntimeError("sensitive broker response")

        worker = BackgroundScanWorker(callback, interval_seconds=10)
        worker.start()
        self.assertTrue(attempted.wait(2))
        status = worker.stop()
        self.assertEqual(status["consecutive_failures"], 1)
        self.assertEqual(status["last_error_type"], "RuntimeError")
        self.assertNotIn("sensitive", str(status))

    def test_rejects_too_frequent_schedule(self):
        with self.assertRaises(ValueError):
            BackgroundScanWorker(lambda: None, interval_seconds=1)

    def test_repeated_start_does_not_create_duplicate_worker(self):
        completed = threading.Event()
        worker = BackgroundScanWorker(completed.set, interval_seconds=10)
        worker.start()
        first_thread = worker._thread
        worker.start()
        self.assertIs(worker._thread, first_thread)
        self.assertTrue(completed.wait(2))
        worker.stop()


if __name__ == "__main__":
    unittest.main()
