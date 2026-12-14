"""Groww read-only market-data API with India market-session utilities.

This service never places, modifies, or cancels orders.
"""
from collections import defaultdict
from contextlib import asynccontextmanager
import json
from datetime import datetime
import hmac
import os
from typing import List, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from groww_client import GrowwAPIError, GrowwClient
from fyers_client import FyersAPIError
from fyers_auth import FyersAuthError, configuration_status as fyers_auth_status, create_login_url as create_fyers_login_url, exchange_auth_code as exchange_fyers_auth_code
from market_calendar import classify_indian_cash_session
from provider_registry import get_provider_statuses
from provider_factory import get_market_data_provider, ProviderNotImplementedError
from live_market import LiveMarketStore
from streaming_service import LiveStreamService
from instrument_master import InstrumentMaster
from scanner_engine import ScannerInputError, analyze_stock, rank_stock_setups
from historical_data import HistoricalDataError, normalize_historical_payload
from data_quality import assess_historical_data_quality
from candle_completion import assess_candle_completion
from scan_coordinator import ScanCoordinator
from postgres_scan_coordinator import PostgresScanCoordinator
from request_control import controller_from_environment
from background_scan_worker import BackgroundScanWorker
from scan_alerts import ScanAlertStore
from notification_delivery import NotificationDeliveryStore
from fcm_dispatcher import FCMTopicDispatcher
from private_notification_delivery import PrivateNotificationStore
from private_fcm_dispatcher import PrivateFCMDispatcher
from device_registry import DeviceTokenRegistry, DeviceRegistryConfigurationError
from firebase_auth import verify_firebase_bearer

load_dotenv()
instrument_master = InstrumentMaster()
live_stream_service = LiveStreamService()
live_market_store = live_stream_service.store
def build_scan_coordinator():
    backend = os.getenv('SCAN_STATE_BACKEND', 'sqlite').strip().lower()
    if backend == 'postgres':
        database_url = os.getenv('SCAN_STATE_DATABASE_URL')
        if not database_url:
            raise RuntimeError(
                'SCAN_STATE_DATABASE_URL is required when SCAN_STATE_BACKEND=postgres'
            )
        schema = os.getenv('SCAN_STATE_SCHEMA', 'app_private').strip()
        return PostgresScanCoordinator(
            history_limit=1000, database_url=database_url, schema=schema
        )
    if backend != 'sqlite':
        raise RuntimeError('SCAN_STATE_BACKEND must be sqlite or postgres')
    return ScanCoordinator(history_limit=1000)


scan_coordinator = build_scan_coordinator()
scan_alert_store = ScanAlertStore(os.getenv('SCAN_ALERTS_DB', './data/scan_alerts.sqlite3'))
notification_delivery_store = NotificationDeliveryStore(os.getenv('NOTIFICATION_DB', './data/notifications.sqlite3'))
device_token_registry = DeviceTokenRegistry(os.getenv('DEVICE_TOKENS_DB', './data/device_tokens.sqlite3'))
private_notification_store = PrivateNotificationStore(os.getenv('PRIVATE_NOTIFICATION_DB', './data/private_notifications.sqlite3'))
firebase_bearer = HTTPBearer(auto_error=False)
provider_request_controller = controller_from_environment()
background_scan_worker = None
background_scan_boot_status = {
    "state": "DISABLED", "enabled": False,
    "note": "Set BACKGROUND_SCANNER_ENABLED=true and provide BACKGROUND_SCANNER_CONFIG to enable scheduled scans.",
}


@asynccontextmanager
async def lifespan(application):
    global background_scan_worker, background_scan_boot_status
    background_scan_worker = None
    background_scan_boot_status = {
        "state": "DISABLED", "enabled": False,
        "note": "Set BACKGROUND_SCANNER_ENABLED=true and provide BACKGROUND_SCANNER_CONFIG to enable scheduled scans.",
    }
    enabled = os.getenv("BACKGROUND_SCANNER_ENABLED", "false").strip().lower() == "true"
    if enabled:
        try:
            raw_config = os.getenv("BACKGROUND_SCANNER_CONFIG", "")
            if not raw_config:
                raise ValueError("BACKGROUND_SCANNER_CONFIG is required when worker is enabled.")
            config = RotatingUniverseScannerRequest(**json.loads(raw_config))
            interval = float(os.getenv("BACKGROUND_SCANNER_INTERVAL_SECONDS", "300"))
            background_scan_worker = BackgroundScanWorker(
                callback=lambda: scan_next_universe_page(config),
                interval_seconds=interval,
                shutdown_timeout_seconds=float(os.getenv("BACKGROUND_SCANNER_SHUTDOWN_TIMEOUT_SECONDS", "10")),
            )
            background_scan_boot_status = background_scan_worker.start()
        except Exception as exc:
            background_scan_worker = None
            background_scan_boot_status = {
                "state": "CONFIG_ERROR", "enabled": False,
                "error_type": type(exc).__name__,
            }
    try:
        yield
    finally:
        if background_scan_worker is not None:
            background_scan_boot_status = background_scan_worker.stop()


app = FastAPI(
    title="Indian Market Intelligence API", version="2.1.0",
    lifespan=lifespan,
)


class FyersStreamStartRequest(BaseModel):
    symbols: List[str] = Field(min_length=1, max_length=100)
    mode: Literal["SymbolUpdate"] = "SymbolUpdate"


class FyersStreamSubscribeRequest(BaseModel):
    symbols: List[str] = Field(min_length=1, max_length=100)
    mode: Literal["SymbolUpdate"] = "SymbolUpdate"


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

class FyersOptionChainRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=100)
    strikecount: int = Field(default=5, ge=1, le=50)
    timestamp: str | None = None
    greeks: bool = True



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
    exact_symbol: str | None = Field(default=None, min_length=1, max_length=160)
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


class DeviceRegistrationRequest(BaseModel):
    device_id: str = Field(min_length=8, max_length=128)
    platform: Literal["android"] = "android"
    fcm_token: str = Field(min_length=20, max_length=4096)


class PrivateNotificationPreferencesRequest(BaseModel):
    enabled: bool = False
    min_severity: Literal['MEDIUM', 'HIGH'] = 'HIGH'
    symbols: List[str] = Field(default_factory=list, max_length=100)


class NotificationPreferencesRequest(BaseModel):
    enabled: bool = False
    min_severity: Literal["MEDIUM", "HIGH"] = "MEDIUM"
    channels: List[Literal["email", "push", "webhook"]] = Field(default_factory=list)


class RotatingUniverseScannerRequest(BaseModel):
    provider: Literal["groww", "fyers"]
    exchange: Literal["NSE", "BSE"] = "NSE"
    instrument_type: Literal["EQUITY", "FUTURE", "OPTION", "INDEX"] = "EQUITY"
    query: str | None = Field(default=None, max_length=80)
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
    return {
        "status": "ok", "mode": "read-only",
        "background_scanner": get_background_scan_status(),
    }


def get_background_scan_status():
    if background_scan_worker is not None:
        return background_scan_worker.status()
    return dict(background_scan_boot_status)


@app.get("/scanner/worker/status")
def scanner_worker_status():
    """Report optional scheduler state; STOPPED/DISABLED is not active monitoring."""
    return get_background_scan_status()


@app.get("/fyers/auth/status")
def fyers_authentication_status():
    """Show FYERS OAuth configuration without exposing credentials or tokens."""
    return fyers_auth_status()


@app.get("/fyers/auth/login")
def fyers_authentication_login():
    """Start the user-driven FYERS OAuth login; the user completes FYERS 2FA."""
    try:
        return RedirectResponse(create_fyers_login_url(), status_code=302)
    except FyersAuthError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/fyers/auth/callback")
def fyers_authentication_callback(
    auth_code: str | None = None,
    state: str | None = None,
    s: str | None = None,
):
    """Validate the one-time OAuth state and securely store the encrypted FYERS token."""
    if s == "error" or not auth_code:
        raise HTTPException(status_code=400, detail="FYERS authorization was not completed.")
    try:
        result = exchange_fyers_auth_code(auth_code, state)
    except FyersAuthError as exc:
        # Token exchange failures are upstream failures, not malformed API requests.
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return HTMLResponse(
        "<html><body><h2>FYERS connected</h2>"
        "<p>Your access token was stored securely. You can close this page.</p>"
        "</body></html>"
    )


@app.get("/providers")
def providers():
    """Report implemented provider capabilities without claiming live connectivity."""
    return get_provider_statuses()


@app.get("/market-data/stream/status")
def market_stream_status():
    """Report stream-store state; does not imply an upstream broker connection."""
    return live_stream_service.status()


@app.get("/market-data/stream/sdk-status")
def market_stream_sdk_status():
    """Check optional FYERS WebSocket SDK availability without opening a broker socket."""
    try:
        from fyers_apiv3.FyersWebsocket import data_ws  # noqa: F401
        sdk_available = True
    except Exception:
        sdk_available = False
    return {
        "provider": "fyers",
        "sdk_available": sdk_available,
        "connection_started": False,
        "mode": "read-only",
        "note": "This checks SDK import only; it does not authenticate or open a WebSocket.",
    }


def require_firebase_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(firebase_bearer),
) -> str:
    return verify_firebase_bearer(credentials)


@app.post("/market-data/stream/fyers/start")
def market_stream_fyers_start(
    req: FyersStreamStartRequest,
    user_id: str = Depends(require_firebase_user),
):
    """Start a user-authorized, read-only FYERS market-data stream."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in req.symbols if s.strip()))
    if not symbols:
        raise HTTPException(status_code=400, detail="At least one valid FYERS symbol is required.")
    try:
        live_stream_service.start_fyers(symbols, mode=req.mode)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"FYERS stream could not start ({type(exc).__name__}).") from None
    return {
        "provider": "fyers",
        "status": live_stream_service.status()["providers"]["fyers"]["status"],
        "symbols_requested": len(symbols),
        "mode": req.mode,
        "read_only": True,
        "note": "A start request is not proof of live ticks; verify stream status and latest data.",
    }


@app.post("/market-data/stream/fyers/subscribe")
def market_stream_fyers_subscribe(
    req: FyersStreamSubscribeRequest,
    user_id: str = Depends(require_firebase_user),
):
    """Add read-only symbols to the existing authenticated FYERS data socket."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in req.symbols if s.strip()))
    if not symbols:
        raise HTTPException(status_code=400, detail="At least one valid FYERS symbol is required.")
    try:
        result = live_stream_service.subscribe_fyers(symbols, mode=req.mode)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"FYERS subscription failed ({type(exc).__name__}).") from None
    return {"provider": "fyers", "status": "SUBSCRIPTION_REQUESTED", **result, "read_only": True,
            "note": "A subscription request is not proof of fresh ticks; verify latest data per symbol."}


@app.post("/market-data/stream/fyers/stop")
def market_stream_fyers_stop(user_id: str = Depends(require_firebase_user)):
    """Stop the FYERS market-data stream; never affects broker orders."""
    result = live_stream_service.stop_fyers()
    return {"provider": "fyers", **result, "read_only": True}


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
        "retryable_error_count": sum(1 for item in errors if item.get("retryable") is True),
        "permanent_error_count": sum(1 for item in errors if item.get("retryable") is False),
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
            response = provider_request_controller.call(
                item.provider,
                lambda: adapter.get_historical_candles(
                    exchange=item.exchange,
                    segment=item.segment,
                    symbol=item.symbol,
                    start_time=req.start_time,
                    end_time=req.end_time,
                    interval=req.interval,
                ),
            )
            candles = normalize_historical_payload(item.provider, response.payload)
            completion = assess_candle_completion(
                candles=candles, interval=req.interval, requested_end=req.end_time
            )
            quality = assess_historical_data_quality(
                provider=item.provider,
                candles=candles,
                interval=req.interval,
                source_time=response.market_timestamp,
                received_at=response.received_at,
                entitlement_verified=response.entitlement_verified,
                timestamps_verified=bool(
                    isinstance(response.normalized, dict)
                    and response.normalized.get("timestamps_verified") is True
                ),
                completed_candles=completion.get("verified") is True and completion.get("completed") is True,
                gaps_valid=False,
                start_time=req.start_time,
                end_time=req.end_time,
                minimum_candles=55,
            )
            if not quality.signal_eligible:
                errors.append({
                    "provider": item.provider,
                    "symbol": item.symbol,
                    "error": "Historical data failed the signal-eligibility quality gate.",
                    "error_category": "data_quality_rejection",
                    "retryable": False,
                    "data_quality": quality.to_dict(),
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
            analysis["data_quality"] = quality.to_dict()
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
        "retryable_error_count": sum(1 for item in errors if item.get("retryable") is True),
        "permanent_error_count": sum(1 for item in errors if item.get("retryable") is False),
        "ranked_setups": rank_stock_setups(results, limit=req.limit),
        "all_results": results,
        "source": "Groww/FYERS historical API",
        "data_note": "These are historical candle scans, not live alerts. Confirm the last candle is complete and current before trading. Provider plan limits and permissions apply. No orders are placed.",
    }


@app.post("/scanner/universe/fetch")
def scan_instrument_universe(req: UniverseScannerRequest):
    """Select a paginated broker-native universe and scan a bounded batch."""
    try:
        if getattr(req, "exact_symbol", None):
            # Instrument-master text search is substring-based. Filter again
            # by exact symbol before any market-data request is made.
            candidates = instrument_master.list_instruments(
                provider=req.provider, exchange=req.exchange,
                instrument_type=req.instrument_type, query=req.exact_symbol,
                limit=5000, offset=0,
            )
            exact_matches = [
                item for item in candidates["results"]
                if item.get("symbol", "").upper() == req.exact_symbol.strip().upper()
            ]
            universe = {
                **candidates, "total": len(exact_matches),
                "offset": 0, "limit": len(exact_matches),
                "has_more": False, "results": exact_matches,
            }
        else:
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
            response = provider_request_controller.call(
                req.provider,
                lambda: adapter.get_historical_candles(
                    exchange=req.exchange, segment=req.segment, symbol=symbol,
                    start_time=req.start_time, end_time=req.end_time,
                    interval=req.interval,
                ),
            )
            candles = normalize_historical_payload(req.provider, response.payload)
            completion = assess_candle_completion(
                candles=candles, interval=req.interval, requested_end=req.end_time
            )
            quality = assess_historical_data_quality(
                provider=req.provider,
                candles=candles,
                interval=req.interval,
                source_time=response.market_timestamp,
                received_at=response.received_at,
                entitlement_verified=response.entitlement_verified,
                timestamps_verified=bool(
                    isinstance(response.normalized, dict)
                    and response.normalized.get("timestamps_verified") is True
                ),
                completed_candles=completion.get("verified") is True and completion.get("completed") is True,
                gaps_valid=False,
                start_time=req.start_time,
                end_time=req.end_time,
                minimum_candles=55,
            )
            if not quality.signal_eligible:
                errors.append({
                    "provider": req.provider,
                    "symbol": symbol,
                    "error": "Historical data failed the signal-eligibility quality gate.",
                    "data_quality": quality.to_dict(),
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
                "data_quality": quality.to_dict(),
            })
            results.append(analysis)
        except (GrowwAPIError, FyersAPIError, HistoricalDataError, ScannerInputError, ValueError) as exc:
            retryable = provider_request_controller.retryable(exc)
            errors.append({
                "symbol": symbol,
                "error": str(exc),
                "error_category": "transient_provider_failure" if retryable else "permanent_or_validation_failure",
                "retryable": retryable,
            })
        except Exception as exc:
            # Unknown failures are conservatively retried by leaving the page
            # cursor unchanged; do not silently skip an instrument.
            errors.append({
                "symbol": symbol,
                "error": f"Unexpected {type(exc).__name__}; no result was generated.",
                "error_category": "unexpected_failure",
                "retryable": True,
            })

    return {
        "status": "completed_with_errors" if errors else "completed",
        "universe": universe,
        "requested": len(universe["results"]),
        "valid": len(results),
        "errors": errors,
        "retryable_error_count": sum(1 for item in errors if item.get("retryable") is True),
        "permanent_error_count": sum(1 for item in errors if item.get("retryable") is False),
        "ranked_setups": rank_stock_setups(results, limit=req.limit),
        "all_results": results,
        "data_note": "Bounded historical batch only. Pagination is required to cover the full eligible universe; request volume and history windows are subject to broker account entitlements. This is not a continuous live scanner. No orders are placed.",
    }


@app.post("/scanner/universe/rotate")
def scan_next_universe_page(req: RotatingUniverseScannerRequest):
    """Automatically rotate through pages of the loaded broker instrument master."""
    key = scan_coordinator.key(
        req.provider, req.exchange, req.instrument_type, req.query
    )
    try:
        first_page = instrument_master.list_instruments(
            provider=req.provider, exchange=req.exchange,
            instrument_type=req.instrument_type, query=req.query,
            limit=1, offset=0,
        )
        page = scan_coordinator.reserve_page(
            key, first_page["total"], req.max_symbols
        )
        if first_page["total"] == 0:
            return {
                "status": "no_matching_instruments",
                "rotation": page,
                "scan_history": {"recorded": 0, "history_size": scan_coordinator.status()["history_size"]},
                "ranked_setups": [], "errors": [],
            }
        actual_request = UniverseScannerRequest(
            provider=req.provider, exchange=req.exchange,
            instrument_type=req.instrument_type, query=req.query,
            offset=page["offset"], max_symbols=page["limit"],
            start_time=req.start_time, end_time=req.end_time,
            interval=req.interval, segment=req.segment,
            capital=req.capital, risk_percent=req.risk_percent,
            breakout_lookback=req.breakout_lookback, limit=req.limit,
        )
        result = scan_instrument_universe(actual_request)
        retry_enqueue = scan_coordinator.enqueue_retries(key, result.get("errors", []))
        retry_claims = scan_coordinator.claim_due_retries(
            key, limit=min(req.max_symbols, 20), lease_seconds=180
        )
        retry_results = []
        retry_errors = []
        retry_summary = {
            "claimed": len(retry_claims), "resolved": 0,
            "rescheduled": 0, "failed_terminal": 0,
        }
        for retry_item in retry_claims:
            retry_request = UniverseScannerRequest(
                provider=req.provider, exchange=req.exchange,
                instrument_type=req.instrument_type, exact_symbol=retry_item["symbol"],
                offset=0, max_symbols=1, start_time=req.start_time,
                end_time=req.end_time, interval=req.interval, segment=req.segment,
                capital=req.capital, risk_percent=req.risk_percent,
                breakout_lookback=req.breakout_lookback, limit=req.limit,
            )
            try:
                retried = scan_instrument_universe(retry_request)
                if retried.get("all_results") and not retried.get("errors"):
                    retry_results.extend(retried["all_results"])
                    scan_coordinator.finish_retry(retry_item["id"], success=True)
                    retry_summary["resolved"] += 1
                else:
                    item_errors = retried.get("errors", [])
                    retry_errors.extend(item_errors)
                    retryable = any(item.get("retryable") is True for item in item_errors)
                    next_attempt = retry_item["attempts"] + 1
                    terminal = not retryable or next_attempt >= 5
                    delay = min(1800, 60 * (2 ** retry_item["attempts"]))
                    scan_coordinator.finish_retry(
                        retry_item["id"], success=False,
                        retry_delay_seconds=delay, terminal=terminal,
                    )
                    retry_summary["failed_terminal" if terminal else "rescheduled"] += 1
            except Exception as exc:
                next_attempt = retry_item["attempts"] + 1
                terminal = next_attempt >= 5
                delay = min(1800, 60 * (2 ** retry_item["attempts"]))
                scan_coordinator.finish_retry(
                    retry_item["id"], success=False,
                    retry_delay_seconds=delay, terminal=terminal,
                )
                retry_errors.append({
                    "symbol": retry_item["symbol"],
                    "error": f"Retry attempt failed ({type(exc).__name__}).",
                    "error_category": "unexpected_failure",
                    "retryable": not terminal,
                })
                retry_summary["failed_terminal" if terminal else "rescheduled"] += 1
        if retry_results:
            existing_symbols = {item.get("symbol") for item in result.get("all_results", [])}
            result["all_results"].extend(
                item for item in retry_results if item.get("symbol") not in existing_symbols
            )
            result["valid"] = len(result["all_results"])
            result["ranked_setups"] = rank_stock_setups(
                result["all_results"], limit=req.limit
            )
        if retry_errors:
            result.setdefault("errors", []).extend(retry_errors)
        result["retry_queue"] = {
            "newly_queued": retry_enqueue["queued"],
            "processing": retry_summary,
            "status": scan_coordinator.retry_queue_status(key),
            "max_attempts": 5,
            "backoff_seconds": "60, 120, 240, 480, then terminal",
        }
        observed_total = result.get("universe", {}).get("total")
        universe_changed = observed_total != first_page["total"]
        # Recompute after retry processing; a retry may have failed transiently
        # even when the original page contained no retryable errors.
        retryable_error_count = sum(
            1 for item in result.get("errors", [])
            if item.get("retryable") is True
        )
        result["retryable_error_count"] = retryable_error_count
        result["permanent_error_count"] = sum(
            1 for item in result.get("errors", [])
            if item.get("retryable") is False
        )
        history = scan_coordinator.record(
            key, result.get("all_results", []), result.get("errors", [])
        )
        alert_summary = scan_alert_store.record_scan_results(
            req.provider, result.get("all_results", [])
        )
        notification_summary = notification_delivery_store.enqueue(
            alert_summary.get("created_alerts", [])
        )
        private_notification_summary = private_notification_store.enqueue_alerts(
            alert_summary.get("created_alerts", [])
        )
        cursor_advanced = False
        if not universe_changed and retryable_error_count == 0:
            cursor_advanced = scan_coordinator.commit_page(
                key, page["offset"], page["next_offset"],
                expected_cursor=page["expected_cursor"],
            )
        result["rotation"] = {
            **page, "total_instruments": first_page["total"],
            "observed_total_instruments": observed_total,
            "batch_size": page["limit"], "automatically_selected": True,
            "cursor_advanced": cursor_advanced,
            "universe_changed_during_scan": universe_changed,
            "retryable_error_count": retryable_error_count,
            "cursor_note": (
                "Instrument universe changed during the scan; cursor was not advanced. Retry against the refreshed total."
                if universe_changed else
                "Temporary or unexpected failures remain; cursor was not advanced so this page can be retried."
                if retryable_error_count else
                "Page completed and cursor advanced."
                if cursor_advanced else
                "Cursor was changed by another scan; this page was not committed."
            ),
        }
        result["scan_history"] = history
        alert_summary.pop("created_alerts", None)
        result["scan_alerts"] = alert_summary
        result["notification_outbox"] = notification_summary
        result["private_notification_outbox"] = private_notification_summary
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/scanner/retry-queue/status")
def scanner_retry_queue_status():
    """Expose aggregate retry-queue health only; no symbols or error messages."""
    return {
        "status": "ok",
        "read_only": True,
        "storage": scan_coordinator.status()["persistence"],
        "queue": scan_coordinator.retry_queue_status(),
        "note": "Expired claims can be reclaimed on a later rotating scan. SQLite durability depends on the host's persistent-storage configuration.",
    }


@app.get("/scanner/history")
def get_scanner_history(limit: int = 100, provider: Literal["groww", "fyers"] | None = None):
    """Read recent historical scan records; these are not live prices."""
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 500")
    key_prefix = f"{provider.lower()}|" if provider else None
    records = scan_coordinator.history(limit=500)
    if key_prefix:
        records = [item for item in records if item["scan_key"].startswith(key_prefix)]
    return {"records": records[:limit], "status": scan_coordinator.status()}


def require_firebase_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(firebase_bearer),
) -> str:
    return verify_firebase_bearer(credentials)


@app.post("/devices/register")
def register_notification_device(
    req: DeviceRegistrationRequest,
    user_id: str = Depends(require_firebase_user),
):
    """Register or rotate an Android FCM token for the authenticated Firebase user."""
    try:
        return device_token_registry.register(
            user_id=user_id, device_id=req.device_id,
            platform=req.platform, token=req.fcm_token,
        )
    except DeviceRegistryConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/devices")
def list_notification_devices(user_id: str = Depends(require_firebase_user)):
    """List only the authenticated user's device metadata; never returns FCM tokens."""
    return {"devices": device_token_registry.list_devices(user_id)}


@app.delete("/devices/{device_id}")
def remove_notification_device(
    device_id: str,
    user_id: str = Depends(require_firebase_user),
):
    """Remove a device only from the authenticated user's registry."""
    if not device_token_registry.remove(user_id, device_id):
        raise HTTPException(status_code=404, detail="Device not found.")
    return {"device_id": device_id, "removed": True}


@app.get("/notifications/private/preferences")
def get_private_notification_preferences(user_id: str = Depends(require_firebase_user)):
    """Return only the authenticated user's private alert preferences."""
    return private_notification_store.preferences(user_id)


@app.put("/notifications/private/preferences")
def update_private_notification_preferences(
    req: PrivateNotificationPreferencesRequest,
    user_id: str = Depends(require_firebase_user),
):
    """Configure the authenticated user's symbol watchlist and private push threshold."""
    try:
        return private_notification_store.update_preferences(
            user_id=user_id, enabled=req.enabled,
            min_severity=req.min_severity, symbols=req.symbols,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/notifications/private/status")
def get_private_notification_status(user_id: str = Depends(require_firebase_user)):
    """Return private delivery counts for the authenticated user only."""
    return {
        "preferences": private_notification_store.preferences(user_id),
        "outbox_counts": private_notification_store.status(user_id),
        "delivery_mode": "MANUAL_DIRECT_DEVICE",
    }


@app.post("/notifications/private/dispatch")
def dispatch_private_notifications(
    limit: int = 50,
    x_notification_settings_key: str | None = Header(default=None),
):
    """Admin-triggered private delivery; messages are sent to each owner's registered devices."""
    expected_key = os.getenv("NOTIFICATION_SETTINGS_KEY")
    if not expected_key:
        raise HTTPException(status_code=503, detail="Private notification dispatch is locked.")
    if not x_notification_settings_key or not hmac.compare_digest(
        x_notification_settings_key, expected_key
    ):
        raise HTTPException(status_code=401, detail="Invalid notification dispatch authorization.")
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 500")
    dispatcher = PrivateFCMDispatcher(scan_alert_store, device_token_registry)
    rows = private_notification_store.claim_due(limit)
    sent = waiting = not_configured = failed = attempted = 0
    for row in rows:
        attempted += 1
        try:
            result = dispatcher.dispatch(row, private_notification_store)
            state = result["status"]
            if state == "SENT":
                private_notification_store.finish(row["id"], "SENT")
                sent += 1
            elif state == "NOT_CONFIGURED":
                private_notification_store.finish(row["id"], "NOT_CONFIGURED", "NoRegisteredDevices")
                not_configured += 1
            elif row["attempts"] >= 2:
                private_notification_store.finish(row["id"], "FAILED", "DeliveryAttemptsExhausted")
                failed += 1
            else:
                private_notification_store.finish(row["id"], "RETRY_WAIT", "DeviceDeliveryFailure",
                                                   retry_seconds=30 * (2 ** row["attempts"]))
                waiting += 1
        except Exception as exc:
            if row["attempts"] >= 2:
                private_notification_store.finish(row["id"], "FAILED", type(exc).__name__)
                failed += 1
            else:
                private_notification_store.finish(row["id"], "RETRY_WAIT", type(exc).__name__,
                                                   retry_seconds=30 * (2 ** row["attempts"]))
                waiting += 1
    return {
        "attempted": attempted, "sent": sent, "retry_wait": waiting,
        "not_configured": not_configured, "failed": failed,
        "automatic_delivery": False,
        "note": "Manual batch only. Each alert is sent directly to registered devices owned by its subscribed user.",
    }


@app.get("/scanner/notification-status")
def scanner_notification_status():
    """Report notification preferences and outbox state; no delivery is implied."""
    status = notification_delivery_store.status()
    status["preferences"]["available_channels"] = (
        ["push"] if FCMTopicDispatcher.configured() else []
    )
    status["fcm"] = {
        "configured": FCMTopicDispatcher.configured(),
        "mode": "TOPIC_PUSH" if FCMTopicDispatcher.configured() else "DISABLED",
    }
    return status


@app.post("/scanner/notifications/dispatch")
def dispatch_scanner_notifications(
    limit: int = 50,
    x_notification_settings_key: str | None = Header(default=None),
):
    """Manually dispatch due outbox records; no scheduler invokes this endpoint."""
    expected_key = os.getenv("NOTIFICATION_SETTINGS_KEY")
    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Notification dispatch is locked until NOTIFICATION_SETTINGS_KEY is configured.",
        )
    if not x_notification_settings_key or not hmac.compare_digest(
        x_notification_settings_key, expected_key
    ):
        raise HTTPException(status_code=401, detail="Invalid notification dispatch authorization.")
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 500")
    dispatchers = {}
    if FCMTopicDispatcher.configured():
        dispatchers["push"] = FCMTopicDispatcher(scan_alert_store)
    return {
        "delivery": notification_delivery_store.dispatch_due(
            dispatchers=dispatchers, limit=limit
        ),
        "automatic_delivery": False,
        "fcm_configured": FCMTopicDispatcher.configured(),
        "note": "Only this manually requested batch is processed; no background notification worker is enabled.",
    }


@app.put("/scanner/notification-preferences")
def update_scanner_notification_preferences(
    req: NotificationPreferencesRequest,
    x_notification_settings_key: str | None = Header(default=None),
):
    """Update this deployment's global alert preferences using a private server key."""
    expected_key = os.getenv("NOTIFICATION_SETTINGS_KEY")
    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Notification preferences are locked until NOTIFICATION_SETTINGS_KEY is configured.",
        )
    if not x_notification_settings_key or not hmac.compare_digest(
        x_notification_settings_key, expected_key
    ):
        raise HTTPException(status_code=401, detail="Invalid notification settings authorization.")
    try:
        return notification_delivery_store.update_preferences(
            enabled=req.enabled, min_severity=req.min_severity,
            channels=req.channels,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/scanner/alerts")
def get_scan_alerts(
    limit: int = 100,
    provider: Literal["groww", "fyers"] | None = None,
    severity: Literal["MEDIUM", "HIGH"] | None = None,
):
    """Return persistent deduplicated technical scan alerts requiring manual review."""
    try:
        return {
            "alerts": scan_alert_store.list_alerts(
                limit=limit, provider=provider, severity=severity
            ),
            "notification_delivery": "NOT_CONFIGURED",
            "note": "These alerts are based on historical scan candles, require manual confirmation, and are not live trade instructions.",
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/scanner/rotation/status")
def scanner_rotation_status():
    """Expose in-process rotation cursors and scan-history capacity."""
    return scan_coordinator.status()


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
    master: Literal["NSE_CM", "NSE_FO", "NSE_CD", "NSE_COM", "BSE_CM", "BSE_FO", "MCX_COM"] | None = None,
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
            # Refresh one FYERS master per request to avoid loading all seven
            # large reference files into the 512 MiB Render instance at once.
            instrument_master.refresh_fyers([master] if master else ["NSE_CM"])
        return instrument_master.status()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Instrument-master refresh failed: {type(exc).__name__}") from exc


@app.post("/instruments/refresh/bse-cm")
def refresh_bse_cm_instrument_master(
    user_id: str = Depends(require_firebase_user),
):
    """Refresh only the FYERS BSE cash master for the allowlisted Firebase administrator."""
    expected_admin_uid = os.getenv("INSTRUMENT_MASTER_ADMIN_UID", "").strip()
    if not expected_admin_uid:
        raise HTTPException(
            status_code=503,
            detail="BSE instrument refresh is locked until INSTRUMENT_MASTER_ADMIN_UID is configured.",
        )
    if not hmac.compare_digest(user_id, expected_admin_uid):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    try:
        # Keep this operation limited to one master to respect the Render memory limit.
        instrument_master.refresh_fyers(["BSE_CM"])
        return instrument_master.status()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"BSE cash instrument-master refresh failed: {type(exc).__name__}",
        ) from exc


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


@app.post("/market-data/fyers/option-chain")
def fyers_option_chain(req: FyersOptionChainRequest):
    """Read-only FYERS option chain, including available expiries and optional Greeks."""
    try:
        from fyers_client import FyersClient
        payload = FyersClient().get_option_chain(
            symbol=req.symbol,
            strikecount=req.strikecount,
            timestamp=req.timestamp,
            greeks=req.greeks,
        )
        return {
            "provider": "fyers",
            "data_type": "OPTION_CHAIN_SNAPSHOT",
            "received_at": datetime.now().astimezone().isoformat(),
            "freshness": "UNKNOWN",
            "note": "REST snapshot receipt time is not a verified last-trade timestamp.",
            "payload": payload,
        }
    except FyersAPIError as exc:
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
