"""FYERS implementation of the common read-only market-data interface."""
from __future__ import annotations

from fyers_client import FyersClient
from market_data_contracts import ProviderResponse


def normalize_fyers_quotes(payload: dict) -> dict:
    """Extract documented quote values without inventing a trade timestamp.

    FYERS documents quote field tt as today's time, not last-traded time;
    therefore freshness and market_timestamp deliberately remain unknown.
    """
    entries = payload.get("d", []) if isinstance(payload, dict) else []
    quotes = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        values = entry.get("v") if isinstance(entry.get("v"), dict) else {}
        quotes.append({
            "symbol": entry.get("n") or values.get("symbol"),
            "status": entry.get("s", "unknown"),
            "last_price": values.get("lp"),
            "change": values.get("ch"),
            "change_percent": values.get("chp"),
            "open": values.get("open_price"),
            "high": values.get("high_price"),
            "low": values.get("low_price"),
            "previous_close": values.get("prev_close_price"),
            "bid": values.get("bid"),
            "ask": values.get("ask"),
            "spread": values.get("spread"),
            "average_traded_price": values.get("atp"),
            "volume": values.get("volume"),
            "exchange": values.get("exchange"),
            "fy_token": values.get("fyToken"),
            "provider_today_time": values.get("tt"),
            "timestamp_note": "FYERS tt is today's time, not a verified last-trade timestamp.",
        })
    successful = [item for item in quotes if str(item.get("status")).lower() == "ok"]
    return {
        "quote_access_confirmed": bool(payload.get("s") == "ok" and successful),
        "successful_symbols": len(successful),
        "failed_symbols": len(quotes) - len(successful),
        "freshness": "UNKNOWN",
        "freshness_note": "The Quotes API tt field is not a last-trade timestamp; no reliable quote-age measurement is available.",
        "quotes": quotes,
    }


def normalize_fyers_historical_evidence(payload: dict) -> dict:
    """Validate FYERS epoch candle timestamps without claiming freshness.

    The returned source_time is the last candle's start timestamp, not the
    response time or proof that the last candle is complete.
    """
    from datetime import datetime, timezone
    from math import isfinite

    raw = payload.get("candles") if isinstance(payload, dict) else None
    if not isinstance(raw, list) or not raw:
        return {
            "timestamps_verified": False,
            "source_time": None,
            "timestamp_evidence": "No candle timestamps were supplied.",
        }

    stamps = []
    try:
        for candle in raw:
            if not isinstance(candle, (list, tuple)) or not candle:
                raise ValueError("Malformed candle timestamp row.")
            epoch = float(candle[0])
            if not isfinite(epoch):
                raise ValueError("Non-finite candle timestamp.")
            stamps.append(epoch)
        if any(current <= previous for previous, current in zip(stamps, stamps[1:])):
            raise ValueError("Candle timestamps are not strictly increasing.")
        source_time = datetime.fromtimestamp(stamps[-1], tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return {
            "timestamps_verified": False,
            "source_time": None,
            "timestamp_evidence": "FYERS epoch timestamps failed validation.",
        }

    return {
        "timestamps_verified": True,
        "source_time": source_time,
        "timestamp_evidence": "FYERS candle-start epoch timestamps validated; not a freshness or completion guarantee.",
    }


class FyersProvider:
    provider_name = "fyers"

    def __init__(self, client: FyersClient | None = None):
        self.client = client or FyersClient()

    def get_ltp(self, symbols, segment: str = "CASH") -> ProviderResponse:
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        payload = self.client.get_quotes(symbols)
        normalized = normalize_fyers_quotes(payload)
        return ProviderResponse.wrap(
            self.provider_name, "QUOTE_SNAPSHOT", payload, normalized=normalized
        )

    def get_ohlc(self, symbols, segment: str = "CASH") -> ProviderResponse:
        # FYERS Quotes includes open/high/low/previous-close and LTP fields.
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        payload = self.client.get_quotes(symbols)
        normalized = normalize_fyers_quotes(payload)
        return ProviderResponse.wrap(
            self.provider_name, "OHLC_QUOTE_SNAPSHOT", payload, normalized=normalized
        )

    def get_historical_candles(
        self,
        exchange: str,
        segment: str,
        symbol: str,
        start_time: str,
        end_time: str,
        interval: str,
    ) -> ProviderResponse:
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("exchange must be NSE or BSE.")
        payload = self.client.get_historical_candles(
            symbol=symbol,
            start_time=start_time,
            end_time=end_time,
            resolution=interval,
            segment=segment,
        )
        evidence = normalize_fyers_historical_evidence(payload)
        return ProviderResponse.wrap(
            self.provider_name,
            "HISTORICAL_CANDLES",
            payload,
            market_timestamp=evidence["source_time"],
            normalized=evidence,
        )
