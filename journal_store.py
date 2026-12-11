"""Small SQLite-backed, append-only journal store.

The API layer must authenticate callers before invoking this module. Never store
broker credentials or API secrets in journal payloads.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _connect(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize_journal(db_path):
    with _connect(db_path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS journal_records (
                record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_trade_id TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_journal_created_at
            ON journal_records(created_at_utc)
        """)


def _reject_secret_fields(value, path="payload"):
    forbidden = ("token", "secret", "password", "api_key", "apikey", "authorization")
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(term in normalized for term in forbidden):
                raise ValueError(f"{path}.{key} is not allowed in journal records.")
            _reject_secret_fields(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_fields(child, f"{path}[{index}]")


def add_journal_record(db_path, client_trade_id, payload):
    if not isinstance(client_trade_id, str) or not client_trade_id.strip() or len(client_trade_id) > 128:
        raise ValueError("client_trade_id must contain 1 to 128 non-whitespace characters.")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object.")
    _reject_secret_fields(payload)
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    created_at = datetime.now(timezone.utc).isoformat()
    initialize_journal(db_path)
    try:
        with _connect(db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO journal_records (client_trade_id, created_at_utc, payload_json) VALUES (?, ?, ?)",
                (client_trade_id.strip(), created_at, serialized),
            )
            record_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValueError("client_trade_id already exists; records are append-only and cannot be overwritten.") from exc
    return {
        "record_id": record_id,
        "client_trade_id": client_trade_id.strip(),
        "created_at_utc": created_at,
        "payload": json.loads(serialized),
    }


def list_journal_records(db_path, limit=100):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be a whole number between 1 and 500.")
    initialize_journal(db_path)
    with _connect(db_path) as connection:
        rows = connection.execute(
            "SELECT record_id, client_trade_id, created_at_utc, payload_json "
            "FROM journal_records ORDER BY record_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "record_id": row["record_id"],
            "client_trade_id": row["client_trade_id"],
            "created_at_utc": row["created_at_utc"],
            "payload": json.loads(row["payload_json"]),
        }
        for row in rows
    ]
