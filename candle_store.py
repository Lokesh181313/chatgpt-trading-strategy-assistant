"""Persistent, provenance-aware OHLCV research candle store.

Stored data is research material only. Source quote timestamps and provider
authenticity must be supplied/verified separately; this module never authorizes trades.
"""
import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_ALLOWED_TIMEFRAMES = {"M1", "M5", "M10", "M15", "M30", "H1", "H4", "D1"}


def _connect(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def _iso_timestamp(value, field, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat()


def _number(value, field, non_negative=False):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be finite numeric data.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be finite numeric data.")
    if not math.isfinite(number) or (non_negative and number < 0):
        raise ValueError(f"{field} must be finite numeric data.")
    return number


def _canonical_candle(row):
    if not isinstance(row, dict):
        raise ValueError("Each candle must be an object.")
    stamp = _iso_timestamp(row.get("time"), "candle.time")
    candle = {"time": stamp}
    for field in ("open", "high", "low", "close"):
        candle[field] = _number(row.get(field), f"candle.{field}")
        if candle[field] <= 0:
            raise ValueError(f"candle.{field} must be greater than zero.")
    candle["volume"] = _number(row.get("volume"), "candle.volume", non_negative=True)
    if candle["high"] < max(candle["open"], candle["close"], candle["low"]):
        raise ValueError("Candle high is inconsistent with OHLC values.")
    if candle["low"] > min(candle["open"], candle["close"], candle["high"]):
        raise ValueError("Candle low is inconsistent with OHLC values.")
    if row.get("open_interest") is not None:
        candle["open_interest"] = _number(row["open_interest"], "candle.open_interest", non_negative=True)
    return candle


def initialize_candle_store(db_path):
    with _connect(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS research_candles (
            provider TEXT NOT NULL,
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            candle_time_utc TEXT NOT NULL,
            candle_json TEXT NOT NULL,
            candle_sha256 TEXT NOT NULL,
            source_timestamp_utc TEXT,
            source_timestamp_status TEXT NOT NULL,
            retrieved_at_utc TEXT NOT NULL,
            PRIMARY KEY (provider, symbol, timeframe, candle_time_utc)
        )""")
        connection.execute("""CREATE INDEX IF NOT EXISTS idx_research_candles_range
            ON research_candles(provider, symbol, timeframe, candle_time_utc)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS research_datasets (
            dataset_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            start_time_utc TEXT NOT NULL,
            end_time_utc TEXT NOT NULL,
            candle_count INTEGER NOT NULL,
            manifest_sha256 TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            source_timestamp_status TEXT NOT NULL
        )""")


def store_candles(db_path, provider, symbol, timeframe, candles,
                  source_timestamp=None, source_timestamp_verified=False):
    if not isinstance(provider, str) or not provider.strip() or len(provider) > 64:
        raise ValueError("provider must contain 1 to 64 characters.")
    if not isinstance(symbol, str) or not symbol.strip() or len(symbol) > 128:
        raise ValueError("symbol must contain 1 to 128 characters.")
    timeframe = str(timeframe).upper()
    if timeframe not in _ALLOWED_TIMEFRAMES:
        raise ValueError("Unsupported timeframe.")
    if not isinstance(candles, list) or not candles:
        raise ValueError("At least one candle is required.")
    source_stamp = _iso_timestamp(source_timestamp, "source_timestamp", required=False)
    if source_timestamp_verified and source_stamp is None:
        raise ValueError("A source timestamp is required before it can be marked verified.")
    source_status = "NO_SOURCE_TIMESTAMP"
    if source_stamp:
        source_status = "PROVIDER_TIMESTAMP_SUPPLIED_UNVERIFIED"
    if source_stamp and source_timestamp_verified:
        source_status = "PROVIDER_TIMESTAMP_VERIFIED_BY_CALLER"
    normalized = [_canonical_candle(row) for row in candles]
    times = [row["time"] for row in normalized]
    if times != sorted(times) or len(times) != len(set(times)):
        raise ValueError("Candles must be strictly chronological and unique.")
    retrieved = datetime.now(timezone.utc).isoformat()
    initialize_candle_store(db_path)
    inserted = 0
    unchanged = 0
    for candle in normalized:
        serialized = json.dumps(candle, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        with _connect(db_path) as connection:
            existing = connection.execute(
                "SELECT candle_sha256 FROM research_candles WHERE provider=? AND symbol=? AND timeframe=? AND candle_time_utc=?",
                (provider.strip().lower(), symbol.strip().upper(), timeframe, candle["time"]),
            ).fetchone()
            if existing:
                if existing["candle_sha256"] != digest:
                    raise ValueError("Conflicting candle already exists for this provider, symbol, timeframe and timestamp.")
                unchanged += 1
                continue
            connection.execute(
                """INSERT INTO research_candles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (provider.strip().lower(), symbol.strip().upper(), timeframe, candle["time"],
                 serialized, digest, source_stamp, source_status, retrieved),
            )
            inserted += 1
    return {
        "status": "CANDLES_STORED",
        "provider": provider.strip().lower(),
        "symbol": symbol.strip().upper(),
        "timeframe": timeframe,
        "inserted_count": inserted,
        "unchanged_count": unchanged,
        "total_submitted": len(normalized),
        "source_timestamp_status": source_status,
        "retrieved_at_utc": retrieved,
        "trade_decision_allowed": False,
    }


def read_candle_dataset(db_path, provider, symbol, timeframe, start_time, end_time):
    provider = str(provider).strip().lower()
    symbol = str(symbol).strip().upper()
    timeframe = str(timeframe).upper()
    if not provider or not symbol or timeframe not in _ALLOWED_TIMEFRAMES:
        raise ValueError("Valid provider, symbol and timeframe are required.")
    start = _iso_timestamp(start_time, "start_time")
    end = _iso_timestamp(end_time, "end_time")
    if start > end:
        raise ValueError("start_time must not be after end_time.")
    initialize_candle_store(db_path)
    with _connect(db_path) as connection:
        rows = connection.execute(
            """SELECT candle_json,candle_sha256,source_timestamp_status,retrieved_at_utc
            FROM research_candles WHERE provider=? AND symbol=? AND timeframe=?
            AND candle_time_utc>=? AND candle_time_utc<=? ORDER BY candle_time_utc""",
            (provider, symbol, timeframe, start, end),
        ).fetchall()
    candles = []
    hashes = []
    source_states = set()
    for row in rows:
        serialized = row["candle_json"]
        actual = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        if actual != row["candle_sha256"]:
            raise ValueError("Stored candle hash mismatch; dataset integrity check failed.")
        candles.append(json.loads(serialized))
        hashes.append(actual)
        source_states.add(row["source_timestamp_status"])
    manifest_text = json.dumps({
        "provider": provider, "symbol": symbol, "timeframe": timeframe,
        "start_time_utc": start, "end_time_utc": end, "candle_hashes": hashes,
    }, sort_keys=True, separators=(",", ":"))
    manifest_hash = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
    return {
        "status": "DATASET_READ",
        "provider": provider, "symbol": symbol, "timeframe": timeframe,
        "start_time_utc": start, "end_time_utc": end,
        "candle_count": len(candles), "candles": candles,
        "manifest_sha256": manifest_hash,
        "source_timestamp_status": sorted(source_states) if source_states else ["NO_DATA"],
        "dataset_integrity": "HASH_VERIFIED",
        "trade_decision_allowed": False,
    }
