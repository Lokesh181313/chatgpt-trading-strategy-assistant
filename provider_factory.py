"""Read-only market-data provider factory."""
from fyers_provider import FyersProvider
from groww_provider import GrowwProvider


class ProviderNotImplementedError(RuntimeError):
    pass


def get_market_data_provider(provider_name: str):
    normalized = provider_name.strip().lower() if isinstance(provider_name, str) else ""
    if normalized == "groww":
        return GrowwProvider()
    if normalized == "fyers":
        return FyersProvider()
    raise ValueError("provider must be groww or fyers")
