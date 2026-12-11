"""Read-only Groww market-data client.

This module intentionally exposes market-data methods only. It has no order
placement, modification, or cancellation functionality.
"""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://api.groww.in"
API_VERSION = "1.0"


class GrowwAPIError(RuntimeError):
    """Raised when Groww returns an API or transport error."""


class GrowwClient:
    def __init__(self, access_token=None, timeout=10):
        self.access_token = access_token or os.getenv("GROWW_ACCESS_TOKEN")
        self.timeout = timeout

    def _get(self, path, params):
        if not self.access_token:
            raise GrowwAPIError("GROWW_ACCESS_TOKEN is not configured.")

        query = urlencode(params, doseq=True)
        request = Request(
            f"{BASE_URL}{path}?{query}",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self.access_token}",
                "X-API-VERSION": API_VERSION,
            },
            method="GET",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise GrowwAPIError(f"Groww HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            raise GrowwAPIError(f"Unable to reach Groww API: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GrowwAPIError("Groww returned an invalid JSON response.") from exc

        if data.get("status") == "FAILURE":
            raise GrowwAPIError(str(data.get("error", "Groww API request failed.")))
        if data.get("status") != "SUCCESS":
            raise GrowwAPIError("Unexpected response from Groww API.")
        return data.get("payload", {})

    def get_ltp(self, exchange_symbols, segment="CASH"):
        """Fetch LTP for up to 50 symbols, e.g. ['NSE_RELIANCE', 'BSE_SENSEX']."""
        symbols = list(exchange_symbols)
        if not symbols or len(symbols) > 50:
            raise ValueError("Provide between 1 and 50 exchange symbols.")
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        return self._get(
            "/v1/live-data/ltp",
            {"segment": segment, "exchange_symbols": symbols},
        )

    def get_ohlc(self, exchange_symbols, segment="CASH"):
        """Fetch current-session OHLC snapshot for up to 50 symbols."""
        symbols = list(exchange_symbols)
        if not symbols or len(symbols) > 50:
            raise ValueError("Provide between 1 and 50 exchange symbols.")
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        return self._get(
            "/v1/live-data/ohlc",
            {"segment": segment, "exchange_symbols": symbols},
        )

    def get_historical_candles(
        self, exchange, segment, groww_symbol, start_time, end_time, candle_interval
    ):
        """Fetch interval-based historical candles (not the live OHLC snapshot)."""
        if exchange not in {"NSE", "BSE"}:
            raise ValueError("exchange must be NSE or BSE.")
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        if not all([groww_symbol, start_time, end_time, candle_interval]):
            raise ValueError("All historical candle parameters are required.")
        return self._get(
            "/v1/historical/candles",
            {
                "exchange": exchange,
                "segment": segment,
                "groww_symbol": groww_symbol,
                "start_time": start_time,
                "end_time": end_time,
                "candle_interval": candle_interval,
            },
        )
