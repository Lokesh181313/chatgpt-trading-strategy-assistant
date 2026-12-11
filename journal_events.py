"""Append-only manual trade event ledger with deterministic reconstruction.

Events are user-reported and unverified. This module never authorizes trading.
"""
import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


def _connect(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def _reject_secrets(value, path="payload"):
    forbidden = ("token", "secret", "password", "api_key", "apikey", "authorization")
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(term in normalized for term in forbidden):
                raise ValueError(f"{path}.{key} is not allowed.")
            _reject_secrets(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secrets(child, f"{path}[{index}]")


def _number(value, field, positive=True, non_negative=False):
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} is required.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be numeric.")
    if not result.is_finite() or (positive and result <= 0) or (non_negative and result < 0):
        qualifier = "non-negative" if non_negative else "greater than zero"
        raise ValueError(f"{field} must be a finite number {qualifier}.")
    return result


def _timestamp(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone.")
    return parsed.astimezone(timezone.utc)


def validate_event(event_type, payload):
    if event_type not in ("OPENED", "STOP_UPDATED", "CLOSED"):
        raise ValueError("event_type must be OPENED, STOP_UPDATED or CLOSED.")
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object.")
    _reject_secrets(payload)
    trade_id = payload.get("trade_id")
    if not isinstance(trade_id, str) or not trade_id.strip() or len(trade_id) > 128:
        raise ValueError("payload.trade_id must contain 1 to 128 characters.")
    occurred = _timestamp(payload.get("occurred_at"), "payload.occurred_at")
    clean = dict(payload)
    clean["trade_id"] = trade_id.strip()
    clean["occurred_at"] = occurred.isoformat()
    if event_type == "OPENED":
        required = ("symbol", "product", "side", "entry_price", "stop_loss", "quantity")
        missing = [key for key in required if key not in payload]
        if missing:
            raise ValueError("OPENED event missing: " + ", ".join(missing))
        if payload["side"] not in ("LONG", "SHORT"):
            raise ValueError("side must be LONG or SHORT.")
        if payload["product"] not in ("FUT", "OPT"):
            raise ValueError("product must be FUT or OPT.")
        for key in ("entry_price", "stop_loss", "quantity"):
            clean[key] = str(_number(payload[key], key))
        if (payload["side"] == "LONG" and Decimal(clean["stop_loss"]) >= Decimal(clean["entry_price"])) or (payload["side"] == "SHORT" and Decimal(clean["stop_loss"]) <= Decimal(clean["entry_price"])):
            raise ValueError("Initial stop must be on the loss side of entry.")
        if not isinstance(payload["symbol"], str) or not payload["symbol"].strip():
            raise ValueError("symbol is required.")
    elif event_type == "STOP_UPDATED":
        clean["stop_loss"] = str(_number(payload.get("stop_loss"), "stop_loss"))
    else:
        clean["exit_price"] = str(_number(payload.get("exit_price"), "exit_price"))
        clean["total_costs_rupees"] = str(_number(payload.get("total_costs_rupees", 0), "total_costs_rupees", positive=False, non_negative=True))
    return clean


def append_trade_event(db_path, event_id, event_type, payload):
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
        raise ValueError("event_id must contain 1 to 128 characters.")
    clean = validate_event(event_type, payload)
    serialized = json.dumps(clean, sort_keys=True, separators=(",", ":"), allow_nan=False)
    created = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS journal_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            trade_id TEXT NOT NULL,
            occurred_at_utc TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            payload_json TEXT NOT NULL
        )""")
        try:
            connection.execute(
                "INSERT INTO journal_events VALUES (?, ?, ?, ?, ?, ?)",
                (event_id.strip(), event_type, clean["trade_id"], clean["occurred_at"], created, serialized),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("event_id already exists; events cannot be overwritten.") from exc
    return {"event_id": event_id.strip(), "event_type": event_type, "trade_id": clean["trade_id"], "created_at_utc": created, "payload": clean}


def list_trade_events(db_path, limit=500):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("limit must be a whole number between 1 and 1000.")
    with _connect(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS journal_events (
            event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, trade_id TEXT NOT NULL,
            occurred_at_utc TEXT NOT NULL, created_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL
        )""")
        rows = connection.execute(
            "SELECT event_id,event_type,trade_id,occurred_at_utc,created_at_utc,payload_json FROM journal_events ORDER BY rowid LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"event_id": r["event_id"], "event_type": r["event_type"], "trade_id": r["trade_id"],
             "occurred_at_utc": r["occurred_at_utc"], "created_at_utc": r["created_at_utc"],
             "payload": json.loads(r["payload_json"])} for r in rows]


def reconstruct_trades(events):
    trades = {}
    errors = []
    for event in events:
        try:
            kind = event["event_type"]
            payload = validate_event(kind, event["payload"])
            trade_id = payload["trade_id"]
            stamp = _timestamp(payload["occurred_at"], "occurred_at")
            current = trades.get(trade_id)
            if kind == "OPENED":
                if current is not None:
                    raise ValueError("trade already has an OPENED event.")
                trades[trade_id] = {**payload, "status": "OPEN", "last_event_at": stamp.isoformat()}
                continue
            if current is None or current["status"] != "OPEN":
                raise ValueError("event requires an existing open trade.")
            previous = _timestamp(current["last_event_at"], "last_event_at")
            if stamp < previous:
                raise ValueError("event timestamp cannot precede the previous trade event.")
            if kind == "STOP_UPDATED":
                new_stop = Decimal(payload["stop_loss"])
                old_stop = Decimal(current["stop_loss"])
                if (current["side"] == "LONG" and new_stop < old_stop) or (current["side"] == "SHORT" and new_stop > old_stop):
                    raise ValueError("stop updates may only tighten risk, never widen it.")
                if (current["side"] == "LONG" and new_stop >= Decimal(current["entry_price"])) or (current["side"] == "SHORT" and new_stop <= Decimal(current["entry_price"])):
                    raise ValueError("stop update must remain on the loss side of entry.")
                current["stop_loss"] = str(new_stop)
                current["last_event_at"] = stamp.isoformat()
            elif kind == "CLOSED":
                current.update({"status": "CLOSED", "exit_price": payload["exit_price"],
                                "total_costs_rupees": payload["total_costs_rupees"],
                                "closed_at": stamp.isoformat(), "last_event_at": stamp.isoformat()})
        except (KeyError, ValueError) as exc:
            errors.append({"event_id": event.get("event_id"), "error": str(exc)})
    return {"trades": list(trades.values()), "errors": errors,
            "source_status": "USER_REPORTED_UNVERIFIED", "trade_decision_allowed": False}
