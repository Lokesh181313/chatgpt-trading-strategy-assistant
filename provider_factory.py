"""Read-only market-data provider factory."""
from groww_provider import GrowwProvider


class ProviderNotImplementedError(RuntimeError):
    pass


def get_market_data_provider(provider_name: str):
    normalized = provider_name.strip().lower() if isinstance(provider_name, str) else ""
    if normalized == "groww":
        return GrowwProvider()
    if normalized == "fyers":
        raise ProviderNotImplementedError(
            "FYERS adapter is not implemented yet; no data request was sent."
        )
    raise ValueError("provider must be groww or fyers")
