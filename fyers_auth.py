"""Secure FYERS OAuth code exchange and encrypted access-token storage.

OAuth state is single-use and time-limited. Access tokens are encrypted at rest
and are never returned by the status endpoint. DATABASE_URL selects Neon/Postgres;
without it, local development falls back to SQLite.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import sqlite3
import time
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken

AUTH_URL = "https://api-t1.fyers.in/api/v3/generate-authcode"
TOKEN_URL = "https://api-t1.fyers.in/api/v3/validate-authcode"


class FyersAuthError(RuntimeError):
    pass


def _using_postgres():
    return bool(os.getenv("DATABASE_URL", "").strip())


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
    if _using_postgres():
        try:
            import psycopg
        except ImportError as exc:
            raise FyersAuthError(
                "PostgreSQL driver is missing. Install the psycopg[binary] dependency."
            ) from exc
        try:
            conn = psycopg.connect(
                os.environ["DATABASE_URL"].strip(),
                connect_timeout=10,
                sslmode="require",
            )
            # The encrypted-token table is provisioned separately on Neon.
            # OAuth state is stored here too so callbacks survive Render restarts.
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_private.fyers_oauth_states (
                    state TEXT PRIMARY KEY,
                    created_at BIGINT NOT NULL
                )
            """)
            conn.commit()
            return conn
        except Exception as exc:
            raise FyersAuthError(
                f"Could not connect to persistent PostgreSQL token storage ({type(exc).__name__})."
            ) from None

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
        "persistent_database_configured": _using_postgres(),
        "stored_access_token": _has_stored_token(),
        "token_value_exposed": False,
    }


def _has_stored_token():
    try:
        with _connect() as conn:
            if _using_postgres():
                row = conn.execute(
                    "SELECT encrypted_token FROM app_private.broker_oauth_tokens WHERE provider=%s",
                    ("fyers",),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT encrypted_token FROM fyers_tokens WHERE id=1"
                ).fetchone()
        if not row:
            return False
        encrypted = row[0]
        if isinstance(encrypted, str):
            encrypted = encrypted.encode("ascii")
        _fernet().decrypt(encrypted)
        return True
    except Exception:
        # Status must never leak database, token, or decryption details.
        return False


def get_access_token():
    """Return decrypted token to backend code only; never expose through an API."""
    try:
        with _connect() as conn:
            if _using_postgres():
                row = conn.execute(
                    "SELECT encrypted_token FROM app_private.broker_oauth_tokens WHERE provider=%s",
                    ("fyers",),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT encrypted_token FROM fyers_tokens WHERE id=1"
                ).fetchone()
        if row:
            encrypted = row[0]
            if isinstance(encrypted, str):
                encrypted = encrypted.encode("ascii")
            return _fernet().decrypt(encrypted).decode("utf-8")
    except Exception:
        # Keep the legacy environment fallback for an explicit migration path.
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
        if _using_postgres():
            conn.execute(
                "DELETE FROM app_private.fyers_oauth_states WHERE created_at < %s",
                (now - 600,),
            )
            conn.execute(
                "INSERT INTO app_private.fyers_oauth_states(state, created_at) VALUES (%s, %s)",
                (state, now),
            )
        else:
            conn.execute("DELETE FROM fyers_oauth_states WHERE created_at < ?", (now - 600,))
            conn.execute(
                "INSERT INTO fyers_oauth_states(state, created_at) VALUES (?, ?)",
                (state, now),
            )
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
        if _using_postgres():
            row = conn.execute(
                "SELECT created_at FROM app_private.fyers_oauth_states WHERE state=%s",
                (state,),
            ).fetchone()
            conn.execute(
                "DELETE FROM app_private.fyers_oauth_states WHERE state=%s", (state,)
            )
            conn.execute(
                "DELETE FROM app_private.fyers_oauth_states WHERE created_at < %s",
                (now - 600,),
            )
        else:
            row = conn.execute(
                "SELECT created_at FROM fyers_oauth_states WHERE state=?", (state,)
            ).fetchone()
            conn.execute("DELETE FROM fyers_oauth_states WHERE state=?", (state,))
            conn.execute(
                "DELETE FROM fyers_oauth_states WHERE created_at < ?", (now - 600,)
            )
        conn.commit()
    return bool(row and now - row[0] <= 600)


def _provider_error_message(payload, auth_code):
    """Extract only safe diagnostic fields; never return credentials or tokens."""
    if not isinstance(payload, dict):
        return "FYERS returned a non-JSON or unexpected error response."
    code = payload.get("code") or payload.get("error_code") or payload.get("status_code")
    message = (
        payload.get("message")
        or payload.get("error_description")
        or payload.get("error")
        or payload.get("msg")
    )
    parts = []
    if code is not None:
        parts.append(f"code={str(code)[:40]}")
    if isinstance(message, str):
        safe_message = message.replace("\r", " ").replace("\n", " ").strip()
        if auth_code:
            safe_message = safe_message.replace(auth_code, "[redacted]")
        app_secret = os.getenv("FYERS_APP_SECRET", "").strip()
        if app_secret:
            safe_message = safe_message.replace(app_secret, "[redacted]")
        if len(safe_message) > 240:
            safe_message = safe_message[:240]
        if safe_message:
            parts.append(safe_message)
    return "; ".join(parts) or "FYERS did not provide a diagnostic message."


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
    body = {
        "grant_type": "authorization_code",
        "appIdHash": app_id_hash,
        "code": auth_code,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
    }
    try:
        response = requests.post(TOKEN_URL, json=body, headers=headers, timeout=20)
    except requests.exceptions.Timeout:
        raise FyersAuthError("FYERS token endpoint timed out. Try again later.") from None
    except requests.exceptions.RequestException as exc:
        raise FyersAuthError(
            f"Could not reach FYERS token endpoint ({type(exc).__name__}). Check service network/DNS."
        ) from None

    try:
        payload = response.json()
    except ValueError:
        payload = None

    if not response.ok:
        diagnostic = _provider_error_message(payload, auth_code)
        raise FyersAuthError(
            f"FYERS token endpoint returned HTTP {response.status_code}: {diagnostic}"
        )
    if not isinstance(payload, dict):
        raise FyersAuthError("FYERS token endpoint returned an invalid JSON response.")

    token = payload.get("access_token")
    if not token or payload.get("s") != "ok":
        diagnostic = _provider_error_message(payload, auth_code)
        raise FyersAuthError(f"FYERS did not issue an access token: {diagnostic}")

    encrypted = cipher.encrypt(token.encode("utf-8"))
    with _connect() as conn:
        if _using_postgres():
            conn.execute(
                """
                INSERT INTO app_private.broker_oauth_tokens
                    (provider, encrypted_token, encryption_version, updated_at)
                VALUES (%s, %s, 1, NOW())
                ON CONFLICT (provider) DO UPDATE SET
                    encrypted_token=EXCLUDED.encrypted_token,
                    encryption_version=EXCLUDED.encryption_version,
                    updated_at=NOW()
                """,
                ("fyers", encrypted.decode("ascii")),
            )
        else:
            conn.execute(
                "INSERT INTO fyers_tokens(id, encrypted_token, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET encrypted_token=excluded.encrypted_token, "
                "updated_at=excluded.updated_at",
                (encrypted, int(time.time())),
            )
        conn.commit()
    return {"connected": True, "token_stored": True, "token_value_exposed": False}
