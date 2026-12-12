"""Firebase Authentication ID-token verification for protected device APIs."""
from __future__ import annotations

import json
import os
from functools import lru_cache

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials


class FirebaseAuthConfigurationError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _firebase_app():
    raw = os.getenv("FCM_SERVICE_ACCOUNT_JSON")
    if not raw:
        raise FirebaseAuthConfigurationError("Firebase Admin service account is not configured")
    try:
        info = json.loads(raw)
        if not isinstance(info, dict) or not info.get("project_id"):
            raise ValueError("service account project_id is missing")
    except (TypeError, json.JSONDecodeError, ValueError) as exc:
        raise FirebaseAuthConfigurationError(
            "Firebase Admin service account configuration is invalid"
        ) from exc
    try:
        import firebase_admin
        from firebase_admin import credentials
        try:
            return firebase_admin.get_app()
        except ValueError:
            return firebase_admin.initialize_app(credentials.Certificate(info))
    except Exception as exc:
        raise FirebaseAuthConfigurationError(
            "Firebase Admin could not initialize"
        ) from exc


def verify_firebase_bearer(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(status_code=401, detail="A Firebase Authentication bearer token is required.")
    try:
        app = _firebase_app()
    except FirebaseAuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Firebase Authentication is not configured.") from exc
    try:
        from firebase_admin import auth
        claims = auth.verify_id_token(credentials.credentials, app=app, check_revoked=True)
        uid = claims.get("uid")
        if not isinstance(uid, str) or not uid:
            raise ValueError("uid missing")
        return uid
    except Exception as exc:
        # Do not return Firebase exception text; it may expose verification details.
        raise HTTPException(status_code=401, detail="Firebase Authentication token is invalid or expired.") from exc
