# Indian Index Trading Research Assistant

A mobile-first research and decision-support workbench for NIFTY 50, BANK NIFTY and SENSEX futures and options.

## Safety status

- Manual execution only. The application must never place, modify or cancel broker orders.
- All legacy cTrader client code, cTrader startup hooks and cTrader-specific API routes have been removed from this development branch.
- No broker order, position-management or pending-order endpoints are exposed.
- This repository is a work in progress. It is **not ready for live trading**.
- Groww is the selected market-data provider, but its adapter is not configured and no live market data is connected.
- Do not enter broker passwords, OTPs, access tokens or API secrets in ChatGPT messages or commit them to Git.

## Product direction

See:
- [Product requirements](docs/product_requirements_workbench.md)
- [Quant research blueprint](docs/quant_research_blueprint.md)

The target product combines transparent, testable strategy playbooks (including SMC, trend, momentum, breakout, VWAP and validated mean reversion), Indian index derivatives research, explicit READY / WAIT / NO TRADE decisions, full trade plans, risk controls, backtesting, paper trading and a trade journal.

## Current implementation status

- The API is broker-neutral and reports Groww market data as not configured.
- SMC research can be run on explicitly supplied multi-timeframe candles through `POST /analyze-candles`.
- This endpoint is research-only. Its output is not a validated trade recommendation and does not establish live-data freshness.
- India Standard Time normalization and preliminary NSE intraday clock buckets (pre-open, opening, morning, midday, afternoon and closed) are implemented and tested.
- OHLCV validation checks timestamp format, duplicate/out-of-order candles, finite numeric fields, OHLC consistency and optional timeframe-based freshness. `/analyze-candles` rejects structurally invalid candles.
- `/validate-contract` checks supplied NIFTY, BANKNIFTY and SENSEX futures/options metadata, including product type, CE/PE, strike, expiry format, symbol/token, lot size and tick size. It never invents lot sizes; current values must come from a verified instrument master.
- The `/session-levels` endpoint now uses India-local session labels; a legacy undefined helper reference was removed.
- Missing intraday bars are not yet inferred because a verified exchange calendar and provider candle semantics are not connected. An official holiday/special-session calendar, strategy validation, mobile dashboard and deployment are still pending. The Groww read-only adapter, option-chain snapshot, contract reconciliation and preview-only risk calculator are now implemented in the development branch.
- Existing SMC calculations originated in a forex prototype and require Indian-index-specific review and testing before they can support decisions.

## Development principles

1. No trade recommendation from stale, missing or unverified data.
2. No forced trade quota. NO TRADE is a valid outcome.
3. A confluence score is not a win probability.
4. Position sizing stays disabled until risk budget, lot size, contract details and costs are verified.
5. No automated broker execution, including order placement, modification or cancellation.
6. Strategy ideas from books and public sources must be converted into explicit rules and independently tested. Do not copy copyrighted books or claim undocumented methods.
7. Do not deploy or incur paid costs without explicit approval.

## Local development

Install dependencies from `requirements.txt`, then run:

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

The health endpoint is `/health`; provider status is `/market-data/status`. The optional Notion journal requires `NOTION_SECRET` and `NOTION_DB_ID` to be configured outside source control.

## License

MIT. See [LICENSE](LICENSE).


## Groww read-only adapter foundation

The server now contains an allowlisted Groww client for LTP, single-instrument quote, option chain and historical candles. It uses only HTTP GET requests to documented market-data endpoints; there are no order, portfolio, position, margin or account mutation methods. The access token is read from `GROWW_ACCESS_TOKEN` and must be configured through a deployment secret manager, never committed to Git. A configured token is not treated as proof of connectivity; only a successful market-data response can establish that. Groww tokens expire daily at 6:00 AM IST, and automatic renewal is not implemented.

The API endpoints are under `/groww/market-data/`. They are not yet connected to a deployed service, and no live-data request has been authenticated or verified. Historical candles and option-chain results still require freshness, completeness, exchange-calendar and contract validation before use in research.


### Validated historical candle path

The `/groww/market-data/historical-candles/validated` endpoint fetches Groww historical candle data and normalizes the documented row format (timestamp, OHLC, volume, and optional open interest). It checks numeric validity, OHLC consistency, duplicate/out-of-order timestamps and age against a caller-supplied ISO-8601 `as_of` timestamp. The 1/5/10/15/30/60-minute and daily intervals use separate conservative freshness windows. A stale or malformed response is marked invalid; this endpoint never authorizes a trade. Groww's historical API documents candle rows and available intervals; its older candle-range route is marked deprecated, so this client uses the newer historical-candles route. [Groww historical candle documentation](https://groww.in/trade-api/docs/curl/backtesting).


### Validated option-chain path

The `/groww/market-data/option-chain/validated` endpoint normalizes Groww's documented index option-chain response into sorted strikes and CE/PE legs. It checks positive underlying LTP, non-negative finite option LTP/OI/volume, trading symbols and available finite Greeks. Crucially, the documented response does not include a per-quote exchange timestamp, so the endpoint labels freshness `UNVERIFIED`; its local retrieval time is not represented as an exchange quote time. It is for display/research only and cannot authorize a trade. [Groww live-data and option-chain documentation](https://groww.in/trade-api/docs/curl/live-data).


### Exact derivative contract selection

The `/instruments/select-groww-contract` endpoint matches one requested NIFTY, BANKNIFTY or SENSEX futures/options contract against a caller-supplied Groww instrument-master CSV. It requires an exact underlying, product, expiry and (for options) strike plus CE/PE match. It blocks expired, missing, ambiguous and buy-disabled contracts, and returns provider-sourced lot size, tick size, trading symbol and instrument token without inventing values. The CSV snapshot and its supplied `as_of` timestamp are not independently authenticated; a metadata match does not establish current exchange tradability or quote freshness. Trade decisions remain disabled.


### Official Groww instrument-master refresh

The `GET /instruments/groww-master/refresh` endpoint downloads the public CSV from Groww's documented fixed asset URL, parses the supported NIFTY, BANKNIFTY and SENSEX F&O rows, and returns a SHA-256 content hash plus local retrieval timestamp. The downloader uses a fixed HTTPS host/path, bounded timeout and 30 MB response limit, rejects redirects away from that exact URL, and sends no Groww access token. A successful download is not proof of the file's exchange-effective date or current tradability; `effective_date_verified` remains false and `trade_decision_allowed` remains false. [Groww instrument CSV documentation](https://groww.in/trade-api/docs/curl/instruments).


### Combined option-chain research snapshot

The `POST /groww/market-data/option-chain/snapshot` endpoint fetches the requested option chain, refreshes the public Groww instrument master, and reconciles option symbols, underlying, expiry, strikes, lot sizes and tick sizes. It reports research availability separately from trade readiness. Option quote freshness and the instrument file's exchange-effective date remain unverified, so `trade_decision_allowed` is always false.


### Preview-only risk calculator

The `POST /risk/preview` endpoint calculates long-only whole-lot position size, stop-distance loss, estimated round-trip costs and net target rewards/risk ratios. It requires a user-supplied rupee risk budget and estimated costs, tick-aligned prices, verified contract metadata and explicitly verified data freshness. Missing or invalid inputs produce a blocked response with zero quantity. Costs are estimates, not a live brokerage, tax or slippage engine. The endpoint always returns `trade_decision_allowed: false`; it is not a trade signal and cannot execute orders. Daily/weekly portfolio limits, strategy validation and live data verification are still outstanding.


### Portfolio risk guardrails

The `POST /risk/portfolio-check` endpoint checks a caller-supplied portfolio snapshot against explicit user-configured daily loss, weekly loss, maximum open-risk, maximum trades-per-day and consecutive-loss cooldown limits. It evaluates the proposed trade risk against remaining daily/weekly loss capacity and current open exposure. Missing, negative, non-finite or malformed values block the check. A `WITHIN_CONFIGURED_LIMITS` result means only that the supplied numbers do not breach these configured thresholds; it is not trade approval.

This first version is deliberately stateless: it does not read Groww account positions, fetch realized P&L, persist a trade journal or maintain a loss streak. The caller must supply an accurate, current snapshot. Until an auditable journal/state source is connected and verified, this endpoint must not be treated as an operational trading control. It always returns `trade_allowed: false` and `trade_decision_allowed: false`.


### Trade journal portfolio snapshot foundation

The `POST /journal/portfolio-snapshot` endpoint derives daily and current-week realized P&L, open-position stop-risk, trades closed today and the current consecutive-loss streak from caller-supplied rows. It validates dates, side, prices, quantity, costs and stop orientation. The result is marked `CALLER_SUPPLIED_UNVERIFIED` and never authorizes trading.

This is a calculation foundation, not a persistent journal: records are not saved, broker positions are not synced, completeness and duplicate entries are not independently verified, and account P&L is not authenticated. The existing optional Notion journal write route is separate. A secure persistent store and verified account/journal reconciliation must be designed before these calculations can drive operational risk limits.


### Authenticated persistent journal storage

A small SQLite-backed append-only journal store is now available through `POST /journal/records` and `GET /journal/records`. Both endpoints require an `Authorization: Bearer ...` token configured as the server environment variable `JOURNAL_API_TOKEN`. The database path is configurable with `JOURNAL_DB_PATH` and defaults to `./data/trading_journal.sqlite3`. Client trade IDs are unique; duplicate IDs are rejected rather than overwriting prior records. The implementation uses parameterized SQL, JSON serialization that rejects NaN/Infinity, UTC creation timestamps and a bounded read limit.

**Deployment requirements before use:** configure a strong secret in the hosting provider's secret manager (never commit it or paste it into chat), use a persistent encrypted volume or managed database with backups, restrict network access, and verify HTTPS. The current SQLite default path may be ephemeral on many hosting platforms; do not rely on it for production persistence until a durable volume is configured. This code has not been deployed or connected to a live account. Never place broker tokens or API secrets in journal payloads.


### Append-only manual trade event ledger

The authenticated `POST /journal/events` and `GET /journal/events` endpoints store lifecycle events separately from the simple journal records. `GET /journal/state` reconstructs current trades from those events. Supported event types are `OPENED`, `STOP_UPDATED` and `CLOSED`; each event has a unique ID, timezone-aware occurrence timestamp and user-reported payload. The reducer rejects duplicate opens, close/stop events without an open trade, out-of-order timestamps, and stop changes that widen risk. Invalid historical events are reported as reconstruction errors rather than silently applied.

This is still a manual, user-reported journal—not a Groww position sync, broker statement reconciliation or verified P&L source. Event state is marked `USER_REPORTED_UNVERIFIED` and `trade_decision_allowed` remains false. The journal bearer token, durable encrypted storage, backups and HTTPS requirements described above still apply.


### Stored journal → portfolio risk integration

The authenticated `POST /journal/portfolio-snapshot/stored` endpoint derives daily/weekly realized P&L, open stop-risk, trade count and consecutive-loss streak from the append-only event ledger. The authenticated `POST /risk/portfolio-check/stored` endpoint feeds those derived values into the portfolio guardrails while accepting only the configured loss/risk limits and proposed risk from the caller. If event reconstruction or snapshot validation fails, the result is blocked. India Standard Time is used to assign close dates. Results remain user-reported and unverified; the API always returns `trade_allowed=false` and `trade_decision_allowed=false`. Broker positions, missing manual entries, actual charges and market prices are not reconciled.


### First historical backtest engine

The research-only `POST /research/backtest/donchian` endpoint runs a deliberately simple long-only Donchian breakout baseline on caller-supplied OHLC candles. It validates strict chronological ordering and OHLC consistency, generates signals only from completed candles, and models execution at the next candle open. User-supplied per-side fee and slippage basis points are included. The response reports trade count, win rate, net P&L, profit factor, expectancy, average win/loss and maximum drawdown, plus individual fills, equity curve and limitations.

This is a futures/underlying point-value model, not an options premium/Greeks backtest. It does not yet model exchange calendars, missing bars, contract rolls, intrabar execution, partial fills or market impact. It is a baseline for testing the research pipeline—not a validated strategy and not a prediction. `trade_decision_allowed` is always false. The separate `chronological_split` helper creates ordered train/test partitions; the walk-forward endpoint performs sequential training-window selection and later unseen-window testing.


### Persistent historical candle datasets

The authenticated `POST /research/datasets/candles` endpoint stores normalized OHLCV rows in a separate SQLite research database (default `./data/research.sqlite3`; override with `RESEARCH_DB_PATH`). Rows are uniquely keyed by provider, symbol, timeframe and UTC candle timestamp. Exact repeats are idempotent; a different candle for an existing key is rejected rather than silently overwritten. Each row has a SHA-256 hash.

The authenticated `POST /research/datasets/candles/read` endpoint reads a bounded chronological range, verifies each stored candle hash and returns a dataset manifest hash. Provider timestamps are explicitly marked unverified unless the caller asserts verification; local retrieval time is not treated as exchange time. These endpoints are research storage only and never authorize trading.

The current SQLite implementation is suitable for development/testing, not yet production deployment. Hosted storage persistence, encrypted backups, retention, database migrations, multi-user isolation and operational recovery must be designed before deployment. The app has not yet ingested or verified any real Groww dataset.


### Chronological walk-forward backtesting

The research-only `POST /research/backtest/donchian/walk-forward` endpoint evaluates a rolling chronological process. For each fold, candidate Donchian lookback values are scored on the training window only; the selected value is then tested on the following untouched window. No random shuffle is used. Test simulation starts flat at the test boundary while using the preceding training candles only as indicator warm-up. Folds with too few training trades are skipped instead of forcing a parameter choice.

The response reports selected parameters, training-window scores, each out-of-sample fold's trades and metrics, and aggregate out-of-sample metrics. This remains a simple long-only underlying/futures point-value baseline using caller-supplied data and costs. It is not an options backtest, does not establish future profitability, and never authorizes trading. Test folds are required to be non-overlapping (`step_size` must be at least `test_size`) so the aggregate out-of-sample trade set does not double-count the same test interval.


### Out-of-sample evidence screening

Walk-forward output now includes a 95% Wilson interval for the observed out-of-sample win rate, so a small sample is not presented as a precise probability. It also checks configurable minimum out-of-sample trade count and tested-fold count, positive expectancy, a minimum profit factor and a maximum drawdown threshold. Defaults are screening settings, not universal trading rules. A passing result is labelled only `ELIGIBLE_FOR_PAPER_TRADING_REVIEW`; it is not strategy approval. Because the current candles and transaction-cost assumptions are caller supplied and not provider verified, even a passing screen cannot establish a genuine tradable edge. No output authorizes live trading.


### Research market-regime classifier

The research-only `POST /research/market-regime` endpoint classifies a caller-supplied chronological OHLC window as `TRENDING`, `RANGING` or `UNCERTAIN`. It reports directional efficiency, normalized displacement, average true range and the thresholds used. Insufficient history or invalid candles are blocked or reported as uncertain. This is a transparent heuristic, not a forecast, calibrated probability, validated edge or trade signal. It does not verify provider provenance or freshness and always returns `trade_decision_allowed=false`. Thresholds require instrument- and timeframe-specific out-of-sample validation.

### Regime-aware strategy research shortlist

The research-only `POST /research/strategy-shortlist` endpoint filters only playbooks supplied by the caller; it does not invent or automatically approve strategies. Trend-following candidates are considered only in a directional trend. Breakout candidates additionally require an explicit confirmed trigger. Mean-reversion candidates require a ranging regime and a confirmed range boundary. Liquidity-sweep/reversal candidates require a ranging regime and an explicitly confirmed trigger. `UNCERTAIN` and `HIGH_VOLATILITY` contexts return `WAIT_NO_TRADE` and block all candidates.

A returned shortlist is only a research filter. Candidate evidence status and source reference are carried through for traceability; they are not independently verified by this endpoint. Separate data-quality, contract, liquidity, risk, backtest and paper-trading checks remain mandatory. Every response keeps `trade_decision_allowed=false`; no broker orders are placed.

### Source-traceable research playbook library

The read-only `GET /research/playbooks` endpoint returns versioned, testable research hypotheses with entry/exit rules, regime fit, failure conditions, evidence labels and source references. The initial catalogue includes Donchian breakout, moving-average trend continuation, range mean reversion using RSI/Bollinger context, and a separately labelled SMC liquidity-sweep hypothesis.

The CMT Program Guide and CME educational material are used as references for the underlying concepts (trend identification, breakout confirmation, moving averages, RSI/Bollinger context, position sizing and risk planning). They do not establish that the exact rule sets in this repository are profitable on Indian indices. Every sourced playbook is therefore labelled `UNTESTED_HYPOTHESIS`. The SMC entry is labelled `UNVALIDATED_HYPOTHESIS` and has no external source attribution.

No playbook is live-approved. Each must pass data-quality checks, pre-registered parameter testing, realistic Indian costs and slippage, chronological walk-forward evaluation, an untouched holdout and paper trading before any future consideration. This library is a research catalogue, not a recommendation to trade.

### RSI/Bollinger mean-reversion research backtest

The research-only `POST /research/backtest/rsi-bollinger` endpoint tests a specified RSI/Bollinger variant on caller-supplied chronological OHLC candles. A signal requires a prior close outside a Bollinger band, a completed close back inside, and an RSI threshold. Entries and exits are simulated at the next candle open after a completed-close signal. The model includes caller-supplied fees and slippage, a configurable close-based percentage stop and a maximum holding period.

This is a futures/underlying point-value model, not an options premium or Greeks backtest. A close-based stop can gap, so realized loss can exceed its nominal threshold. It does not model intrabar stop sequencing, exchange calendars, contract rolls, missing bars, market impact or provider data quality. Parameters must be pre-registered and evaluated with chronological walk-forward and untouched holdout data; this endpoint alone does not provide that evidence or authorize trading.

### Moving-average trend-continuation research backtest

The research-only `POST /research/backtest/moving-average-pullback` endpoint tests a fast/slow moving-average trend filter with a pullback toward the fast average. Both averages must confirm the same direction on consecutive completed candles; price must touch the fast average and close back on the trend side. Entries and exits are filled at the next candle open after a completed-close signal. The model includes caller-supplied fees, slippage, a configurable close-based percentage stop and a maximum holding period.

This is a futures/underlying point-value model, not an options backtest. Close-based stops can gap. It does not model intrabar sequencing, exchange calendars, missing bars, contract rolls, market impact or provider data quality. The default periods are only a starting hypothesis and require pre-registered parameter testing, chronological walk-forward evaluation, an untouched holdout and paper trading. The endpoint never authorizes a trade.

### Strict cross-strategy research comparison

The research-only `POST /research/backtest/compare` endpoint compares two or more completed backtest result objects only when their supplied contexts match exactly on dataset SHA-256, symbol, timeframe, date range, fee and slippage assumptions, quantity, point value and initial capital. It reports descriptive rankings by expectancy and net P&L. The helper `dataset_fingerprint(candles)` computes a stable SHA-256 fingerprint for the exact ordered candle payload.

This check proves only that the submitted fingerprint strings and contexts match; it does not authenticate the data or independently recompute the fingerprint for each stored backtest result. It does not adjust for strategy complexity, parameter-search bias or multiple comparisons. A higher rank is not proof of a durable edge, statistical significance or trade approval. Use an untouched holdout and paper trading. All results keep `trade_decision_allowed=false`.


### Historical dataset quality gate

The `POST /research/datasets/validate` endpoint checks caller-supplied candle datasets for invalid OHLCV rows, timezone-less timestamps, duplicate timestamps and out-of-order pairs. It also reports flat candles and zero-volume candles for review without automatically discarding them. Missing bars are assessed only when the caller supplies an explicit expected timestamp sequence; the API does not invent an NSE/BSE holiday or session calendar and therefore does not mistake overnight/weekend closures for missing intraday bars. The endpoint labels data as caller-supplied and unverified and always returns `trade_decision_allowed=false`. Structural quality does not authenticate provider data, exchange timestamps or tradability.
