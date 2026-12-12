"""Provider-aware pacing and bounded retry for transient market-data failures."""
from __future__ import annotations

import os
import time
from threading import Lock


class ProviderRequestController:
    def __init__(self, min_interval_seconds: float = 0.25, max_attempts: int = 3,
                 base_backoff_seconds: float = 0.5, sleep=time.sleep,
                 clock=time.monotonic):
        if min_interval_seconds < 0 or max_attempts < 1 or base_backoff_seconds < 0:
            raise ValueError("Invalid provider request control configuration")
        self.min_interval_seconds = min_interval_seconds
        self.max_attempts = max_attempts
        self.base_backoff_seconds = base_backoff_seconds
        self.sleep = sleep
        self.clock = clock
        self._lock = Lock()
        self._last_request: dict[str, float] = {}

    @staticmethod
    def retryable(exc: Exception) -> bool:
        message = str(exc).lower()
        return any(marker in message for marker in (
            "http 429", "http 500", "http 502", "http 503", "http 504",
            "rate limit", "too many requests", "temporarily unavailable",
            "unable to reach", "timed out",
        ))

    def _pace(self, provider: str) -> None:
        with self._lock:
            now = self.clock()
            previous = self._last_request.get(provider, now)
            delay = max(0.0, self.min_interval_seconds - (now - previous))
            if delay:
                self.sleep(delay)
                now = self.clock()
            self._last_request[provider] = now

    def call(self, provider: str, operation):
        """Pace every attempt and retry only recognized transient/rate-limit errors."""
        provider = provider.lower()
        for attempt in range(self.max_attempts):
            self._pace(provider)
            try:
                return operation()
            except Exception as exc:
                if attempt + 1 >= self.max_attempts or not self.retryable(exc):
                    raise
                self.sleep(self.base_backoff_seconds * (2 ** attempt))
        raise RuntimeError("Unreachable retry controller state")


def controller_from_environment() -> ProviderRequestController:
    return ProviderRequestController(
        min_interval_seconds=float(os.getenv("PROVIDER_MIN_INTERVAL_SECONDS", "0.25")),
        max_attempts=int(os.getenv("PROVIDER_MAX_ATTEMPTS", "3")),
        base_backoff_seconds=float(os.getenv("PROVIDER_RETRY_BACKOFF_SECONDS", "0.5")),
    )
