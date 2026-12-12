"""Groww implementation of the common read-only market-data interface."""
from __future__ import annotations

from typing import Sequence

from groww_client import GrowwClient
from market_data_contracts import ProviderResponse


class GrowwProvider:
    provider_name = "groww"

    def __init__(self, client: GrowwClient | None = None):
        self.client = client or GrowwClient()

    def get_ltp(self, symbols: Sequence[str], segment: str = "CASH") -> ProviderResponse:
        payload = self.client.get_ltp(list(symbols), segment=segment)
        return ProviderResponse.wrap(self.provider_name, "LTP", payload)

    def get_ohlc(self, symbols: Sequence[str], segment: str = "CASH") -> ProviderResponse:
        payload = self.client.get_ohlc(list(symbols), segment=segment)
        return ProviderResponse.wrap(self.provider_name, "OHLC", payload)

    def get_historical_candles(
        self,
        exchange: str,
        segment: str,
        symbol: str,
        start_time: str,
        end_time: str,
        interval: str,
    ) -> ProviderResponse:
        payload = self.client.get_historical_candles(
            exchange=exchange,
            segment=segment,
            groww_symbol=symbol,
            start_time=start_time,
            end_time=end_time,
            candle_interval=interval,
        )
        return ProviderResponse.wrap(self.provider_name, "HISTORICAL_CANDLES", payload)
