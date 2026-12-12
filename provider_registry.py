"""Provider capability registry for read-only market-data integrations."""
from __future__ import annotations

import os
from typing import Mapping


_PROVIDER_DEFINITIONS = {
    "groww": {
        "integration_status": "IMPLEMENTED",
        "credential_env": ("GROWW_ACCESS_TOKEN",),
        "capabilities": {
            "ltp": "IMPLEMENTED",
            "ohlc_quote_snapshot": "IMPLEMENTED",
            "historical_candles": "IMPLEMENTED",
            "market_depth": "IMPLEMENTED_VIA_FEED_ADAPTER_PENDING_ACCOUNT_VERIFICATION",
            "tick_by_tick": "NOT_IMPLEMENTED",
            "streaming_feed": "IMPLEMENTED_ADAPTER_PENDING_ACCOUNT_VERIFICATION",
            "order_execution": "DISABLED",
        },
    },
    "fyers": {
        "integration_status": "IMPLEMENTED",
        "credential_env": ("FYERS_CLIENT_ID", "FYERS_APP_SECRET", "FYERS_REDIRECT_URI"),
        "capabilities": {
            "ltp_quote_snapshot": "IMPLEMENTED",
            "ohlc_quote_snapshot": "IMPLEMENTED",
            "historical_candles": "IMPLEMENTED",
            "market_depth": "IMPLEMENTED_VIA_FEED_ADAPTER_PENDING_ACCOUNT_VERIFICATION",
            "tick_by_tick": "NOT_IMPLEMENTED",
            "streaming_websocket": "IMPLEMENTED_ADAPTER_PENDING_ACCOUNT_VERIFICATION",
            "order_execution": "DISABLED",
        },
    },
}


def get_provider_statuses(environ: Mapping[str, str] | None = None) -> dict:
    """Return implementation/configuration status, never a live-connection claim."""
    env = os.environ if environ is None else environ
    providers = {}

    for name, definition in _PROVIDER_DEFINITIONS.items():
        required_env = definition["credential_env"]
        configured = all(bool(env.get(key)) for key in required_env)
        implemented = definition["integration_status"] == "IMPLEMENTED"

        if not implemented:
            connection_status = "NOT_AVAILABLE_INTEGRATION_NOT_IMPLEMENTED"
        elif configured:
            connection_status = "NOT_CHECKED_CREDENTIALS_CONFIGURED"
        else:
            connection_status = "CREDENTIALS_NOT_CONFIGURED"

        auth_details = None
        if name == "fyers":
            from fyers_auth import configuration_status
            auth_details = configuration_status()
            if configured and not auth_details["stored_access_token"]:
                connection_status = "AUTH_REQUIRED"
            elif configured and auth_details["stored_access_token"]:
                connection_status = "TOKEN_READY_NOT_CONNECTION_VERIFIED"

        providers[name] = {
            "integration_status": definition["integration_status"],
            "credentials_configured": configured,
            "required_environment_variables": list(required_env),
            "connection_status": connection_status,
            "authentication": auth_details,
            "account_permissions": "NOT_VERIFIED",
            "capabilities": dict(definition["capabilities"]),
        }

    requested_primary = str(env.get("PRIMARY_MARKET_DATA_PROVIDER", "fyers")).strip().lower()
    selected_provider = requested_primary if requested_primary in providers else None

    return {
        "mode": "READ_ONLY",
        "selected_provider": selected_provider,
        "providers": providers,
        "disclaimer": (
            "Implemented endpoints do not guarantee account-plan permission, "
            "live connectivity, market-data entitlement, or real-time delivery. "
            "Streaming adapters are implemented but not yet verified against live account credentials. Tick-by-tick and order execution remain disabled."
        ),
    }
