"""Optional background scan worker with bounded lifecycle and health state."""
from __future__ import annotations

from threading import Event, Lock, Thread
from datetime import datetime, timezone


class BackgroundScanWorker:
    def __init__(self, callback, interval_seconds: float = 300,
                 shutdown_timeout_seconds: float = 10):
        if interval_seconds < 10:
            raise ValueError("interval_seconds must be at least 10")
        if shutdown_timeout_seconds <= 0:
            raise ValueError("shutdown_timeout_seconds must be positive")
        self.callback = callback
        self.interval_seconds = interval_seconds
        self.shutdown_timeout_seconds = shutdown_timeout_seconds
        self._stop = Event()
        self._lock = Lock()
        self._thread = None
        self._status = {
            "state": "STOPPED", "enabled": False, "last_started_at": None,
            "last_completed_at": None, "last_success_at": None,
            "last_error_type": None, "consecutive_failures": 0,
            "runs": 0, "interval_seconds": interval_seconds,
        }

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return dict(self._status)
            self._stop.clear()
            self._status.update({
                "state": "STARTING", "enabled": True,
                "last_started_at": self._now(),
            })
            self._thread = Thread(
                target=self._run, name="market-scan-worker", daemon=True
            )
            self._thread.start()
            return dict(self._status)

    def _run(self):
        with self._lock:
            self._status["state"] = "RUNNING"
        while not self._stop.is_set():
            with self._lock:
                self._status["state"] = "SCANNING"
            try:
                self.callback()
                with self._lock:
                    self._status["runs"] += 1
                    self._status["consecutive_failures"] = 0
                    self._status["last_success_at"] = self._now()
                    self._status["last_error_type"] = None
            except Exception as exc:
                with self._lock:
                    self._status["runs"] += 1
                    self._status["consecutive_failures"] += 1
                    self._status["last_error_type"] = type(exc).__name__
            finally:
                with self._lock:
                    self._status["last_completed_at"] = self._now()
                    if not self._stop.is_set():
                        self._status["state"] = "WAITING"
            if self._stop.wait(self.interval_seconds):
                break
        with self._lock:
            self._status["state"] = "STOPPED"
            self._status["enabled"] = False

    def stop(self):
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=self.shutdown_timeout_seconds)
        with self._lock:
            alive = bool(thread and thread.is_alive())
            self._status["state"] = "STOPPING" if alive else "STOPPED"
            self._status["enabled"] = alive
            self._status["shutdown_timed_out"] = alive
            return dict(self._status)

    def status(self):
        with self._lock:
            return dict(self._status)
