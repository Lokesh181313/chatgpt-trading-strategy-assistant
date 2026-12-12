"""Thread-safe in-process rotation and bounded scan history.

State is intentionally ephemeral: use a durable database before multi-worker deployment.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import RLock
from typing import Any


class ScanCoordinator:
    def __init__(self, history_limit: int = 1000):
        if history_limit < 1:
            raise ValueError("history_limit must be positive")
        self._lock = RLock()
        self._cursors: dict[str, int] = {}
        self._history = deque(maxlen=history_limit)

    @staticmethod
    def key(provider: str, exchange: str, instrument_type: str, query: str | None) -> str:
        return "|".join([
            provider.lower(), exchange.upper(), instrument_type.upper(),
            (query or "").strip().lower(),
        ])

    def reserve_page(self, key: str, total: int, batch_size: int) -> dict[str, Any]:
        if total < 0 or batch_size < 1:
            raise ValueError("total must be non-negative and batch_size positive")
        with self._lock:
            if total == 0:
                self._cursors[key] = 0
                return {"offset": 0, "limit": batch_size, "next_offset": 0}
            offset = self._cursors.get(key, 0) % total
            page_limit = min(batch_size, total - offset)
            next_offset = 0 if offset + page_limit >= total else offset + page_limit
            self._cursors[key] = next_offset
            return {
                "offset": offset, "limit": page_limit,
                "next_offset": next_offset,
            }

    def record(self, scan_key: str, results: list[dict], errors: list[dict]) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        seen: set[str] = set()
        saved = []
        with self._lock:
            for item in results:
                symbol = str(item.get("symbol", "")).strip()
                if not symbol or symbol in seen:
                    continue
                seen.add(symbol)
                entry = {
                    "scan_key": scan_key,
                    "scanned_at": now,
                    "symbol": symbol,
                    "action": item.get("action"),
                    "confluence_score": item.get("confluence_score"),
                    "close": item.get("close"),
                    "provider": item.get("provider"),
                    "data_received_at": item.get("data_received_at"),
                }
                self._history.append(entry)
                saved.append(entry)
            return {
                "recorded": len(saved),
                "duplicates_suppressed": max(0, len(results) - len(saved)),
                "history_size": len(self._history),
                "error_count": len(errors),
            }

    def history(self, limit: int = 100, scan_key: str | None = None) -> list[dict]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock:
            values = list(self._history)
        if scan_key:
            values = [item for item in values if item["scan_key"] == scan_key]
        return values[-limit:][::-1]

    def status(self) -> dict:
        with self._lock:
            return {
                "cursor_count": len(self._cursors),
                "cursors": dict(self._cursors),
                "history_size": len(self._history),
                "history_capacity": self._history.maxlen,
                "persistence": "in_process_only",
            }
