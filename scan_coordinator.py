"""SQLite-backed shared scan cursors and bounded scan history."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
from threading import RLock
from typing import Any


class ScanCoordinator:
    def __init__(self, history_limit: int = 1000, database_path: str | None = None):
        if history_limit < 1:
            raise ValueError("history_limit must be positive")
        self.history_limit = history_limit
        self.database_path = database_path or os.getenv(
            "SCAN_STATE_DB", "./data/scan_state.sqlite3"
        )
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scan_cursors (
                    scan_key TEXT PRIMARY KEY,
                    next_offset INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS scan_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_key TEXT NOT NULL,
                    scanned_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    action TEXT,
                    confluence_score REAL,
                    close REAL,
                    provider TEXT,
                    data_received_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_scan_history_key_id
                    ON scan_history(scan_key, id DESC);
                CREATE INDEX IF NOT EXISTS idx_scan_history_id
                    ON scan_history(id DESC);
                CREATE TABLE IF NOT EXISTS scan_retry_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_key TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    error_category TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    next_retry_at TEXT NOT NULL,
                    lease_until TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(scan_key, symbol)
                );
                CREATE INDEX IF NOT EXISTS idx_scan_retry_due
                    ON scan_retry_queue(status, next_retry_at, id);
            """)
            retry_columns = {
                row["name"] for row in db.execute("PRAGMA table_info(scan_retry_queue)")
            }
            if "lease_until" not in retry_columns:
                db.execute("ALTER TABLE scan_retry_queue ADD COLUMN lease_until TEXT")
            db.execute("""
                DELETE FROM scan_history WHERE id NOT IN
                (SELECT id FROM scan_history ORDER BY id DESC LIMIT ?)
            """, (self.history_limit,))

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def key(provider: str, exchange: str, instrument_type: str, query: str | None) -> str:
        return "|".join([
            provider.lower(), exchange.upper(), instrument_type.upper(),
            (query or "").strip().lower(),
        ])

    def reserve_page(self, key: str, total: int, batch_size: int) -> dict[str, Any]:
        """Preview the next page without advancing the durable cursor."""
        if total < 0 or batch_size < 1:
            raise ValueError("total must be non-negative and batch_size positive")
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT next_offset FROM scan_cursors WHERE scan_key=?", (key,)
            ).fetchone()
        current_cursor = row["next_offset"] if row else 0
        if total == 0:
            offset, page_limit, next_offset = 0, batch_size, 0
        else:
            offset = current_cursor % total
            page_limit = min(batch_size, total - offset)
            next_offset = 0 if offset + page_limit >= total else offset + page_limit
        return {
            "offset": offset, "limit": page_limit, "next_offset": next_offset,
            "expected_cursor": current_cursor, "universe_total": total,
        }

    def commit_page(
        self, key: str, offset: int, next_offset: int,
        expected_cursor: int | None = None,
    ) -> bool:
        """Advance only after completion; compare-and-set prevents stale commits."""
        if offset < 0 or next_offset < 0 or (expected_cursor is not None and expected_cursor < 0):
            raise ValueError("page offsets must be non-negative")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT next_offset FROM scan_cursors WHERE scan_key=?", (key,)
            ).fetchone()
            current = row["next_offset"] if row else 0
            expected = offset if expected_cursor is None else expected_cursor
            if current != expected:
                db.rollback()
                return False
            db.execute("""
                INSERT INTO scan_cursors(scan_key,next_offset,updated_at)
                VALUES(?,?,?)
                ON CONFLICT(scan_key) DO UPDATE SET
                    next_offset=excluded.next_offset, updated_at=excluded.updated_at
            """, (key, next_offset, now))
            db.commit()
        return True

    def record(self, scan_key: str, results: list[dict], errors: list[dict]) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        seen: set[str] = set()
        rows = []
        for item in results:
            symbol = str(item.get("symbol", "")).strip()
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            rows.append((
                scan_key, now, symbol, item.get("signal", item.get("action")),
                item.get("score", item.get("confluence_score")),
                item.get("data", {}).get("last_close", item.get("close")),
                item.get("provider"), item.get("data_received_at"),
            ))
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.executemany("""
                INSERT INTO scan_history(
                    scan_key,scanned_at,symbol,action,confluence_score,
                    close,provider,data_received_at
                ) VALUES(?,?,?,?,?,?,?,?)
            """, rows)
            db.execute("""
                DELETE FROM scan_history WHERE id NOT IN
                (SELECT id FROM scan_history ORDER BY id DESC LIMIT ?)
            """, (self.history_limit,))
            size = db.execute("SELECT COUNT(*) AS n FROM scan_history").fetchone()["n"]
            db.commit()
        return {
            "recorded": len(rows),
            "duplicates_suppressed": max(0, len(results) - len(rows)),
            "history_size": size,
            "error_count": len(errors),
        }


    def enqueue_retries(
        self, scan_key: str, errors: list[dict],
        retry_delay_seconds: int = 60,
    ) -> dict:
        """Persist retryable instrument failures without storing credentials or request payloads."""
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds must be non-negative")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        next_retry = (now_dt.timestamp() + retry_delay_seconds)
        next_retry_at = datetime.fromtimestamp(next_retry, timezone.utc).isoformat()
        rows = []
        for item in errors:
            symbol = str(item.get("symbol", "")).strip()
            if not symbol or item.get("retryable") is not True:
                continue
            rows.append((
                scan_key, symbol,
                str(item.get("error_category", "transient_provider_failure"))[:80],
                str(item.get("error", "Temporary scan failure."))[:500],
                next_retry_at, now, now,
            ))
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                db.execute("""
                    INSERT INTO scan_retry_queue(
                        scan_key,symbol,error_category,error_message,
                        next_retry_at,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(scan_key,symbol) DO UPDATE SET
                        error_category=excluded.error_category,
                        error_message=excluded.error_message,
                        updated_at=excluded.updated_at
                """, row)
            db.commit()
        return {"queued": len(rows), "ignored_non_retryable": len(errors) - len(rows)}

    def claim_due_retries(
        self, scan_key: str, limit: int = 20, lease_seconds: int = 120,
    ) -> list[dict]:
        """Atomically lease due retries; expired claims become eligible again."""
        if not 1 <= limit <= 500 or lease_seconds < 1:
            raise ValueError("limit must be 1..500 and lease_seconds must be positive")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        lease_until = datetime.fromtimestamp(
            now_dt.timestamp() + lease_seconds, timezone.utc
        ).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""
                SELECT id FROM scan_retry_queue
                WHERE scan_key=? AND (
                    (status='PENDING' AND next_retry_at<=?) OR
                    (status='CLAIMED' AND lease_until IS NOT NULL AND lease_until<=?)
                )
                ORDER BY next_retry_at,id LIMIT ?
            """, (scan_key, now, now, limit)).fetchall()
            ids = [row["id"] for row in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                db.execute(f"""
                    UPDATE scan_retry_queue
                    SET status='CLAIMED',lease_until=?,updated_at=?
                    WHERE id IN ({placeholders})
                """, (lease_until, now, *ids))
            claimed = []
            if ids:
                placeholders = ",".join("?" for _ in ids)
                claimed = [dict(row) for row in db.execute(f"""
                    SELECT id,scan_key,symbol,error_category,error_message,
                           attempts,status,next_retry_at,lease_until
                    FROM scan_retry_queue WHERE id IN ({placeholders})
                    ORDER BY next_retry_at,id
                """, ids).fetchall()]
            db.commit()
        return claimed

    def due_retries(self, scan_key: str, limit: int = 50) -> list[dict]:
        """Return due retry metadata; callers must claim/complete before dispatch."""
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            rows = db.execute("""
                SELECT id,scan_key,symbol,error_category,error_message,
                       attempts,status,next_retry_at,lease_until
                FROM scan_retry_queue
                WHERE scan_key=? AND status='PENDING' AND next_retry_at<=?
                ORDER BY next_retry_at,id LIMIT ?
            """, (scan_key, now, limit)).fetchall()
        return [dict(row) for row in rows]

    def finish_retry(
        self, retry_id: int, *, success: bool,
        retry_delay_seconds: int = 60, terminal: bool = False,
    ) -> bool:
        """Mark a retry complete, schedule another attempt, or terminate it."""
        if retry_id < 1 or retry_delay_seconds < 0:
            raise ValueError("retry_id must be positive and delay non-negative")
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        next_retry = datetime.fromtimestamp(
            now_dt.timestamp() + retry_delay_seconds, timezone.utc
        ).isoformat()
        status = "RESOLVED" if success else "FAILED" if terminal else "PENDING"
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT attempts,status FROM scan_retry_queue WHERE id=?", (retry_id,)
            ).fetchone()
            if row is None or row["status"] != "CLAIMED":
                db.rollback()
                return False
            db.execute("""
                UPDATE scan_retry_queue
                SET attempts=?,status=?,next_retry_at=?,updated_at=?,lease_until=NULL
                WHERE id=? AND status='CLAIMED'
            """, (
                row["attempts"] + (0 if success else 1),
                status, next_retry, now, retry_id,
            ))
            db.commit()
        return True

    def retry_queue_status(self, scan_key: str | None = None) -> dict:
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        with self._connect() as db:
            if scan_key:
                rows = db.execute("""
                    SELECT status,COUNT(*) AS n FROM scan_retry_queue
                    WHERE scan_key=? GROUP BY status
                """, (scan_key,)).fetchall()
                oldest = db.execute("""
                    SELECT MIN(created_at) AS created_at FROM scan_retry_queue
                    WHERE scan_key=? AND status='PENDING'
                """, (scan_key,)).fetchone()["created_at"]
                expired = db.execute("""
                    SELECT COUNT(*) AS n FROM scan_retry_queue
                    WHERE scan_key=? AND status='CLAIMED' AND lease_until IS NOT NULL
                      AND lease_until<=?
                """, (scan_key, now_iso)).fetchone()["n"]
            else:
                rows = db.execute("""
                    SELECT status,COUNT(*) AS n FROM scan_retry_queue
                    GROUP BY status
                """).fetchall()
                oldest = db.execute("""
                    SELECT MIN(created_at) AS created_at FROM scan_retry_queue
                    WHERE status='PENDING'
                """).fetchone()["created_at"]
                expired = db.execute("""
                    SELECT COUNT(*) AS n FROM scan_retry_queue
                    WHERE status='CLAIMED' AND lease_until IS NOT NULL AND lease_until<=?
                """, (now_iso,)).fetchone()["n"]
        counts = {row["status"]: row["n"] for row in rows}
        oldest_age = None
        if oldest:
            try:
                oldest_dt = datetime.fromisoformat(oldest)
                if oldest_dt.tzinfo is not None:
                    oldest_age = max(0, int((now - oldest_dt.astimezone(timezone.utc)).total_seconds()))
            except (TypeError, ValueError):
                oldest_age = None
        return {
            "pending": counts.get("PENDING", 0),
            "claimed": counts.get("CLAIMED", 0),
            "resolved": counts.get("RESOLVED", 0),
            "failed_terminal": counts.get("FAILED", 0),
            "oldest_pending_created_at": oldest,
            "oldest_pending_age_seconds": oldest_age,
            "expired_claims": expired,
            "queue_health": "RECOVERY_REQUIRED" if expired else "HEALTHY",
        }

    def history(self, limit: int = 100, scan_key: str | None = None) -> list[dict]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            if scan_key:
                rows = db.execute("""
                    SELECT scan_key,scanned_at,symbol,action,confluence_score,
                           close,provider,data_received_at
                    FROM scan_history WHERE scan_key=? ORDER BY id DESC LIMIT ?
                """, (scan_key, limit)).fetchall()
            else:
                rows = db.execute("""
                    SELECT scan_key,scanned_at,symbol,action,confluence_score,
                           close,provider,data_received_at
                    FROM scan_history ORDER BY id DESC LIMIT ?
                """, (limit,)).fetchall()
        return [dict(row) for row in rows]

    def status(self) -> dict:
        with self._connect() as db:
            cursors = db.execute(
                "SELECT scan_key,next_offset FROM scan_cursors ORDER BY scan_key"
            ).fetchall()
            size = db.execute("SELECT COUNT(*) AS n FROM scan_history").fetchone()["n"]
        return {
            "cursor_count": len(cursors),
            "cursors": {row["scan_key"]: row["next_offset"] for row in cursors},
            "history_size": size,
            "history_capacity": self.history_limit,
            "persistence": "sqlite_shared_file",
            "database_path_configured": bool(self.database_path),
        }
