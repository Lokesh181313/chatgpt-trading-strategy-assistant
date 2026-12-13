"""Persistent notification preferences and retryable delivery outbox.

No transport is enabled by default. External dispatchers must be explicitly
registered by a future, verified provider integration.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Callable

from scan_alerts import has_verified_alert_quality


ALLOWED_CHANNELS = {"email", "push", "webhook"}
SEVERITY_RANK = {"MEDIUM": 1, "HIGH": 2}


class NotificationDeliveryStore:
    def __init__(self, database_path: str = "./data/notifications.sqlite3"):
        self.database_path = database_path
        self._lock = RLock()
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS notification_preferences (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    enabled INTEGER NOT NULL,
                    min_severity TEXT NOT NULL,
                    channels_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                INSERT OR IGNORE INTO notification_preferences
                    (id,enabled,min_severity,channels_json,updated_at)
                VALUES (1,0,'MEDIUM','[]','');
                CREATE TABLE IF NOT EXISTS notification_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_fingerprint TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT,
                    last_error_type TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(alert_fingerprint,channel)
                );
                CREATE INDEX IF NOT EXISTS idx_notification_outbox_due
                    ON notification_outbox(status,next_attempt_at,id);
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def preferences(self) -> dict:
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM notification_preferences WHERE id=1").fetchone()
        return {
            "enabled": bool(row["enabled"]),
            "min_severity": row["min_severity"],
            "channels": json.loads(row["channels_json"]),
            "updated_at": row["updated_at"] or None,
            "available_channels": [],
            "note": "No email, push or webhook dispatcher is configured. Preferences alone never send notifications.",
        }

    def update_preferences(self, enabled: bool, min_severity: str,
                           channels: list[str]) -> dict:
        severity = min_severity.upper()
        normalized = sorted({str(channel).lower() for channel in channels})
        if severity not in SEVERITY_RANK:
            raise ValueError("min_severity must be MEDIUM or HIGH")
        if any(channel not in ALLOWED_CHANNELS for channel in normalized):
            raise ValueError("channels may contain only email, push or webhook")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, closing(self._connect()) as db:
            db.execute("""
                UPDATE notification_preferences
                SET enabled=?,min_severity=?,channels_json=?,updated_at=?
                WHERE id=1
            """, (int(bool(enabled)), severity, json.dumps(normalized), now))
        return self.preferences()

    def enqueue(self, alerts: list[dict]) -> dict:
        prefs = self.preferences()
        if not prefs["enabled"] or not prefs["channels"]:
            return {"queued": 0, "suppressed": len(alerts), "reason": "PREFERENCES_DISABLED"}
        channels = prefs["channels"]
        min_rank = SEVERITY_RANK[prefs["min_severity"]]
        now = datetime.now(timezone.utc).isoformat()
        rows = []
        quality_suppressed = 0
        for alert in alerts:
            if not has_verified_alert_quality(alert):
                quality_suppressed += 1
                continue
            if SEVERITY_RANK.get(str(alert.get("severity", "")).upper(), 0) < min_rank:
                continue
            fingerprint = alert.get("fingerprint")
            if not fingerprint:
                continue
            for channel in channels:
                rows.append((fingerprint, channel, "QUEUED", now, now))
        inserted = 0
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                inserted += db.execute("""
                    INSERT OR IGNORE INTO notification_outbox(
                        alert_fingerprint,channel,status,created_at,updated_at
                    ) VALUES(?,?,?,?,?)
                """, row).rowcount
            db.commit()
        return {
            "queued": inserted,
            "awaiting_dispatch": inserted,
            "duplicates_suppressed": len(rows) - inserted,
            "quality_suppressed": quality_suppressed,
            "note": "No channel dispatcher is registered; no external notification was sent.",
        }

    def dispatch_due(self, dispatchers: dict[str, Callable[[dict], None]] | None = None,
                     max_attempts: int = 3, base_backoff_seconds: float = 30,
                     limit: int = 50) -> dict:
        if max_attempts < 1 or base_backoff_seconds < 0 or not 1 <= limit <= 500:
            raise ValueError("invalid retry or batch configuration")
        dispatchers = dispatchers or {}
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT * FROM notification_outbox
                WHERE status IN ('QUEUED','RETRY_WAIT','NOT_CONFIGURED')
                  AND (next_attempt_at IS NULL OR next_attempt_at<=?)
                ORDER BY id LIMIT ?
            """, (now, limit)).fetchall()
        attempted = sent = failed = waiting = not_configured = 0
        for row in rows:
            dispatcher = dispatchers.get(row["channel"])
            if dispatcher is None:
                with closing(self._connect()) as db:
                    db.execute("""
                        UPDATE notification_outbox SET status='NOT_CONFIGURED',
                        updated_at=? WHERE id=?
                    """, (now, row["id"]))
                not_configured += 1
                continue
            attempted += 1
            try:
                dispatcher({"alert_fingerprint": row["alert_fingerprint"],
                            "channel": row["channel"]})
            except Exception as exc:
                attempts = row["attempts"] + 1
                if attempts >= max_attempts:
                    status, next_at = "FAILED", None
                    failed += 1
                else:
                    delay = base_backoff_seconds * (2 ** (attempts - 1))
                    status = "RETRY_WAIT"
                    next_at = (now_dt + timedelta(seconds=delay)).isoformat()
                    waiting += 1
                with closing(self._connect()) as db:
                    db.execute("""
                        UPDATE notification_outbox
                        SET status=?,attempts=?,next_attempt_at=?,
                            last_error_type=?,updated_at=? WHERE id=?
                    """, (status, attempts, next_at, type(exc).__name__, now, row["id"]))
            else:
                with self._connect() as db:
                    db.execute("""
                        UPDATE notification_outbox
                        SET status='SENT',attempts=attempts+1,
                            next_attempt_at=NULL,last_error_type=NULL,updated_at=?
                        WHERE id=?
                    """, (now, row["id"]))
                sent += 1
        return {"attempted": attempted, "sent": sent, "retry_wait": waiting,
                "failed": failed, "not_configured": not_configured}

    def status(self) -> dict:
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT status,COUNT(*) AS count FROM notification_outbox
                GROUP BY status
            """).fetchall()
        return {
            "preferences": self.preferences(),
            "outbox_counts": {row["status"]: row["count"] for row in rows},
            "delivery_runtime": "MANUAL_DISPATCH_ONLY",
            "note": "No background delivery worker or external channel is enabled.",
        }
