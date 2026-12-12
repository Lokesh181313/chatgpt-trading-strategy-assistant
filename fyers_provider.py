"""FYERS implementation of the common read-only market-data interface."""
from __future__ import annotations

from fyers_client import FyersClient
from market_data_contracts import ProviderResponse


class FyersProvider:
    provider_name = "fyers"

    def __init__(self, client: FyersClient | None = None):
        self.client = client or FyersClient()

    def get_ltp(self, symbols, segment: str = "CASH") -> ProviderResponse:
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        payload = self.client.get_quotes(symbols)
        return ProviderResponse.wrap(self.provider_name, "QUOTE_SNAPSHOT", payload)

    def get_ohlc(self, symbols, segment: str = "CASH") -> ProviderResponse:
        # FYERS Quotes includes open/high/low/previous-close and LTP fields.
        if segment not in {"CASH", "FNO"}:
            raise ValueError("segment must be CASH or FNO.")
        payload = self.client.get_quotes(symbols)
        return ProviderResponse.wrap(self.provider_name, "OHLC_QUOTE_SNAPSHOT", payload)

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
        return ProviderResponse.wrap(self.provider_name, "HISTORICAL_CANDLES", payload)
