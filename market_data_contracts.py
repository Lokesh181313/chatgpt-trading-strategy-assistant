"""Provider-neutral read-only market-data contracts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol, Sequence


@dataclass(frozen=True)
class ProviderResponse:
    """Envelope around provider-native payload; no freshness is inferred."""
    provider: str
    data_type: str
    received_at: str
    payload: Any
    payload_format: str = "PROVIDER_NATIVE"
    market_timestamp: str | None = None
    freshness: str = "UNKNOWN"
    entitlement_verified: bool = False

    @classmethod
    def wrap(
        cls,
        provider: str,
        data_type: str,
        payload: Any,
        market_timestamp: str | None = None,
    ) -> "ProviderResponse":
        return cls(
            provider=provider,
            data_type=data_type,
            received_at=datetime.now(timezone.utc).isoformat(),
            payload=payload,
            market_timestamp=market_timestamp,
        )

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "data_type": self.data_type,
            "received_at": self.received_at,
            "market_timestamp": self.market_timestamp,
            "freshness": self.freshness,
            "entitlement_verified": self.entitlement_verified,
            "payload_format": self.payload_format,
            "payload": self.payload,
        }


class MarketDataProvider(Protocol):
    """Common interface implemented by read-only broker adapters."""

    provider_name: str

    def get_ltp(self, symbols: Sequence[str], segment: str = "CASH") -> ProviderResponse:
        ...

    def get_ohlc(self, symbols: Sequence[str], segment: str = "CASH") -> ProviderResponse:
        ...

    def get_historical_candles(
        self,
        exchange: str,
        segment: str,
        symbol: str,
        start_time: str,
        end_time: str,
        interval: str,
    ) -> ProviderResponse:
        ...
