"""Read-only FYERS API v3 market-data client using the documented REST API."""
from __future__ import annotations

import json
import os
from datetime import date, datetime, time, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


DATA_BASE_URL = "https://api-t1.fyers.in/data"
INDIA_TZ = ZoneInfo("Asia/Kolkata")
_ALLOWED_RESOLUTIONS = {
    "5S", "10S", "15S", "30S", "45S",
    "1", "2", "3", "5", "10", "15", "20", "30",
    "60", "120", "240", "D", "1D", "1W", "1M",
}
_INTERVAL_ALIASES = {
    "1minute": "1", "2minute": "2", "3minute": "3",
    "5minute": "5", "10minute": "10", "15minute": "15",
    "20minute": "20", "30minute": "30", "60minute": "60",
    "120minute": "120", "240minute": "240",
    "1day": "D", "day": "D", "1week": "1W", "1month": "1M",
}


class FyersAPIError(RuntimeError):
    """Raised for FYERS authentication, API, transport, or response errors."""


class FyersClient:
    def __init__(self, client_id=None, access_token=None, timeout=10):
        self.client_id = client_id or os.getenv("FYERS_CLIENT_ID")
        if access_token:
            self.access_token = access_token
        else:
            # Prefer the encrypted OAuth token; retain the legacy env fallback for migration.
            from fyers_auth import get_access_token
            self.access_token = get_access_token()
        self.timeout = timeout

    def _get(self, path: str, params: dict) -> dict:
        if not self.client_id or not self.access_token:
            raise FyersAPIError(
                "FYERS_CLIENT_ID and FYERS_ACCESS_TOKEN must be configured."
            )

        url = f"{DATA_BASE_URL}{path}?{urlencode(params)}"
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (compatible; MarketIntelligence/1.0; +https://fyers.in)",
                "Authorization": f"{self.client_id}:{self.access_token}",
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            # Report only a short, sanitized FYERS diagnostic. Never include headers,
            # the request URL, credentials, tokens, or an unbounded upstream body.
            detail = f"FYERS HTTP {exc.code} response."
            try:
                raw_error = exc.read(4096).decode("utf-8", errors="replace")
                error_payload = json.loads(raw_error)
                if isinstance(error_payload, dict):
                    # Include only known diagnostic fields and field names. Do not echo
                    # arbitrary upstream values, which could contain sensitive data.
                    safe_fields = ("s", "code", "message", "error", "error_code",
                                   "error_description", "msg", "status", "status_code")
                    present = [key for key in safe_fields if key in error_payload]
                    if present:
                        detail += " FYERS fields=" + ",".join(present) + "."
                    code = error_payload.get("code", error_payload.get("error_code"))
                    message = (
                        error_payload.get("message")
                        or error_payload.get("error_description")
                        or error_payload.get("error")
                        or error_payload.get("msg")
                    )
                    if code is not None:
                        detail += f" FYERS code={str(code)[:40]}."
                    elif "s" in error_payload:
                        detail += f" FYERS status={str(error_payload['s'])[:30]}."
                    if isinstance(message, str):
                        message = " ".join(message.split())[:200]
                        import re
                        for secret in (self.access_token, self.client_id, os.getenv("FYERS_APP_SECRET", "")):
                            if secret:
                                message = message.replace(secret, "[REDACTED]")
                        message = re.sub(
                            r"(?i)(access[_ -]?token|authorization|app[_ -]?secret)\\s*[:=]\\s*\\S+",
                            r"\\1=[REDACTED]",
                            message,
                        )
                        if message:
                            detail += f" Message: {message}"
                    else:
                        detail += " FYERS response did not contain a recognized message field."
                else:
                    detail += " FYERS returned a non-JSON error response."
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                detail += " FYERS returned a non-JSON error response."
            raise FyersAPIError(detail) from exc
        except (URLError, TimeoutError) as exc:
            raise FyersAPIError("Unable to reach FYERS market-data API.") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FyersAPIError("FYERS returned an invalid JSON response.") from exc

        if not isinstance(payload, dict):
            raise FyersAPIError("FYERS returned an unexpected response format.")
        if payload.get("s") != "ok":
            code = payload.get("code")
            message = payload.get("message") or "FYERS market-data request failed."
            raise FyersAPIError(f"FYERS API error (code={code}): {message}")
        return payload

    @staticmethod
    def _validate_symbols(symbols):
        values = list(symbols)
        if not values or len(values) > 50:
            raise ValueError("Provide between 1 and 50 FYERS symbols.")
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("Every FYERS symbol must be a non-empty string.")
        return values

    def get_quotes(self, symbols):
        values = self._validate_symbols(symbols)
        return self._get("/quotes", {"symbols": ",".join(values)})

    def get_option_chain(self, symbol, strikecount=5, timestamp=None, greeks=True):
        """Read-only FYERS option chain with optional per-contract Greeks."""
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be a non-empty FYERS underlying symbol.")
        if not (1 <= int(strikecount) <= 50):
            raise ValueError("strikecount must be between 1 and 50.")
        params = {
            "symbol": symbol.strip(),
            "strikecount": str(int(strikecount)),
            "greeks": "1" if greeks else "0",
        }
        if timestamp not in (None, ""):
            value = str(timestamp).strip()
            if not value.isdigit():
                raise ValueError("timestamp must be an expiry epoch from FYERS expiryData.")
            params["timestamp"] = value
        return self._get("/options-chain-v3", params)

    def get_historical_candles(
        self, symbol, start_time, end_time, resolution, segment="CASH"
    ):
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("symbol must be a non-empty FYERS symbol.")
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")

        normalized_resolution = _INTERVAL_ALIASES.get(
            str(resolution).lower(), str(resolution)
        )
        if normalized_resolution not in _ALLOWED_RESOLUTIONS:
            raise ValueError("Unsupported FYERS candle resolution.")

        range_from = self._to_epoch(start_time)
        range_to = self._to_epoch(end_time)
        if range_from >= range_to:
            raise ValueError("start_time must be earlier than end_time.")

        params = {
            "symbol": symbol,
            "resolution": normalized_resolution,
            "date_format": "0",
            "range_from": str(range_from),
            "range_to": str(range_to),
        }
        if segment == "FNO":
            params["cont_flag"] = "1"
            params["oi_flag"] = "1"
        return self._get("/history", params)

    @staticmethod
    def _to_epoch(value) -> int:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, time.min, tzinfo=INDIA_TZ)
        elif isinstance(value, str):
            text = value.strip()
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                try:
                    parsed_date = date.fromisoformat(text)
                except ValueError as exc:
                    raise ValueError(
                        "Dates must be ISO-8601 timestamps or YYYY-MM-DD."
                    ) from exc
                parsed = datetime.combine(parsed_date, time.min, tzinfo=INDIA_TZ)
        else:
            raise ValueError("Dates must be ISO-8601 timestamps or date values.")

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            parsed = parsed.replace(tzinfo=INDIA_TZ)
        return int(parsed.astimezone(timezone.utc).timestamp())
