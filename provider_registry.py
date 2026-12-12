"""Provider capability registry for read-only market-data integrations."""
from __future__ import annotations

import os
from typing import Mapping


_PROVIDER_DEFINITIONS = {
    "groww": {
        "integration_status": "IMPLEMENTED",
        "credential_env": "GROWW_ACCESS_TOKEN",
        "capabilities": {
            "ltp": "IMPLEMENTED",
            "ohlc": "IMPLEMENTED",
            "historical_candles": "IMPLEMENTED",
            "market_depth": "NOT_IMPLEMENTED",
            "tick_by_tick": "NOT_IMPLEMENTED",
            "order_execution": "DISABLED",
        },
    },
    "fyers": {
        "integration_status": "NOT_IMPLEMENTED",
        "credential_env": None,
        "capabilities": {
            "ltp": "NOT_IMPLEMENTED",
            "ohlc": "NOT_IMPLEMENTED",
            "historical_candles": "NOT_IMPLEMENTED",
            "market_depth": "NOT_IMPLEMENTED",
            "tick_by_tick": "NOT_IMPLEMENTED",
            "order_execution": "DISABLED",
        },
    },
}


def get_provider_statuses(environ: Mapping[str, str] | None = None) -> dict:
    """Return implementation/configuration status, never a live-connection claim."""
    env = os.environ if environ is None else environ
    providers = {}

    for name, definition in _PROVIDER_DEFINITIONS.items():
        credential_env = definition["credential_env"]
        configured = bool(credential_env and env.get(credential_env))
        implemented = definition["integration_status"] == "IMPLEMENTED"

        if not implemented:
            connection_status = "NOT_AVAILABLE_INTEGRATION_NOT_IMPLEMENTED"
        elif configured:
            connection_status = "NOT_CHECKED_CREDENTIAL_CONFIGURED"
        else:
            connection_status = "CREDENTIAL_NOT_CONFIGURED"

        providers[name] = {
            "integration_status": definition["integration_status"],
            "credentials_configured": configured,
            "connection_status": connection_status,
            "account_permissions": "NOT_VERIFIED",
            "capabilities": dict(definition["capabilities"]),
        }

    return {
        "mode": "READ_ONLY",
        "selected_provider": None,
        "providers": providers,
        "disclaimer": (
            "Implemented endpoints do not guarantee account-plan permission, "
            "live connectivity, market-data entitlement, or real-time delivery."
        ),
    }
