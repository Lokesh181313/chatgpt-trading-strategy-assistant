"""Provider-neutral live market tick validation, storage and threshold alerts."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import RLock
from typing import Any


def _utc_now():
    return datetime.now(timezone.utc)


def _parse_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Broker feeds commonly provide epoch milliseconds; accept seconds too.
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    return None


@dataclass(frozen=True)
class MarketTick:
    provider: str
    symbol: str
    ltp: float
    market_time: str | None
    received_at: str
    freshness: str
    raw: dict

    def to_dict(self):
        return asdict(self)


def normalize_tick(provider: str, symbol: str, payload: dict) -> MarketTick:
    """Normalize a provider tick without inventing missing timestamps or prices."""
    if not isinstance(payload, dict):
        raise ValueError("tick payload must be an object")
    raw_ltp = payload.get("ltp", payload.get("lp", payload.get("last_price")))
    try:
        ltp = float(raw_ltp)
    except (TypeError, ValueError) as exc:
        raise ValueError("tick has no valid last-traded price") from exc
    if ltp <= 0:
        raise ValueError("last-traded price must be positive")

    # FYERS SymbolUpdate uses epoch-second last_traded_time/exch_feed_time.
    # Groww commonly supplies tsInMillis. Preserve UNKNOWN when none is present.
    raw_time = (
        payload.get("tsInMillis")
        or payload.get("timestamp")
        or payload.get("exch_feed_time")
        or payload.get("last_traded_time")
        or payload.get("last_trade_time")
    )
    market_dt = _parse_timestamp(raw_time)
    now = _utc_now()
    freshness = "UNKNOWN"
    if market_dt:
        age = (now - market_dt).total_seconds()
        freshness = "FRESH" if -5 <= age <= 15 else "STALE"
    return MarketTick(
        provider=provider.lower(),
        symbol=symbol,
        ltp=ltp,
        market_time=market_dt.isoformat() if market_dt else None,
        received_at=now.isoformat(),
        freshness=freshness,
        raw=payload,
    )


class LiveMarketStore:
    """Thread-safe latest-tick store with explicit threshold alert rules."""

    def __init__(self):
        self._lock = RLock()
        self._latest: dict[str, MarketTick] = {}
        self._baselines: dict[str, float] = {}
        self._thresholds: dict[str, float] = {}
        self._alerts: list[dict] = []
        self._provider_connections: dict[str, bool] = {}

    def set_provider_connection(self, provider: str, connected: bool):
        """Track transport connection separately from receipt of market ticks."""
        with self._lock:
            self._provider_connections[provider.lower()] = bool(connected)

    def set_baseline(self, symbol: str, reference_price: float):
        if reference_price <= 0:
            raise ValueError("reference_price must be positive")
        with self._lock:
            self._baselines[symbol] = float(reference_price)

    def set_threshold(self, symbol: str, move_percent: float):
        if not 0 < move_percent <= 50:
            raise ValueError("move_percent must be greater than 0 and at most 50")
        with self._lock:
            self._thresholds[symbol] = float(move_percent)

    def ingest(self, tick: MarketTick):
        with self._lock:
            self._latest[tick.symbol] = tick
            baseline = self._baselines.get(tick.symbol)
            threshold = self._thresholds.get(tick.symbol)
            if baseline and threshold:
                move = (tick.ltp - baseline) / baseline * 100
                if abs(move) >= threshold:
                    alert = {
                        "type": "PRICE_MOVE_THRESHOLD",
                        "symbol": tick.symbol,
                        "provider": tick.provider,
                        "move_percent": round(move, 4),
                        "threshold_percent": threshold,
                        "direction": "UP" if move > 0 else "DOWN",
                        "market_time": tick.market_time,
                        "received_at": tick.received_at,
                        "freshness": tick.freshness,
                        "requires_confirmation": True,
                    }
                    if not any(
                        a["symbol"] == tick.symbol
                        and a["direction"] == alert["direction"]
                        and a["type"] == alert["type"]
                        for a in self._alerts[-100:]
                    ):
                        self._alerts.append(alert)
            return tick

    def latest(self, symbol: str | None = None):
        with self._lock:
            if symbol:
                tick = self._latest.get(symbol)
                return tick.to_dict() if tick else None
            return {key: value.to_dict() for key, value in self._latest.items()}

    def alerts(self, limit: int = 50):
        with self._lock:
            return list(self._alerts[-max(1, min(limit, 200)):])

    def status(self):
        with self._lock:
            now = _utc_now()
            symbols = {}
            for symbol, tick in self._latest.items():
                market_dt = _parse_timestamp(tick.market_time)
                if market_dt is None:
                    freshness = "UNKNOWN"
                else:
                    freshness = (
                        "FRESH" if -5 <= (now - market_dt).total_seconds() <= 15
                        else "STALE"
                    )
                symbols[symbol] = {
                    "provider": tick.provider,
                    "freshness": freshness,
                    "received_at": tick.received_at,
                    "market_time": tick.market_time,
                }
            providers_with_ticks = sorted({tick.provider for tick in self._latest.values()})
            connected_providers = sorted(
                provider for provider, connected in self._provider_connections.items()
                if connected
            )
            return {
                "streaming_runtime": "IN_PROCESS_STORE",
                "connected": bool(connected_providers),
                "connected_providers": connected_providers,
                "providers_with_ticks": providers_with_ticks,
                "first_tick_received": bool(providers_with_ticks),
                "symbols_seen": len(symbols),
                "symbols": symbols,
                "note": "Socket connection and receipt of market ticks are reported separately.",
            }
