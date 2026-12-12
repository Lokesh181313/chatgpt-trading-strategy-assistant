"""Groww read-only market-data API with India market-session utilities.

This service never places, modifies, or cancels orders.
"""
from collections import defaultdict
from datetime import datetime
import hmac
import os
from typing import List, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from groww_client import GrowwAPIError, GrowwClient
from fyers_client import FyersAPIError
from market_calendar import classify_indian_cash_session
from provider_registry import get_provider_statuses
from provider_factory import get_market_data_provider, ProviderNotImplementedError
from live_market import LiveMarketStore
from streaming_service import LiveStreamService
from instrument_master import InstrumentMaster
from scanner_engine import ScannerInputError, analyze_stock, rank_stock_setups
from historical_data import HistoricalDataError, normalize_historical_payload

load_dotenv()
instrument_master = InstrumentMaster()
app = FastAPI(title="Indian Market Intelligence API", version="1.8.0")
live_stream_service = LiveStreamService()
live_market_store = live_stream_service.store


class GrowwLTPRequest(BaseModel):
    exchange_symbols: List[str] = Field(min_length=1, max_length=50)
    segment: Literal["CASH", "FNO"] = "CASH"


class GrowwHistoricalCandlesRequest(BaseModel):
    exchange: Literal["NSE", "BSE"]
    segment: Literal["CASH", "FNO"]
    groww_symbol: str
    start_time: str
    end_time: str
    candle_interval: str


class UnifiedLTPRequest(BaseModel):
    symbols: List[str] = Field(min_length=1, max_length=50)
    segment: Literal["CASH", "FNO"] = "CASH"


class UnifiedHistoricalCandlesRequest(BaseModel):
    exchange: Literal["NSE", "BSE"]
    segment: Literal["CASH", "FNO"]
    symbol: str
    start_time: str
    end_time: str
    interval: str


class Candle(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class CandleList(BaseModel):
    candles: List[Candle]


class ScannerItem(BaseModel):
    symbol: str = Field(min_length=1, max_length=80)
    candles: List[Candle] = Field(min_length=55, max_length=5000)


class ScannerBatchRequest(BaseModel):
    items: List[ScannerItem] = Field(min_length=1, max_length=200)
    capital: float = Field(default=100000, gt=0)
    risk_percent: float = Field(default=0.5, gt=0, le=2)
    breakout_lookback: int = Field(default=20, ge=10, le=50)
    limit: int = Field(default=50, ge=1, le=200)


class HistoricalScannerItem(BaseModel):
    provider: Literal["groww", "fyers"]
    symbol: str = Field(min_length=1, max_length=100)
    exchange: Literal["NSE", "BSE"]
    segment: Literal["CASH", "FNO"] = "CASH"


class HistoricalScannerRequest(BaseModel):
    items: List[HistoricalScannerItem] = Field(min_length=1, max_length=50)
    start_time: str
    end_time: str
    interval: str = "5minute"
    capital: float = Field(default=100000, gt=0)
    risk_percent: float = Field(default=0.5, gt=0, le=2)
    breakout_lookback: int = Field(default=20, ge=10, le=50)
    limit: int = Field(default=50, ge=1, le=50)


class UniverseScannerRequest(BaseModel):
    provider: Literal["groww", "fyers"]
    exchange: Literal["NSE", "BSE"] = "NSE"
    instrument_type: Literal["EQUITY", "FUTURE", "OPTION", "INDEX"] = "EQUITY"
    query: str | None = Field(default=None, max_length=80)
    offset: int = Field(default=0, ge=0)
    max_symbols: int = Field(default=20, ge=1, le=50)
    start_time: str
    end_time: str
    interval: str = "5minute"
    segment: Literal["CASH", "FNO"] = "CASH"
    capital: float = Field(default=100000, gt=0)
    risk_percent: float = Field(default=0.5, gt=0, le=2)
    breakout_lookback: int = Field(default=20, ge=10, le=50)
    limit: int = Field(default=20, ge=1, le=50)


def label_session(utc_iso_time: str) -> str:
    dt = datetime.fromisoformat(utc_iso_time.replace("Z", "+00:00"))
    hour = dt.hour
    if 0 <= hour < 7:
        return "Asia"
    if 7 <= hour < 12:
        return "London"
    if 12 <= hour < 17:
        return "NewYork"
    if 17 <= hour < 24:
        return "PostNY"
    return "Unknown"


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "Indian Market Intelligence API",
        "providers": ["Groww", "FYERS"],
        "mode": "read-only",
    }


@app.get("/health")
def health():
    return {"status": "ok", "mode": "read-only"}


@app.get("/providers")
def providers():
    """Report implemented provider capabilities without claiming live connectivity."""
    return get_provider_statuses()


@app.get("/market-data/stream/status")
def market_stream_status():
    """Report stream-store state; does not imply an upstream broker connection."""
    return live_stream_service.status()


@app.get("/market-data/stream/latest")
def market_stream_latest(symbol: str | None = None):
    """Return latest normalized tick(s) received by this process, if any."""
    return {"data": live_market_store.latest(symbol)}


@app.get("/market-data/stream/alerts")
def market_stream_alerts(limit: int = 50):
    """Return locally generated price-threshold alerts; not forecasts."""
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 200")
    return {"alerts": live_market_store.alerts(limit)}


@app.post("/scanner/technical")
def technical_stock_scanner(req: ScannerBatchRequest):
    """Rank supplied candle histories; does not fetch live data or place orders."""
    results = []
    errors = []
    for item in req.items:
        try:
            results.append(analyze_stock(
                symbol=item.symbol,
                candles=[c.dict() for c in item.candles],
                capital=req.capital,
                risk_percent=req.risk_percent,
                breakout_lookback=req.breakout_lookback,
            ))
        except ScannerInputError as exc:
            errors.append({"symbol": item.symbol, "error": str(exc)})
    return {
        "status": "completed_with_errors" if errors else "completed",
        "scanned": len(req.items),
        "valid": len(results),
        "errors": errors,
        "ranked_setups": rank_stock_setups(results, limit=req.limit),
        "all_results": results,
        "data_source_note": "Caller-supplied candles only. This endpoint does not fetch broker data or imply live market coverage.",
    }


@app.post("/scanner/technical/fetch")
def fetch_and_scan_technical_stocks(req: HistoricalScannerRequest):
    """Fetch broker historical candles for selected symbols, normalize and scan them."""
    results = []
    errors = []
    for item in req.items:
        try:
            adapter = get_market_data_provider(item.provider)
            response = adapter.get_historical_candles(
                exchange=item.exchange,
                segment=item.segment,
                symbol=item.symbol,
                start_time=req.start_time,
                end_time=req.end_time,
                interval=req.interval,
            )
            candles = normalize_historical_payload(item.provider, response.payload)
            if len(candles) < 55:
                errors.append({
                    "provider": item.provider, "symbol": item.symbol,
                    "error": f"Only {len(candles)} candles returned; at least 55 are required."
                })
                continue
            analysis = analyze_stock(
                symbol=item.symbol, candles=candles, capital=req.capital,
                risk_percent=req.risk_percent,
                breakout_lookback=req.breakout_lookback,
            )
            analysis["provider"] = item.provider
            analysis["data_received_at"] = response.received_at
            analysis["market_data_freshness"] = "HISTORICAL"
            analysis["entitlement_verified"] = response.entitlement_verified
            results.append(analysis)
        except (GrowwAPIError, FyersAPIError) as exc:
            errors.append({
                "provider": item.provider, "symbol": item.symbol,
                "error": str(exc)
            })
        except (HistoricalDataError, ScannerInputError, ValueError) as exc:
            errors.append({
                "provider": item.provider, "symbol": item.symbol,
                "error": str(exc)
            })
        except Exception as exc:
            errors.append({
                "provider": item.provider, "symbol": item.symbol,
                "error": f"Unexpected {type(exc).__name__}; no result was generated."
            })
    return {
        "status": "completed_with_errors" if errors else "completed",
        "requested": len(req.items),
        "valid": len(results),
        "errors": errors,
        "ranked_setups": rank_stock_setups(results, limit=req.limit),
        "all_results": results,
        "source": "Groww/FYERS historical API",
        "data_note": "These are historical candle scans, not live alerts. Confirm the last candle is complete and current before trading. Provider plan limits and permissions apply. No orders are placed.",
    }


@app.post("/scanner/universe/fetch")
def scan_instrument_universe(req: UniverseScannerRequest):
    """Select a paginated broker-native universe and scan a bounded batch."""
    try:
        universe = instrument_master.list_instruments(
            provider=req.provider, exchange=req.exchange,
            instrument_type=req.instrument_type, query=req.query,
            limit=req.max_symbols, offset=req.offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not universe["results"]:
        return {
            "status": "no_matching_instruments", "universe": universe,
            "valid": 0, "ranked_setups": [], "errors": [],
            "data_note": "Refresh the official broker instrument master and check filters."
        }

    results, errors = [], []
    for instrument in universe["results"]:
        symbol = instrument["symbol"]
        try:
            adapter = get_market_data_provider(req.provider)
            response = adapter.get_historical_candles(
                exchange=req.exchange, segment=req.segment, symbol=symbol,
                start_time=req.start_time, end_time=req.end_time,
                interval=req.interval,
            )
            candles = normalize_historical_payload(req.provider, response.payload)
            if len(candles) < 55:
                errors.append({
                    "symbol": symbol,
                    "error": f"Only {len(candles)} candles returned; at least 55 are required."
                })
                continue
            analysis = analyze_stock(
                symbol=symbol, candles=candles, capital=req.capital,
                risk_percent=req.risk_percent,
                breakout_lookback=req.breakout_lookback,
            )
            analysis.update({
                "provider": req.provider,
                "instrument": instrument,
                "data_received_at": response.received_at,
                "market_data_freshness": "HISTORICAL",
                "entitlement_verified": response.entitlement_verified,
            })
            results.append(analysis)
        except (GrowwAPIError, FyersAPIError, HistoricalDataError, ScannerInputError, ValueError) as exc:
            errors.append({"symbol": symbol, "error": str(exc)})
        except Exception as exc:
            errors.append({
                "symbol": symbol,
                "error": f"Unexpected {type(exc).__name__}; no result was generated."
            })

    return {
        "status": "completed_with_errors" if errors else "completed",
        "universe": universe,
        "requested": len(universe["results"]),
        "valid": len(results),
        "errors": errors,
        "ranked_setups": rank_stock_setups(results, limit=req.limit),
        "all_results": results,
        "data_note": "Bounded historical batch only. Pagination is required to cover the full eligible universe; request volume and history windows are subject to broker account entitlements. This is not a continuous live scanner. No orders are placed.",
    }


@app.get("/instruments/status")
def instrument_master_status():
    """Report instrument-master source freshness and ingestion counts."""
    return instrument_master.status()


@app.get("/instruments/search")
def search_instruments(
    q: str,
    provider: Literal["groww", "fyers"] | None = None,
    exchange: Literal["NSE", "BSE", "MCX"] | None = None,
    segment: str | None = None,
    instrument_type: str | None = None,
    limit: int = 50,
):
    """Search only instruments already loaded from official broker masters."""
    try:
        return {"results": instrument_master.search(
            q, provider=provider, exchange=exchange, segment=segment,
            instrument_type=instrument_type, limit=limit
        )}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/instruments/refresh")
def refresh_instrument_masters(
    provider: Literal["groww", "fyers", "all"] = "all",
    x_refresh_key: str | None = Header(default=None),
):
    """Refresh official symbol masters; protected by a private server-side key."""
    expected_key = os.getenv("INSTRUMENT_MASTER_REFRESH_KEY")
    if not expected_key:
        raise HTTPException(status_code=503, detail="Instrument-master refresh is disabled until INSTRUMENT_MASTER_REFRESH_KEY is configured.")
    if not x_refresh_key or not hmac.compare_digest(x_refresh_key, expected_key):
        raise HTTPException(status_code=401, detail="Invalid refresh authorization.")
    try:
        if provider in {"groww", "all"}:
            instrument_master.refresh_groww()
        if provider in {"fyers", "all"}:
            instrument_master.refresh_fyers()
        return instrument_master.status()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Instrument-master refresh failed: {type(exc).__name__}") from exc


@app.get("/market/india/session")
def india_market_session(
    timestamp: str,
    exchange: Literal["NSE", "BSE"] = "NSE",
):
    """Classify an India cash-market clock window; holidays are not verified."""
    try:
        return classify_indian_cash_session(timestamp, exchange=exchange)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/market-data/{provider}/ltp")
def unified_market_ltp(provider: str, req: UnifiedLTPRequest):
    """Provider-neutral LTP endpoint; response retains provider-native payload."""
    try:
        adapter = get_market_data_provider(provider)
        return adapter.get_ltp(req.symbols, segment=req.segment).to_dict()
    except ProviderNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except (GrowwAPIError, FyersAPIError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/market-data/{provider}/ohlc")
def unified_market_ohlc(provider: str, req: UnifiedLTPRequest):
    """Provider-neutral OHLC endpoint; response retains provider-native payload."""
    try:
        adapter = get_market_data_provider(provider)
        return adapter.get_ohlc(req.symbols, segment=req.segment).to_dict()
    except ProviderNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except (GrowwAPIError, FyersAPIError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/market-data/{provider}/historical-candles")
def unified_market_historical_candles(
    provider: str, req: UnifiedHistoricalCandlesRequest
):
    """Provider-neutral historical candles endpoint."""
    try:
        adapter = get_market_data_provider(provider)
        return adapter.get_historical_candles(
            exchange=req.exchange,
            segment=req.segment,
            symbol=req.symbol,
            start_time=req.start_time,
            end_time=req.end_time,
            interval=req.interval,
        ).to_dict()
    except ProviderNotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except GrowwAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/groww/ltp")
def groww_ltp(req: GrowwLTPRequest):
    """Read-only Groww last-traded-price lookup."""
    try:
        return {"status": "success", "ltp": GrowwClient().get_ltp(
            req.exchange_symbols, segment=req.segment
        )}
    except GrowwAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/groww/ohlc")
def groww_ohlc(req: GrowwLTPRequest):
    """Read-only current-session OHLC snapshot."""
    try:
        return {"status": "success", "ohlc": GrowwClient().get_ohlc(
            req.exchange_symbols, segment=req.segment
        )}
    except GrowwAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/groww/historical-candles")
def groww_historical_candles(req: GrowwHistoricalCandlesRequest):
    """Read-only interval candle history."""
    try:
        payload = GrowwClient().get_historical_candles(
            exchange=req.exchange,
            segment=req.segment,
            groww_symbol=req.groww_symbol,
            start_time=req.start_time,
            end_time=req.end_time,
            candle_interval=req.candle_interval,
        )
        return {"status": "success", "data": payload}
    except GrowwAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/tag-sessions")
def tag_sessions(data: CandleList):
    try:
        return [
            {**c.dict(), "session": label_session(c.time)}
            for c in data.candles
        ]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/session-levels")
def session_levels(data: CandleList):
    try:
        groups = defaultdict(list)
        for candle in data.candles:
            groups[label_session(c.time)].append(candle)
        return {
            session: {
                "high": max(c.high for c in candles),
                "low": min(c.low for c in candles),
            }
            for session, candles in groups.items()
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
