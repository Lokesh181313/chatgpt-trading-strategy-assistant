"""Persistent, deduplicated review alerts from technical scan results.

These are screening events, not live-market notifications or trade instructions.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock


def has_verified_alert_quality(alert: dict) -> bool:
    """Return true only when persisted alert evidence satisfies the signal gate."""
    if not isinstance(alert, dict):
        return False
    evidence = alert.get("evidence")
    quality = alert.get("data_quality")
    if not isinstance(quality, dict) and isinstance(evidence, dict):
        quality = evidence.get("data_quality")
    required_true = (
        "signal_eligible", "entitlement_verified", "timestamps_valid",
        "completed_candles", "gaps_valid", "ohlcv_valid", "range_valid",
    )
    return (
        isinstance(quality, dict)
        and quality.get("quality_status") == "VERIFIED"
        and all(quality.get(key) is True for key in required_true)
    )


class ScanAlertStore:
    def __init__(self, database_path: str = "./data/scan_alerts.sqlite3",
                 retention_limit: int = 2000):
        if retention_limit < 1:
            raise ValueError("retention_limit must be positive")
        self.database_path = database_path
        self.retention_limit = retention_limit
        self._lock = RLock()
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scan_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    signal TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    score REAL NOT NULL,
                    as_of TEXT,
                    data_freshness TEXT NOT NULL,
                    status TEXT NOT NULL,
                    evidence_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_scan_alerts_id
                    ON scan_alerts(id DESC);
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @staticmethod
    def _fingerprint(provider, symbol, signal, as_of):
        raw = "|".join([provider, symbol, signal, str(as_of or "UNKNOWN")])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def record_scan_results(self, provider: str, results: list[dict]) -> dict:
        created = datetime.now(timezone.utc).isoformat()
        rows, created_alerts, skipped, seen = [], [], 0, set()
        for result in results:
            signal = str(result.get("signal", "")).upper()
            symbol = str(result.get("symbol", "")).strip().upper()
            score = result.get("score")
            quality = result.get("data_quality")
            if (
                not isinstance(quality, dict)
                or quality.get("quality_status") != "VERIFIED"
                or quality.get("signal_eligible") is not True
                or quality.get("entitlement_verified") is not True
                or quality.get("timestamps_valid") is not True
                or quality.get("completed_candles") is not True
                or quality.get("gaps_valid") is not True
                or quality.get("ohlcv_valid") is not True
                or quality.get("range_valid") is not True
            ):
                skipped += 1
                continue
            if signal not in {"BUY_WATCH", "SELL_WATCH"} or not symbol:
                skipped += 1
                continue
            try:
                score = float(score)
            except (TypeError, ValueError):
                skipped += 1
                continue
            if not 60 <= score <= 100:
                skipped += 1
                continue
            as_of = result.get("as_of")
            fingerprint = self._fingerprint(provider.lower(), symbol, signal, as_of)
            if fingerprint in seen:
                skipped += 1
                continue
            seen.add(fingerprint)
            severity = "HIGH" if score >= 80 else "MEDIUM"
            evidence = {
                "scanner_evidence": result.get("evidence", {}),
                "data_quality": quality,
            }
            rows.append((
                fingerprint, created, provider.lower(), symbol, signal,
                severity, score, as_of, "HISTORICAL",
                "REVIEW_REQUIRED", json.dumps(evidence, sort_keys=True, default=str),
            ))
            created_alerts.append({
                "fingerprint": fingerprint, "provider": provider.lower(),
                "symbol": symbol, "signal": signal, "severity": severity,
                "score": score, "as_of": as_of, "data_freshness": "HISTORICAL",
                "data_quality": quality,
            })
        inserted = 0
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                cursor = db.execute("""
                    INSERT OR IGNORE INTO scan_alerts(
                        fingerprint,created_at,provider,symbol,signal,severity,
                        score,as_of,data_freshness,status,evidence_json
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """, row)
                inserted += cursor.rowcount
            db.execute("""
                DELETE FROM scan_alerts WHERE id NOT IN
                (SELECT id FROM scan_alerts ORDER BY id DESC LIMIT ?)
            """, (self.retention_limit,))
            db.commit()
            total = db.execute("SELECT COUNT(*) AS n FROM scan_alerts").fetchone()["n"]
        return {
            "created": inserted, "duplicates_suppressed": len(rows) - inserted,
            "skipped": skipped, "stored": total,
            "notification_delivery": "NOT_CONFIGURED",
            "created_alerts": created_alerts,
        }

    def get_alert_by_fingerprint(self, fingerprint: str) -> dict | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM scan_alerts WHERE fingerprint=?",
                (fingerprint,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["evidence"] = json.loads(item.pop("evidence_json"))
        return item

    def list_alerts(self, limit: int = 100, provider: str | None = None,
                    severity: str | None = None) -> list[dict]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        clauses, params = [], []
        if provider:
            clauses.append("provider=?")
            params.append(provider.lower())
        if severity:
            clauses.append("severity=?")
            params.append(severity.upper())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT * FROM scan_alerts" + where + " ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            item["evidence"] = json.loads(item.pop("evidence_json"))
            output.append(item)
        return output
