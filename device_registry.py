"""Encrypted, user-scoped FCM device-token registry."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

from cryptography.fernet import Fernet, InvalidToken


class DeviceRegistryConfigurationError(RuntimeError):
    pass


class DeviceTokenRegistry:
    def __init__(self, database_path: str = "./data/device_tokens.sqlite3",
                 encryption_key: str | None = None):
        self.database_path = database_path
        key = encryption_key or os.getenv("DEVICE_TOKEN_ENCRYPTION_KEY")
        if not key:
            self._cipher = None
        else:
            try:
                self._cipher = Fernet(key.encode("ascii"))
            except (ValueError, UnicodeEncodeError) as exc:
                raise DeviceRegistryConfigurationError(
                    "DEVICE_TOKEN_ENCRYPTION_KEY must be a valid Fernet key"
                ) from exc
        self._lock = RLock()
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS registered_devices (
                    user_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    encrypted_token BLOB NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id,device_id)
                );
                CREATE INDEX IF NOT EXISTS idx_registered_devices_user
                    ON registered_devices(user_id,updated_at);
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _require_cipher(self):
        if self._cipher is None:
            raise DeviceRegistryConfigurationError(
                "Device registration is locked until DEVICE_TOKEN_ENCRYPTION_KEY is configured"
            )

    def register(self, user_id: str, device_id: str, platform: str, token: str) -> dict:
        self._require_cipher()
        if not user_id or len(user_id) > 256:
            raise ValueError("invalid authenticated user")
        if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", device_id or ""):
            raise ValueError("device_id must be 8-128 safe characters")
        if platform != "android":
            raise ValueError("only android devices are currently supported")
        if not isinstance(token, str) or not 20 <= len(token) <= 4096 or any(ch.isspace() for ch in token):
            raise ValueError("invalid FCM registration token")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        encrypted = self._cipher.encrypt(token.encode("utf-8"))
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing_device = db.execute(
                "SELECT 1 FROM registered_devices WHERE user_id=? AND device_id=?",
                (user_id, device_id),
            ).fetchone()
            device_count = db.execute(
                "SELECT COUNT(*) AS n FROM registered_devices WHERE user_id=?",
                (user_id,),
            ).fetchone()["n"]
            if existing_device is None and device_count >= 10:
                db.rollback()
                raise ValueError("maximum of 10 registered devices per user reached")
            owner = db.execute(
                "SELECT user_id,device_id FROM registered_devices WHERE token_hash=?",
                (token_hash,),
            ).fetchone()
            if owner and (owner["user_id"] != user_id or owner["device_id"] != device_id):
                db.rollback()
                raise ValueError("FCM token is already registered to another device")
            db.execute("""
                INSERT INTO registered_devices(
                    user_id,device_id,platform,token_hash,encrypted_token,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(user_id,device_id) DO UPDATE SET
                    platform=excluded.platform,token_hash=excluded.token_hash,
                    encrypted_token=excluded.encrypted_token,updated_at=excluded.updated_at
            """, (user_id, device_id, platform, token_hash, encrypted, now, now))
            db.commit()
        return {"device_id": device_id, "platform": platform, "registered": True}

    def list_devices(self, user_id: str) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT device_id,platform,created_at,updated_at
                FROM registered_devices WHERE user_id=? ORDER BY updated_at DESC
            """, (user_id,)).fetchall()
        return [dict(row) for row in rows]

    def get_tokens_for_user(self, user_id: str) -> list[dict]:
        self._require_cipher()
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT device_id,platform,encrypted_token FROM registered_devices
                WHERE user_id=? ORDER BY updated_at DESC
            """, (user_id,)).fetchall()
        output = []
        for row in rows:
            try:
                token = self._cipher.decrypt(row["encrypted_token"]).decode("utf-8")
            except (InvalidToken, UnicodeDecodeError) as exc:
                raise DeviceRegistryConfigurationError("Stored device token cannot be decrypted") from exc
            output.append({"device_id": row["device_id"], "platform": row["platform"], "token": token})
        return output

    def remove(self, user_id: str, device_id: str) -> bool:
        with self._lock, closing(self._connect()) as db:
            cursor = db.execute(
                "DELETE FROM registered_devices WHERE user_id=? AND device_id=?",
                (user_id, device_id),
            )
        return cursor.rowcount > 0
