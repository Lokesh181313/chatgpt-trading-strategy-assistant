"""Secure FYERS OAuth code exchange and encrypted access-token storage.

The authorization state is single-use and time-limited. Access tokens are encrypted
at rest and are never returned by the status endpoint.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from cryptography.fernet import Fernet, InvalidToken


AUTH_URL = "https://api-t1.fyers.in/api/v3/generate-authcode"
TOKEN_URL = "https://api-t1.fyers.in/api/v3/validate-authcode"


class FyersAuthError(RuntimeError):
    pass


def _db_path():
    return os.getenv("FYERS_TOKEN_DB", "./data/fyers_tokens.sqlite3")


def _fernet():
    # Derive the at-rest encryption key from the server-only FYERS app secret.
    secret = os.getenv("FYERS_APP_SECRET", "").strip()
    if not secret:
        raise FyersAuthError("FYERS_APP_SECRET is not configured.")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def _connect():
    path = _db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS fyers_tokens (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        encrypted_token BLOB NOT NULL,
        updated_at INTEGER NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS fyers_oauth_states (
        state TEXT PRIMARY KEY,
        created_at INTEGER NOT NULL
    )""")
    conn.commit()
    return conn


def configuration_status():
    return {
        "app_id_configured": bool(os.getenv("FYERS_CLIENT_ID")),
        "app_secret_configured": bool(os.getenv("FYERS_APP_SECRET")),
        "redirect_uri_configured": bool(os.getenv("FYERS_REDIRECT_URI")),
        "token_encryption_key_configured": bool(os.getenv("FYERS_APP_SECRET")),
        "stored_access_token": _has_stored_token(),
        "token_value_exposed": False,
    }


def _has_stored_token():
    try:
        with _connect() as conn:
            row = conn.execute("SELECT encrypted_token FROM fyers_tokens WHERE id=1").fetchone()
        if not row:
            return False
        _fernet().decrypt(row[0])
        return True
    except (sqlite3.Error, FyersAuthError, InvalidToken, OSError):
        return False


def get_access_token():
    """Return decrypted token to backend code only; never expose through an API."""
    try:
        with _connect() as conn:
            row = conn.execute("SELECT encrypted_token FROM fyers_tokens WHERE id=1").fetchone()
        if row:
            return _fernet().decrypt(row[0]).decode("utf-8")
    except (sqlite3.Error, FyersAuthError, InvalidToken, OSError):
        pass
    return os.getenv("FYERS_ACCESS_TOKEN")


def create_login_url():
    app_id = os.getenv("FYERS_CLIENT_ID", "").strip()
    redirect_uri = os.getenv("FYERS_REDIRECT_URI", "").strip()
    if not app_id or not redirect_uri:
        raise FyersAuthError("FYERS_CLIENT_ID and FYERS_REDIRECT_URI must be configured.")
    state = secrets.token_urlsafe(32)
    now = int(time.time())
    with _connect() as conn:
        conn.execute("DELETE FROM fyers_oauth_states WHERE created_at < ?", (now - 600,))
        conn.execute("INSERT INTO fyers_oauth_states(state, created_at) VALUES (?, ?)", (state, now))
        conn.commit()
    params = {
        "client_id": app_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
    }
    return AUTH_URL + "?" + urlencode(params)


def _consume_state(state):
    if not state or len(state) > 256:
        return False
    now = int(time.time())
    with _connect() as conn:
        row = conn.execute(
            "SELECT created_at FROM fyers_oauth_states WHERE state=?", (state,)
        ).fetchone()
        conn.execute("DELETE FROM fyers_oauth_states WHERE state=?", (state,))
        conn.execute("DELETE FROM fyers_oauth_states WHERE created_at < ?", (now - 600,))
        conn.commit()
    return bool(row and now - row[0] <= 600)


def exchange_auth_code(auth_code, state):
    if not _consume_state(state):
        raise FyersAuthError("OAuth state is invalid, expired, or already used.")
    app_id = os.getenv("FYERS_CLIENT_ID", "").strip()
    app_secret = os.getenv("FYERS_APP_SECRET", "").strip()
    if not app_id or not app_secret:
        raise FyersAuthError("FYERS_CLIENT_ID and FYERS_APP_SECRET must be configured.")
    if not auth_code or len(auth_code) > 8192:
        raise FyersAuthError("FYERS authorization code is missing or invalid.")
    cipher = _fernet()
    app_id_hash = hashlib.sha256(f"{app_id}:{app_secret}".encode("utf-8")).hexdigest()
    body = json.dumps({
        "grant_type": "authorization_code",
        "appIdHash": app_id_hash,
        "code": auth_code,
    }).encode("utf-8")
    request = Request(
        TOKEN_URL, data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise FyersAuthError("FYERS token exchange request failed.") from exc
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not token or payload.get("s") != "ok":
        raise FyersAuthError("FYERS did not issue an access token; check the app and authorization.")
    encrypted = cipher.encrypt(token.encode("utf-8"))
    with _connect() as conn:
        conn.execute(
            "INSERT INTO fyers_tokens(id, encrypted_token, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET encrypted_token=excluded.encrypted_token, "
            "updated_at=excluded.updated_at",
            (encrypted, int(time.time())),
        )
        conn.commit()
    return {"connected": True, "token_stored": True, "token_value_exposed": False}
