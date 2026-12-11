"""Read-only API for the Indian index research workbench.

Groww market-data GET requests are allowlisted in groww_client.py. No broker
order placement, modification, cancellation or position-management routes exist.
"""
import os
import secrets
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from analysis import (
    classify_india_market_session,
    compute_session_levels,
    detect_bos,
    detect_bullish_or_bearish_engulfing,
    detect_choch,
    detect_fvg,
    detect_ltf_entry,
    detect_order_block,
    detect_sweep,
    detect_trend_bias,
    score_confluence,
    tag_sessions_local,
    validate_candles,
    validate_derivative_contract,
    classify_market_regime,
)
from charts import generate_smc_chart
from groww_instruments import download_groww_instrument_master, parse_groww_instrument_csv, select_groww_contract
from groww_client import GrowwApiError, get_groww_client
from groww_data import normalize_groww_historical_payload
from groww_options import normalize_groww_option_chain, reconcile_option_chain_with_instrument_master, reconcile_option_chain_with_instruments
from risk_engine import preview_long_trade
from backtest_engine import run_donchian_backtest, run_donchian_walk_forward
from strategy_selector import select_strategy_shortlist
from strategy_library import list_research_playbooks
from strategy_backtests import run_rsi_bollinger_mean_reversion, run_moving_average_pullback
from research_comparison import compare_backtest_results
from candle_store import store_candles, read_candle_dataset
from dataset_quality import inspect_candle_dataset
from portfolio_risk import check_portfolio_limits
from journal_ledger import build_portfolio_snapshot, build_portfolio_snapshot_from_events
from journal_store import add_journal_record, list_journal_records
from journal_events import append_trade_event, list_trade_events, reconstruct_trades

app = FastAPI(
    title="Indian Index Trading Research Assistant",
    version="0.2.0",
    description=(
        "Read-only research and analysis API. It does not place, modify, "
        "or cancel broker orders."
    ),
)

TIMEFRAMES = ("D1", "H4", "H1", "M15", "M5")
INDICES = ("NIFTY", "BANKNIFTY", "SENSEX")


class Candle(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int = Field(ge=0)


class CandleList(BaseModel):
    candles: List[Candle]


class CandleValidationRequest(CandleList):
    timeframe: Optional[str] = None
    as_of: Optional[str] = None


class DerivativeContractRequest(BaseModel):
    contract: Dict[str, Any]


class GrowwInstrumentCsvRequest(BaseModel):
    csv_text: str = Field(min_length=1)
    as_of: str


class GrowwContractSelectionRequest(GrowwInstrumentCsvRequest):
    underlying: str
    product: str
    expiry: str
    strike: Optional[float] = None
    option_type: Optional[str] = None


class GrowwOptionReconciliationRequest(GrowwInstrumentCsvRequest):
    normalized_chain: Dict[str, Any]
    underlying: str
    expiry: str


class GrowwLtpRequest(BaseModel):
    exchange_symbols: List[str] = Field(min_length=1, max_length=50)
    segment: str = "CASH"


class GrowwQuoteRequest(BaseModel):
    exchange: str
    segment: str
    trading_symbol: str


class GrowwOptionChainRequest(BaseModel):
    exchange: str
    underlying: str
    expiry_date: str


class GrowwHistoricalCandlesRequest(BaseModel):
    exchange: str
    segment: str
    groww_symbol: str
    start_time: str
    end_time: str
    candle_interval: str
    as_of: str


class MultiTimeframeCandles(BaseModel):
    index: str
    candles: Dict[str, List[Candle]]


class DatasetQualityRequest(BaseModel):
    timeframe: str
    candles: List[Dict[str, Any]] = Field(min_length=1, max_length=20000)
    expected_timestamps: Optional[List[str]] = Field(default=None, max_length=20000)


class CandleStoreRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    symbol: str = Field(min_length=1, max_length=128)
    timeframe: str
    candles: List[Dict[str, Any]] = Field(min_length=1, max_length=20000)
    source_timestamp: Optional[str] = None
    source_timestamp_verified: bool = False


class CandleDatasetRequest(BaseModel):
    provider: str
    symbol: str
    timeframe: str
    start_time: str
    end_time: str


class BacktestRequest(BaseModel):
    candles: List[Dict[str, Any]]
    lookback: int = 20
    quantity: int = 1
    point_value: float = 1.0
    fee_bps_per_side: float = 1.0
    slippage_bps_per_side: float = 1.0
    initial_capital: float = 100000.0
    min_oos_trades: int = 30
    min_tested_folds: int = 5
    min_profit_factor: float = 1.2
    max_drawdown_pct: float = 15.0


class MarketRegimeRequest(BaseModel):
    candles: List[Dict[str, Any]] = Field(min_length=6, max_length=20000)
    window: int = 20
    trend_efficiency_min: float = 0.45
    range_efficiency_max: float = 0.25
    trend_slope_atr_min: float = 0.35
    range_slope_atr_max: float = 0.20


class WalkForwardBacktestRequest(BaseModel):
    candles: List[Dict[str, Any]] = Field(min_length=3, max_length=20000)
    lookback_candidates: List[int] = Field(default_factory=lambda: [5, 10, 20], min_length=1, max_length=20)
    train_size: int = 100
    test_size: int = 30
    step_size: int = 30
    min_training_trades: int = 3
    quantity: int = 1
    point_value: float = 1.0
    fee_bps_per_side: float = 1.0
    slippage_bps_per_side: float = 1.0
    initial_capital: float = 100000.0


class ResearchComparisonRequest(BaseModel):
    results: List[Dict[str, Any]] = Field(min_length=2, max_length=20)


class MovingAverageBacktestRequest(BaseModel):
    candles: List[Dict[str, Any]] = Field(min_length=35, max_length=20000)
    fast_period: int = 10
    slow_period: int = 30
    quantity: int = 1
    point_value: float = 1.0
    fee_bps_per_side: float = 1.0
    slippage_bps_per_side: float = 1.0
    initial_capital: float = 100000.0
    stop_pct: float = 0.01
    max_holding_bars: int = 20


class RsiBollingerBacktestRequest(BaseModel):
    candles: List[Dict[str, Any]] = Field(min_length=25, max_length=20000)
    rsi_period: int = 14
    band_period: int = 20
    band_std: float = 2.0
    oversold: float = 30.0
    overbought: float = 70.0
    quantity: int = 1
    point_value: float = 1.0
    fee_bps_per_side: float = 1.0
    slippage_bps_per_side: float = 1.0
    initial_capital: float = 100000.0
    max_holding_bars: int = 20
    stop_pct: float = 0.01


class StrategyShortlistRequest(BaseModel):
    regime: str
    direction: str = "NEUTRAL"
    candidates: List[Dict[str, Any]] = Field(default_factory=list, max_length=100)


class RiskPreviewRequest(BaseModel):
    direction: str = "LONG"
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    target1: Optional[float] = None
    target2: Optional[float] = None
    lot_size: Optional[int] = None
    tick_size: Optional[float] = None
    risk_budget_rupees: Optional[float] = None
    estimated_round_trip_cost_per_lot: Optional[float] = None
    data_freshness: str = "UNVERIFIED"
    contract_verified: bool = False


class JournalRecordRequest(BaseModel):
    client_trade_id: str = Field(min_length=1, max_length=128)
    payload: Dict[str, Any]


class StoredPortfolioRiskRequest(BaseModel):
    as_of_date: str
    max_daily_loss_rupees: float
    max_weekly_loss_rupees: float
    max_open_risk_rupees: float
    proposed_trade_risk_rupees: float
    max_trades_per_day: int = 3
    max_consecutive_losses: int = 3


class JournalEventRequest(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: str
    payload: Dict[str, Any]


class JournalSnapshotRequest(BaseModel):
    as_of_date: str
    closed_trades: List[Dict[str, Any]]
    open_positions: List[Dict[str, Any]]


class PortfolioRiskRequest(BaseModel):
    max_daily_loss_rupees: Optional[float] = None
    max_weekly_loss_rupees: Optional[float] = None
    max_open_risk_rupees: Optional[float] = None
    proposed_trade_risk_rupees: Optional[float] = None
    realized_daily_pnl_rupees: Optional[float] = None
    realized_weekly_pnl_rupees: Optional[float] = None
    current_open_risk_rupees: Optional[float] = None
    max_trades_per_day: Optional[int] = None
    trades_taken_today: Optional[int] = None
    max_consecutive_losses: Optional[int] = None
    consecutive_losses: Optional[int] = None


class JournalEntry(BaseModel):
    title: str
    symbol: str
    session: str = ""
    htf_bias: str = ""
    entry_type: str = ""
    entry_price: float
    stop_loss: float
    target_price: float
    order_type: str = "MANUAL"
    note: str = ""
    checklist: str = ""
    news_events: str = ""
    chart_url: str = ""
    status: str = "Planned"


def provider_status() -> dict:
    return get_groww_client().status()


@app.get("/")
def root():
    return {
        "service": "Indian Index Trading Research Assistant",
        "api_status": "ok",
        "market_data": provider_status(),
        "trading_mode": "manual_execution_only",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "market_data": provider_status(),
        "order_execution_enabled": False,
    }


@app.get("/market-data/status")
def market_data_status():
    return provider_status()


@app.post("/groww/market-data/ltp")
async def groww_ltp(data: GrowwLtpRequest):
    try:
        return {"provider": "Groww", "mode": "read_only", "payload": get_groww_client().get_ltp(data.exchange_symbols, data.segment)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/quote")
async def groww_quote(data: GrowwQuoteRequest):
    try:
        return {"provider": "Groww", "mode": "read_only", "payload": get_groww_client().get_quote(data.exchange, data.segment, data.trading_symbol)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/option-chain")
async def groww_option_chain(data: GrowwOptionChainRequest):
    try:
        return {"provider": "Groww", "mode": "read_only", "payload": get_groww_client().get_option_chain(data.exchange, data.underlying, data.expiry_date)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/option-chain/validated")
async def groww_option_chain_validated(data: GrowwOptionChainRequest):
    try:
        payload = get_groww_client().get_option_chain(data.exchange, data.underlying, data.expiry_date)
        return {"provider": "Groww", "mode": "read_only", **normalize_groww_option_chain(payload)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/option-chain/snapshot")
async def groww_option_chain_snapshot(data: GrowwOptionChainRequest):
    """Fetch option chain and public instrument master as one read-only snapshot."""
    try:
        payload = get_groww_client().get_option_chain(data.exchange, data.underlying, data.expiry_date)
        chain = normalize_groww_option_chain(payload)
        master = download_groww_instrument_master()
        if not master.get("valid"):
            return {
                "status": "BLOCKED",
                "underlying": data.underlying,
                "expiry": data.expiry_date,
                "option_chain": chain,
                "instrument_master": {
                    "valid": False,
                    "errors": master.get("errors", []),
                    "retrieved_at": master.get("retrieved_at"),
                },
                "reconciliation": None,
                "freshness": "UNVERIFIED",
                "trade_decision_allowed": False,
                "reason": "Instrument-master refresh failed; contract reconciliation cannot be completed.",
            }
        reconciliation = reconcile_option_chain_with_instruments(
            chain, master.get("instruments", []), data.underlying, data.expiry_date
        )
        ready_for_research = bool(chain.get("valid") and reconciliation.get("valid"))
        return {
            "status": "RESEARCH_DATA_AVAILABLE" if ready_for_research else "BLOCKED",
            "provider": "Groww",
            "mode": "read_only",
            "underlying": data.underlying,
            "expiry": data.expiry_date,
            "captured_at": chain.get("captured_at"),
            "option_chain": chain,
            "instrument_master": {
                "valid": master.get("valid"),
                "count": master.get("count"),
                "retrieved_at": master.get("retrieved_at"),
                "content_sha256": master.get("content_sha256"),
                "effective_date_verified": master.get("effective_date_verified", False),
            },
            "reconciliation": reconciliation,
            "freshness": {
                "option_quotes": "UNVERIFIED",
                "instrument_master_effective_date": "UNVERIFIED",
            },
            "trade_decision_allowed": False,
            "reason": "Combined data snapshot is for research only. Quote timestamps and instrument-master effective date are not verified.",
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/historical-candles")
async def groww_historical_candles(data: GrowwHistoricalCandlesRequest):
    try:
        return {"provider": "Groww", "mode": "read_only", "payload": get_groww_client().get_historical_candles(
            data.exchange, data.segment, data.groww_symbol, data.start_time, data.end_time, data.candle_interval
        )}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/groww/market-data/historical-candles/validated")
async def groww_historical_candles_validated(data: GrowwHistoricalCandlesRequest):
    try:
        payload = get_groww_client().get_historical_candles(
            data.exchange, data.segment, data.groww_symbol,
            data.start_time, data.end_time, data.candle_interval
        )
        result = normalize_groww_historical_payload(payload, data.candle_interval, data.as_of)
        return {"provider": "Groww", "mode": "read_only", **result}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GrowwApiError as exc:
        code = 503 if "not configured" in str(exc) else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.post("/tag-sessions")
async def tag_sessions(data: CandleList):
    try:
        return [
            {**candle.dict(), "session": classify_india_market_session(candle.time)}
            for candle in data.candles
        ]
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/validate-candles")
async def validate_candle_data(data: CandleValidationRequest):
    result = validate_candles(
        [candle.dict() for candle in data.candles],
        timeframe=data.timeframe,
        as_of=data.as_of,
    )
    return result


@app.post("/validate-contract")
async def validate_contract(data: DerivativeContractRequest):
    return validate_derivative_contract(data.contract)


@app.get("/instruments/groww-master/refresh")
async def refresh_groww_instrument_master():
    """Download and validate Groww public instrument metadata; never authorizes trading."""
    result = download_groww_instrument_master()
    if not result.get("valid"):
        raise HTTPException(status_code=502, detail=result)
    return result


@app.post("/instruments/parse-groww-csv")
async def parse_groww_instruments(data: GrowwInstrumentCsvRequest):
    return parse_groww_instrument_csv(data.csv_text, data.as_of)


@app.post("/instruments/select-groww-contract")
async def select_groww_derivative_contract(data: GrowwContractSelectionRequest):
    return select_groww_contract(
        data.csv_text, data.as_of, data.underlying, data.product,
        data.expiry, data.strike, data.option_type
    )


@app.post("/instruments/reconcile-groww-option-chain")
async def reconcile_groww_option_chain(data: GrowwOptionReconciliationRequest):
    return reconcile_option_chain_with_instrument_master(
        data.normalized_chain, data.csv_text, data.as_of,
        data.underlying, data.expiry
    )


@app.post("/session-levels")
async def session_levels(data: CandleList):
    session_groups = defaultdict(list)
    for candle in data.candles:
        session_groups[classify_india_market_session(candle.time)].append(candle)

    return {
        session: {
            "high": max(c.high for c in candles),
            "low": min(c.low for c in candles),
        }
        for session, candles in session_groups.items()
    }


@app.post("/analyze-candles")
async def analyze_candles(payload: MultiTimeframeCandles):
    """Analyze user/provider-supplied candles; does not create a trade signal."""
    index = payload.index.upper().replace(" ", "")
    if index not in INDICES:
        raise HTTPException(
            status_code=422,
            detail=f"index must be one of: {', '.join(INDICES)}",
        )

    missing = [tf for tf in TIMEFRAMES if tf not in payload.candles]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing timeframe candle sets: {', '.join(missing)}",
        )

    candles = {
        tf: [c.dict() for c in payload.candles[tf]]
        for tf in TIMEFRAMES
    }
    validation = {
        tf: validate_candles(items, timeframe=tf)
        for tf, items in candles.items()
    }
    invalid_timeframes = [tf for tf, result in validation.items() if not result["valid"]]
    if invalid_timeframes:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Candle data failed structural validation.",
                "timeframes": invalid_timeframes,
                "validation": validation,
            },
        )
    too_short = [tf for tf in TIMEFRAMES if len(candles[tf]) < 3]
    if too_short:
        raise HTTPException(
            status_code=422,
            detail=f"At least 3 candles are required for: {', '.join(too_short)}",
        )

    daily = candles["D1"]
    tagged_m15 = tag_sessions_local(candles["M15"])
    pdh = daily[-2]["high"]
    pdl = daily[-2]["low"]
    session_levels_data = compute_session_levels(tagged_m15)
    htf_bias = detect_trend_bias(daily)

    h4_ob = detect_order_block(candles["H4"], lookback=200, macro_threshold=100)
    h1_ob = detect_order_block(candles["H1"], lookback=200, macro_threshold=100)
    h4_bos = detect_bos(candles["H4"], macro_threshold=100)
    h1_bos = detect_bos(candles["H1"], macro_threshold=100)
    mtf_zones = {
        "H4_Macro_OB": h4_ob.get("macro") if h4_ob else None,
        "H4_Minor_OB": h4_ob.get("minor") if h4_ob else None,
        "H1_Macro_OB": h1_ob.get("macro") if h1_ob else None,
        "H1_Minor_OB": h1_ob.get("minor") if h1_ob else None,
        "H4_BOS": h4_bos,
        "H1_BOS": h1_bos,
        "H4_FVG": detect_fvg(candles["H4"]),
        "H1_FVG": detect_fvg(candles["H1"]),
    }

    ltf_entry = detect_ltf_entry(
        tagged_m15, candles["M5"], pdh, pdl, session_levels_data
    )
    raw_candle = detect_bullish_or_bearish_engulfing(candles["M5"])
    candle_result = {"type": raw_candle} if isinstance(raw_candle, str) else raw_candle

    m15_ob = detect_order_block(candles["M15"], lookback=200, macro_threshold=100)
    m15_bos = detect_bos(candles["M15"], macro_threshold=100)
    m5_choch = detect_choch(candles["M5"], macro_threshold=100)
    checklist = {
        "CHOCH": {
            "macro": m5_choch.get("macro") if m5_choch else None,
            "minor": m5_choch.get("minor") if m5_choch else None,
        },
        "BOS": {
            "macro": m15_bos.get("macro") if m15_bos else None,
            "minor": m15_bos.get("minor") if m15_bos else None,
        },
        "OB": {
            "macro": m15_ob.get("macro") if m15_ob else None,
            "minor": m15_ob.get("minor") if m15_ob else None,
        },
        "FVG": detect_fvg(candles["M15"]),
        "Sweep": detect_sweep(tagged_m15, pdh, pdl, session_levels_data),
        "Candle": candle_result,
    }
    confluence = score_confluence(htf_bias, checklist, ltf_entry)

    return {
        "index": index,
        "data_source": "user_supplied_candles",
        "live_data_verified": False,
        "candle_validation": validation,
        "HTF_Bias": htf_bias,
        "MTF_Zones": mtf_zones,
        "LTF_Entry": ltf_entry,
        "Previous_Day_High": pdh,
        "Previous_Day_Low": pdl,
        "Session_Levels": session_levels_data,
        "Checklist": checklist,
        "Confluence": confluence,
        "trade_status": "RESEARCH_ONLY_NOT_READY",
        "News": None,
        "limitations": [
            "Candles are supplied by the caller; no live market feed is connected.",
            "Session labels use India Standard Time clock buckets; they do not confirm exchange holidays or special sessions.",
            "SMC rules originated in a forex prototype and have not been validated for Indian index derivatives.",
            "No option-chain, contract, lot-size, spread, cost or slippage validation is performed.",
        ],
        "warning": (
            "This is technical research output only, not a validated trade "
            "recommendation. Verify timestamps, instrument, costs and risk "
            "independently. No broker execution is available."
        ),
    }


@app.post("/research/backtest/compare")
async def compare_research_backtests(data: ResearchComparisonRequest):
    """Compare results only when dataset and execution assumptions match."""
    try:
        return compare_backtest_results(data.results)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/backtest/moving-average-pullback")
async def research_moving_average_pullback(data: MovingAverageBacktestRequest):
    """Run a caller-data moving-average pullback research backtest only."""
    try:
        return run_moving_average_pullback(**data.dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/backtest/rsi-bollinger")
async def research_rsi_bollinger_backtest(data: RsiBollingerBacktestRequest):
    """Run a caller-data, cost-aware RSI/Bollinger research backtest only."""
    try:
        return run_rsi_bollinger_mean_reversion(**data.dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/research/playbooks")
async def get_research_playbooks():
    """List source-traceable research hypotheses; none are live approved."""
    return list_research_playbooks()


@app.post("/research/strategy-shortlist")
async def research_strategy_shortlist(data: StrategyShortlistRequest):
    """Filter caller-supplied playbooks by regime; never emits trade authorization."""
    try:
        return select_strategy_shortlist(data.regime, data.direction, data.candidates)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/market-regime")
async def research_market_regime(data: MarketRegimeRequest):
    """Classify supplied completed candles; descriptive research only."""
    try:
        return classify_market_regime(**data.dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/backtest/donchian/walk-forward")
async def donchian_walk_forward_backtest(data: WalkForwardBacktestRequest):
    """Tune Donchian lookback on chronological training folds and test later data only."""
    try:
        return run_donchian_walk_forward(**data.dict())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/datasets/validate")
async def validate_research_dataset(data: DatasetQualityRequest):
    """Run conservative quality diagnostics; missing bars require explicit expected timestamps."""
    try:
        return inspect_candle_dataset(data.candles, data.timeframe, data.expected_timestamps)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/datasets/candles")
async def create_research_candle_dataset(data: CandleStoreRequest, authorization: Optional[str] = Header(default=None)):
    """Persist validated OHLCV candles; source provenance remains explicit."""
    require_journal_token(authorization)
    try:
        return store_candles(
            os.getenv("RESEARCH_DB_PATH", "./data/research.sqlite3"),
            data.provider, data.symbol, data.timeframe, data.candles,
            source_timestamp=data.source_timestamp,
            source_timestamp_verified=data.source_timestamp_verified,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409 if "Conflicting candle" in str(exc) else 422, detail=str(exc)) from exc


@app.post("/research/datasets/candles/read")
async def get_research_candle_dataset(data: CandleDatasetRequest, authorization: Optional[str] = Header(default=None)):
    """Read a bounded chronological candle dataset with hash verification."""
    require_journal_token(authorization)
    try:
        return read_candle_dataset(
            os.getenv("RESEARCH_DB_PATH", "./data/research.sqlite3"),
            data.provider, data.symbol, data.timeframe, data.start_time, data.end_time,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/research/backtest/donchian")
async def research_donchian_backtest(data: BacktestRequest):
    """Run a caller-supplied, research-only long futures/underlying baseline."""
    if len(data.candles) > 20000:
        raise HTTPException(status_code=413, detail="A maximum of 20,000 candles is allowed per request.")
    try:
        return run_donchian_backtest(
            data.candles,
            lookback=data.lookback,
            quantity=data.quantity,
            point_value=data.point_value,
            fee_bps_per_side=data.fee_bps_per_side,
            slippage_bps_per_side=data.slippage_bps_per_side,
            initial_capital=data.initial_capital,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/risk/preview")
async def risk_preview(data: RiskPreviewRequest):
    """Calculate a conservative long-only position-size preview; never a signal."""
    return preview_long_trade(data.dict())


def require_journal_token(authorization: Optional[str]):
    configured = os.getenv("JOURNAL_API_TOKEN")
    if not configured:
        raise HTTPException(status_code=503, detail="Secure journal storage is not configured.")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A valid journal bearer token is required.")
    supplied = authorization[7:].strip()
    if not supplied or not secrets.compare_digest(supplied, configured):
        raise HTTPException(status_code=401, detail="A valid journal bearer token is required.")


def journal_database_path():
    return os.getenv("JOURNAL_DB_PATH", "./data/trading_journal.sqlite3")


@app.post("/journal/records")
async def create_journal_record(data: JournalRecordRequest, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        return {"status": "stored", **add_journal_record(journal_database_path(), data.client_trade_id, data.payload)}
    except ValueError as exc:
        raise HTTPException(status_code=409 if "already exists" in str(exc) else 422, detail=str(exc)) from exc


@app.get("/journal/records")
async def get_journal_records(limit: int = 100, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        return {"status": "ok", "records": list_journal_records(journal_database_path(), limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/journal/events")
async def create_journal_event(data: JournalEventRequest, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        return {"status": "stored", **append_trade_event(
            journal_database_path(), data.event_id, data.event_type, data.payload
        )}
    except ValueError as exc:
        message = str(exc)
        raise HTTPException(status_code=409 if "already exists" in message else 422, detail=message) from exc


@app.get("/journal/events")
async def get_journal_events(limit: int = 500, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        return {"status": "ok", "events": list_trade_events(journal_database_path(), limit)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/journal/state")
async def get_journal_state(limit: int = 500, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        events = list_trade_events(journal_database_path(), limit)
        return {"status": "RECONSTRUCTED", **reconstruct_trades(events)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/journal/portfolio-snapshot/stored")
async def stored_journal_portfolio_snapshot(as_of_date: str, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        events = list_trade_events(journal_database_path(), 1000)
        return build_portfolio_snapshot_from_events(events, as_of_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/risk/portfolio-check/stored")
async def stored_portfolio_risk_check(data: StoredPortfolioRiskRequest, authorization: Optional[str] = Header(default=None)):
    require_journal_token(authorization)
    try:
        events = list_trade_events(journal_database_path(), 1000)
        snapshot = build_portfolio_snapshot_from_events(events, data.as_of_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if snapshot.get("status") != "SNAPSHOT_CALCULATED":
        return {"status": "BLOCKED", "errors": snapshot.get("errors", ["Stored journal snapshot could not be calculated."]),
                "trade_allowed": False, "trade_decision_allowed": False,
                "source_status": snapshot.get("source_status", "USER_REPORTED_UNVERIFIED")}
    risk_input = data.dict()
    risk_input.update({
        "realized_daily_pnl_rupees": snapshot["realized_daily_pnl_rupees"],
        "realized_weekly_pnl_rupees": snapshot["realized_weekly_pnl_rupees"],
        "current_open_risk_rupees": snapshot["current_open_risk_rupees"],
        "trades_taken_today": snapshot["trades_taken_today"],
        "consecutive_losses": snapshot["consecutive_losses"],
    })
    result = check_portfolio_limits(risk_input)
    result["source_status"] = snapshot["source_status"]
    result["journal_snapshot"] = snapshot
    result["trade_allowed"] = False
    result["trade_decision_allowed"] = False
    result["note"] = "Risk limits use user-reported journal events, not broker-verified positions or P&L. Guardrail preview only; never trade authorization."
    return result


@app.post("/journal/portfolio-snapshot")
async def journal_portfolio_snapshot(data: JournalSnapshotRequest):
    """Derive a risk snapshot from caller-supplied journal rows; no persistence."""
    return build_portfolio_snapshot(data.dict())


@app.post("/risk/portfolio-check")
async def portfolio_risk_check(data: PortfolioRiskRequest):
    """Check supplied portfolio snapshot against user-defined risk limits."""
    return check_portfolio_limits(data.dict())


@app.post("/journal-entry")
async def journal_entry(entry: JournalEntry):
    notion_secret = os.getenv("NOTION_SECRET")
    notion_db_id = os.getenv("NOTION_DB_ID")
    if not notion_secret or not notion_db_id:
        raise HTTPException(
            status_code=503,
            detail="Journal integration is not configured.",
        )

    try:
        from notion_client import Client

        notion = Client(auth=notion_secret)
        properties = {
            "Title": {"title": [{"text": {"content": entry.title}}]},
            "Date": {"date": {"start": datetime.utcnow().isoformat()}},
            "Symbol": {"rich_text": [{"text": {"content": entry.symbol}}]},
            "Session": {"rich_text": [{"text": {"content": entry.session}}]},
            "HTF Bias": {"rich_text": [{"text": {"content": entry.htf_bias}}]},
            "Entry Type": {"rich_text": [{"text": {"content": entry.entry_type}}]},
            "Entry Price": {"number": entry.entry_price},
            "Stop Loss": {"number": entry.stop_loss},
            "Target Price": {"number": entry.target_price},
            "Order Type": {"rich_text": [{"text": {"content": entry.order_type}}]},
            "Status": {"rich_text": [{"text": {"content": entry.status}}]},
            "Note": {"rich_text": [{"text": {"content": entry.note}}]},
            "Checklist": {"rich_text": [{"text": {"content": entry.checklist}}]},
            "News & Events": {"rich_text": [{"text": {"content": entry.news_events}}]},
        }
        if entry.chart_url:
            properties["Files & media"] = {
                "files": [{
                    "name": "Chart",
                    "external": {"url": entry.chart_url},
                }]
            }
        notion.pages.create(parent={"database_id": notion_db_id}, properties=properties)
        return {"status": "success"}
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Journal provider request failed.") from exc


@app.post("/chart")
async def chart(
    data: CandleList,
    title: str = "Indian Index SMC Research Chart",
):
    candles = [c.dict() for c in data.candles]
    if len(candles) < 3:
        raise HTTPException(status_code=422, detail="At least 3 candles are required.")
    highlights = {
        "order_block": detect_order_block(candles),
        "fvg": detect_fvg(candles),
        "choch": detect_choch(candles),
    }
    image_bytes = generate_smc_chart(candles, title=title, highlights=highlights)
    return Response(content=image_bytes, media_type="image/png")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8000)


