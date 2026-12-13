"""User-scoped alert subscriptions and private FCM delivery outbox."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock

from notification_delivery import SEVERITY_RANK
from scan_alerts import has_verified_alert_quality


class PrivateNotificationStore:
    def __init__(self, database_path="./data/private_notifications.sqlite3"):
        self.database_path = database_path
        self._lock = RLock()
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS user_notification_preferences (
                    user_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    min_severity TEXT NOT NULL DEFAULT 'HIGH',
                    symbols_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS private_notification_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    alert_fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'QUEUED',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at TEXT,
                    last_error_type TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(user_id,alert_fingerprint)
                );
                CREATE INDEX IF NOT EXISTS idx_private_outbox_due
                    ON private_notification_outbox(status,next_attempt_at,id);
                CREATE TABLE IF NOT EXISTS private_device_deliveries (
                    outbox_id INTEGER NOT NULL,
                    device_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error_type TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(outbox_id,device_id)
                );
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def update_preferences(self, user_id: str, enabled: bool,
                           min_severity: str, symbols: list[str]) -> dict:
        severity = str(min_severity).upper()
        if severity not in SEVERITY_RANK:
            raise ValueError("min_severity must be MEDIUM or HIGH")
        normalized = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
        if len(normalized) > 100:
            raise ValueError("maximum 100 subscribed symbols")
        if any(len(s) > 64 for s in normalized):
            raise ValueError("symbol is too long")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, closing(self._connect()) as db:
            db.execute("""
                INSERT INTO user_notification_preferences(
                    user_id,enabled,min_severity,symbols_json,updated_at
                ) VALUES(?,?,?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,
                    min_severity=excluded.min_severity,symbols_json=excluded.symbols_json,
                    updated_at=excluded.updated_at
            """, (user_id, int(bool(enabled)), severity, json.dumps(normalized), now))
        return self.preferences(user_id)

    def preferences(self, user_id: str) -> dict:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM user_notification_preferences WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if row is None:
            return {"enabled": False, "min_severity": "HIGH", "symbols": []}
        return {
            "enabled": bool(row["enabled"]),
            "min_severity": row["min_severity"],
            "symbols": json.loads(row["symbols_json"]),
            "updated_at": row["updated_at"],
        }

    def enqueue_alerts(self, alerts: list[dict]) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        inserted = 0
        quality_suppressed = sum(1 for alert in alerts if not has_verified_alert_quality(alert))
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            users = db.execute(
                "SELECT user_id,min_severity,symbols_json FROM user_notification_preferences WHERE enabled=1"
            ).fetchall()
            for user in users:
                symbols = set(json.loads(user["symbols_json"]))
                if not symbols:
                    continue
                threshold = SEVERITY_RANK[user["min_severity"]]
                for alert in alerts:
                    if not has_verified_alert_quality(alert):
                        continue
                    symbol = str(alert.get("symbol", "")).upper()
                    fingerprint = alert.get("fingerprint")
                    severity = SEVERITY_RANK.get(str(alert.get("severity", "")).upper(), 0)
                    if symbol not in symbols or not fingerprint or severity < threshold:
                        continue
                    inserted += db.execute("""
                        INSERT OR IGNORE INTO private_notification_outbox(
                            user_id,alert_fingerprint,status,created_at,updated_at
                        ) VALUES(?,?,'QUEUED',?,?)
                    """, (user["user_id"], fingerprint, now, now)).rowcount
            db.commit()
        return {"queued": inserted, "quality_suppressed": quality_suppressed,
                "note": "Private per-user delivery queued; no notification sent yet."}

    def due(self, limit=100):
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT * FROM private_notification_outbox
                WHERE status IN ('QUEUED','RETRY_WAIT','NOT_CONFIGURED')
                  AND (next_attempt_at IS NULL OR next_attempt_at<=?)
                ORDER BY id LIMIT ?
            """, (now, limit)).fetchall()
        return [dict(row) for row in rows]

    def claim_due(self, limit=100, lease_seconds=300):
        """Atomically lease a batch so concurrent admin dispatch requests cannot double-send."""
        if not 1 <= limit <= 500 or lease_seconds < 30:
            raise ValueError("invalid claim configuration")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        lease_until = (now_dt + timedelta(seconds=lease_seconds)).isoformat()
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""
                SELECT id FROM private_notification_outbox
                WHERE status IN ('QUEUED','RETRY_WAIT','NOT_CONFIGURED')
                  AND (next_attempt_at IS NULL OR next_attempt_at<=?)
                   OR status='SENDING' AND next_attempt_at<=?
                ORDER BY id LIMIT ?
            """, (now, now, limit)).fetchall()
            ids = [row["id"] for row in rows]
            for row_id in ids:
                db.execute("""
                    UPDATE private_notification_outbox
                    SET status='SENDING',next_attempt_at=?,updated_at=?
                    WHERE id=?
                """, (lease_until, now, row_id))
            db.commit()
            if not ids:
                return []
            placeholders = ",".join("?" for _ in ids)
            claimed = db.execute(
                f"SELECT * FROM private_notification_outbox WHERE id IN ({placeholders}) ORDER BY id",
                ids,
            ).fetchall()
        return [dict(row) for row in claimed]

    def device_delivery(self, outbox_id: int, device_id: str) -> dict | None:
        with closing(self._connect()) as db:
            row = db.execute("""
                SELECT * FROM private_device_deliveries
                WHERE outbox_id=? AND device_id=?
            """, (outbox_id, device_id)).fetchone()
        return dict(row) if row else None

    def mark_device(self, outbox_id: int, device_id: str, status: str,
                    error_type: str | None = None):
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, closing(self._connect()) as db:
            db.execute("""
                INSERT INTO private_device_deliveries(
                    outbox_id,device_id,status,attempts,last_error_type,updated_at
                ) VALUES(?,?,?,1,?,?)
                ON CONFLICT(outbox_id,device_id) DO UPDATE SET
                    status=excluded.status,attempts=private_device_deliveries.attempts+1,
                    last_error_type=excluded.last_error_type,updated_at=excluded.updated_at
            """, (outbox_id, device_id, status, error_type, now))

    def finish(self, outbox_id: int, status: str, error_type=None,
               retry_seconds=30):
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        with self._lock, closing(self._connect()) as db:
            row = db.execute(
                "SELECT attempts FROM private_notification_outbox WHERE id=?",
                (outbox_id,),
            ).fetchone()
            attempts = (row["attempts"] if row else 0) + (1 if status != "SENT" else 0)
            if status == "RETRY_WAIT":
                next_at = (now_dt + timedelta(seconds=retry_seconds)).isoformat()
            elif status == "NOT_CONFIGURED":
                next_at = (now_dt + timedelta(seconds=300)).isoformat()
            else:
                next_at = None
            db.execute("""
                UPDATE private_notification_outbox
                SET status=?,attempts=?,next_attempt_at=?,last_error_type=?,updated_at=?
                WHERE id=?
            """, (status, attempts, next_at, error_type, now, outbox_id))

    def status(self, user_id: str | None = None):
        with closing(self._connect()) as db:
            if user_id:
                rows = db.execute("""
                    SELECT status,COUNT(*) AS n FROM private_notification_outbox
                    WHERE user_id=? GROUP BY status
                """, (user_id,)).fetchall()
            else:
                rows = db.execute("""
                    SELECT status,COUNT(*) AS n FROM private_notification_outbox GROUP BY status
                """).fetchall()
        return {r["status"]: r["n"] for r in rows}
