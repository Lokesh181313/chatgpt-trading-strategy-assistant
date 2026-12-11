"""Strictly read-only Groww market-data client.

Only documented GET market-data routes are implemented. No order, portfolio,
position, margin, or account mutation methods are provided.
"""
import json
import os
from datetime import date, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://api.groww.in"
API_VERSION = "1.0"
ALLOWED_EXCHANGES = {"NSE", "BSE"}
ALLOWED_UNDERLYINGS = {"NIFTY", "BANKNIFTY", "SENSEX"}
ALLOWED_INTERVALS = {"1minute", "5minute", "10minute", "15minute", "30minute", "60minute", "day"}


class GrowwApiError(RuntimeError):
    """Sanitized provider error; never includes authorization headers or tokens."""


class GrowwReadOnlyClient:
    def __init__(self, token=None, timeout=8):
        self._token = token or os.getenv("GROWW_ACCESS_TOKEN", "").strip()
        self.timeout = max(1, min(int(timeout), 15))

    @property
    def configured(self):
        return bool(self._token)

    def _get(self, path, params=None):
        if not self._token:
            raise GrowwApiError("Groww access token is not configured.")
        if not path.startswith("/") or path.startswith("//"):
            raise GrowwApiError("Invalid provider route.")
        query = "?" + urlencode(params) if params else ""
        request = Request(
            BASE_URL + path + query,
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer " + self._token,
                "X-API-VERSION": API_VERSION,
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise GrowwApiError("Groww authorization failed or expired. Re-authorize in Groww; do not share the token.") from None
            if exc.code == 429:
                raise GrowwApiError("Groww rate limit reached. Retry after the provider limit window.") from None
            raise GrowwApiError("Groww market-data request failed with HTTP " + str(exc.code) + ".") from None
        except (URLError, TimeoutError):
            raise GrowwApiError("Groww market-data service is unreachable or timed out.") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise GrowwApiError("Groww returned an unreadable response.") from None
        if not isinstance(payload, dict) or payload.get("status") != "SUCCESS":
            raise GrowwApiError("Groww did not return a successful market-data response.")
        return payload.get("payload", {})

    def get_ltp(self, exchange_symbols, segment="CASH"):
        if not isinstance(exchange_symbols, (list, tuple)) or not 1 <= len(exchange_symbols) <= 50:
            raise ValueError("Provide between 1 and 50 exchange-symbol identifiers.")
        if segment not in {"CASH", "FNO"}:
            raise ValueError("Only CASH and FNO market-data segments are supported.")
        symbols = []
        for value in exchange_symbols:
            item = str(value).strip()
            parts = item.split("_", 1)
            if len(parts) != 2 or parts[0] not in ALLOWED_EXCHANGES or not parts[1]:
                raise ValueError("Each identifier must use NSE_SYMBOL or BSE_SYMBOL format.")
            symbols.append(item)
        return self._get("/v1/live-data/ltp", {"segment": segment, "exchange_symbols": ",".join(symbols)})

    def get_quote(self, exchange, segment, trading_symbol):
        exchange = str(exchange).upper()
        if exchange not in ALLOWED_EXCHANGES or segment not in {"CASH", "FNO"} or not trading_symbol:
            raise ValueError("Invalid exchange, segment or trading symbol.")
        return self._get("/v1/live-data/quote", {"exchange": exchange, "segment": segment, "trading_symbol": trading_symbol})

    def get_option_chain(self, exchange, underlying, expiry_date):
        exchange = str(exchange).upper()
        underlying = str(underlying).upper()
        if exchange not in ALLOWED_EXCHANGES or underlying not in ALLOWED_UNDERLYINGS:
            raise ValueError("Unsupported exchange or index underlying.")
        try:
            expiry = date.fromisoformat(expiry_date).isoformat()
        except (TypeError, ValueError):
            raise ValueError("expiry_date must use YYYY-MM-DD format.") from None
        return self._get(
            "/v1/option-chain/exchange/" + exchange + "/underlying/" + underlying,
            {"expiry_date": expiry},
        )

    def get_historical_candles(self, exchange, segment, groww_symbol, start_time, end_time, candle_interval):
        exchange = str(exchange).upper()
        if exchange not in ALLOWED_EXCHANGES or segment not in {"CASH", "FNO"}:
            raise ValueError("Unsupported exchange or segment.")
        if candle_interval not in ALLOWED_INTERVALS:
            raise ValueError("Unsupported candle interval.")
        if not groww_symbol or not start_time or not end_time:
            raise ValueError("Groww symbol, start_time and end_time are required.")
        return self._get("/v1/historical/candles", {
            "exchange": exchange, "segment": segment, "groww_symbol": groww_symbol,
            "start_time": start_time, "end_time": end_time, "candle_interval": candle_interval,
        })

    def status(self):
        return {
            "provider": "Groww",
            "configured": self.configured,
            "connected": False,
            "market_data_available": False,
            "mode": "read_only",
            "message": "Token is configured; connectivity is only confirmed after a successful market-data request." if self.configured else "GROWW_ACCESS_TOKEN is not configured.",
            "token_expiry_note": "Groww access tokens expire daily at 6:00 AM; refresh/reauthorization handling is not automated.",
        }


def get_groww_client():
    return GrowwReadOnlyClient()
