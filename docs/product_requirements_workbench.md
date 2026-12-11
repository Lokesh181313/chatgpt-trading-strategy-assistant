# Product Requirements — Pro-Grade India Index F&O Trading Intelligence Workbench

**Status:** Product specification / implementation target  
**Branch:** `upstox-india-index-assistant`  
**Product type:** Personal, mobile-first trading research and decision-support application  
**Execution policy:** Manual trading only. The application must never place, modify or cancel broker orders.

## 1. Product vision

Create a distinctive, integrated trading workbench for NIFTY 50, BANK NIFTY and SENSEX that puts the information needed to understand the market, assess a setup, manage risk and review decisions in one clear view. The product should feel like a professional trading desk, but remain usable on a phone.

The differentiator is not a claim that no other product has any individual feature. It is the quality of integration: every signal is traceable to live or historical evidence, every trade plan is risk-checked, uncertainty is visible, and every outcome feeds a disciplined research loop.

The system must prefer a defensible NO TRADE over a fabricated or weak opportunity. It must never promise profits, accuracy or a target win rate.

## 2. Core user experience

### 2.1 Home — Market Command Center

The first screen should answer, at a glance:
- What is each index doing now?
- Is the market open, closed, pre-open or in an unusual session?
- Is the feed live, delayed, stale, disconnected or unavailable?
- What is the current regime: trend, range, volatility expansion/contraction, transition or event risk?
- What are the important levels and upcoming events?
- Is there a valid setup? If yes, what is the plan and risk? If not, why not?

**Top strip**
- NIFTY, BANK NIFTY and SENSEX last traded/index value, absolute and percentage change.
- Session high/low, open, previous close, VWAP where valid, opening range.
- Data timestamp and freshness indicator on every market tile.
- Market status and feed connection status.

**Main panels**
- Market breadth / advance-decline and sector context only when reliable licensed data is available.
- Volatility context (India VIX and realized volatility where available).
- Regime and directional bias with evidence, not just a coloured arrow.
- Key levels: previous day/week high-low, opening range, VWAP, swing levels, gap levels and session levels.
- Event calendar: RBI, inflation, GDP, central bank decisions, budget, major scheduled releases and exchange holidays; source and timestamp required.
- Setup board: candidate, watchlist, invalidated, no-trade and data-warning states.

### 2.2 Instrument Workbench

Dedicated tabs for each index and product:
- Underlying index
- Futures
- Options chain
- Intraday view
- Swing view

Show contract name, exchange, instrument key, expiry, strike, CE/PE, lot size, tick size, freeze quantity and contract status from the current official instrument master. Never hard-code changing contract metadata.

### 2.3 Charting and market structure

- Multi-timeframe synchronized charts: 1D, 4H, 1H, 15M, 5M; optional 1M only after noise and data-quality validation.
- Candlesticks, volume, VWAP, moving averages and volatility bands as optional overlays.
- BOS, CHOCH, swing highs/lows, equal highs/lows, liquidity pools and sweeps.
- Order blocks and fair value gaps with creation time, mitigation status and invalidation.
- Previous day/week levels, opening range, gap, session levels and user-drawn notes.
- Mark each detected feature as confirmed, developing, mitigated, invalidated or unavailable.
- Every chart annotation links to the rule and candle(s) that produced it.
- Show the last completed candle separately from the currently forming candle to avoid false confirmation.
- Timezone: Asia/Kolkata, with exchange session calendar and holiday handling.

### 2.4 Options intelligence desk

**Option chain**
- Expiry selector and ATM-centred strike range.
- CE/PE LTP, bid, ask, bid-ask spread, volume, OI, change in OI, IV and Greeks (Delta, Gamma, Theta, Vega) when the provider supplies reliable values.
- Highlight ATM, ITM, OTM and the underlying spot reference.
- OI and volume change views; put-call ratios only with explicit calculation definition and caveats.
- IV rank/percentile only when sufficient history exists.
- Max pain, gamma exposure or dealer positioning must not be shown as fact unless the methodology and input coverage are clearly stated; otherwise label experimental.
- Liquidity flags for wide spreads, low volume, low OI, stale quotes and abnormal quote gaps.

**Contract comparison**
- Compare candidate strikes and expiries side-by-side.
- Show premium, spread, delta, theta decay exposure, IV, volume/OI and estimated costs.
- Estimate break-even and scenario P&L at expiry and at selected underlying moves, with assumptions visible.
- Explain why a contract is selected or rejected.
- Do not recommend an option contract from underlying direction alone.

### 2.5 Futures desk

- Current and next contract where data is available.
- Basis versus spot, expiry, volume, OI and change in OI.
- Contango/backwardation context, rollover and expiry warnings.
- Entry trigger, invalidation, targets and contract-specific rupee risk.
- Avoid comparing futures prices with index levels as if they were identical.

## 3. Analysis and signal engine

### 3.1 Evidence pipeline

1. Validate instrument identity and current contract master.
2. Validate timestamp, session, candle completeness and feed status.
3. Normalize OHLCV, quote, OI and options data with source metadata.
4. Classify regime and volatility.
5. Calculate market structure and key levels.
6. Calculate independent confirmation features.
7. Check event risk and liquidity.
8. Construct possible trade plans.
9. Run risk, reward, costs and portfolio constraints.
10. Produce TRADE CANDIDATE, WATCH or NO TRADE with reasons.

### 3.2 Strategy families to research

Treat each strategy as a separately versioned hypothesis, not as a guaranteed edge:
- Trend continuation after BOS and pullback.
- CHOCH / reversal after a confirmed liquidity sweep.
- Opening range breakout and failed breakout.
- VWAP reclaim / rejection.
- Previous day high/low sweep and reclaim.
- Order-block / fair-value-gap retracement.
- Volatility expansion after compression.
- Range mean-reversion only when regime filter supports it.
- Futures basis / OI context as a secondary confirmation.
- Options-specific premium, IV and Greeks-aware setups.

Do not combine every indicator into one opaque score. Measure feature contribution, redundancy and failure cases.

### 3.3 Trade plan card

Every candidate must show:
- Underlying and exact derivative contract.
- Direction: bullish/bearish; futures BUY/SELL or options CE/PE.
- Expiry, strike, lot size and instrument key for options.
- Setup family and timeframe.
- Entry trigger and valid entry zone; distinguish trigger from current price.
- Stop/invalidation and the structural reason for it.
- Target 1 and Target 2, with method for each.
- Reward/risk at entry and after estimated costs.
- Rupee risk per lot and suggested quantity only after user risk limits and contract metadata are verified.
- Spread, slippage and transaction-cost estimate.
- Time stop / setup expiry and conditions that cancel the idea.
- Evidence checklist, conflicting evidence and data freshness.
- What would make the setup invalid.
- Status: WATCH, READY FOR MANUAL REVIEW, INVALIDATED, EXPIRED or NO TRADE.

A displayed confluence score is a rule score, not a probability. Never convert it into a win-rate percentage without calibrated out-of-sample evidence.

## 4. Risk management cockpit

- User-configured maximum rupee risk per trade.
- Daily loss limit, weekly loss limit and maximum open risk.
- Maximum number of trades per day and consecutive-loss cooldown.
- Position sizing from stop distance, lot size and estimated costs.
- Current and proposed portfolio exposure by index, direction, expiry and correlated underlying.
- Risk/reward and break-even after charges.
- Option spread and liquidity thresholds.
- Event-risk and expiry-day warnings.
- Gap risk and overnight holding warning for swing positions.
- Daily lockout when configured loss limits are reached.
- No martingale, revenge-trading, averaging down or automatic re-entry.
- Default size = zero until all required risk settings and contract data are known.
- Stop-loss is an intended exit level, not a guarantee of fill price.

## 5. News, events and context

- Calendar of scheduled macroeconomic, RBI, government and exchange events.
- News feed only from approved sources and only if provider terms allow.
- Each item displays publication time, source, link and affected instrument/theme.
- Separate confirmed facts from interpretation and sentiment.
- Event proximity warnings and configurable quiet periods.
- No invented headlines, dates or causal claims.
- If news access is unavailable, show NEWS DATA UNAVAILABLE rather than imply that no event exists.

## 6. Alerts and watchlists

- User-defined index, futures and options watchlists.
- Alerts for price levels, VWAP cross, opening-range break, BOS/CHOCH, sweep, volatility expansion, OI/volume changes and option spread thresholds.
- Setup status changes: developing, confirmed, invalidated and expired.
- Feed disconnected, stale data, API limit, contract expiry and session status alerts.
- Quiet hours and alert throttling to avoid repeated notifications.
- Every alert includes trigger condition, timestamp and source.
- Alerts are informational only; no order execution.

## 7. Trade journal and review

- Save a proposed setup before the user decides whether to trade.
- User can mark taken / skipped / modified and manually enter actual fill, quantity, fees and exit.
- Capture screenshot/chart snapshot where permitted, rationale, emotion/process checklist and rule adherence.
- Track planned versus actual entry, stop, targets, slippage and execution quality.
- Daily, weekly and monthly review.
- Metrics: win rate, average win/loss, expectancy, profit factor, max drawdown, average R, tail loss, MAE/MFE, costs, missed trades, rule adherence and performance by strategy, index, time, regime, expiry and option moneyness.
- Distinguish gross and net results.
- Never infer a real trade or broker position unless the user records it or a permitted read-only integration confirms it.

## 8. Research lab and backtesting

- Strategy registry with version, parameters, rationale and change log.
- Historical replay and chart-by-chart review.
- Chronological train/validation/test splits and walk-forward testing.
- Untouched final holdout.
- Out-of-sample paper trading before real-money reliance.
- Point-in-time contract master, expiry, lot-size and instrument changes.
- Realistic fills, bid/ask spread, slippage, brokerage, STT, exchange charges, GST, stamp duty and other applicable costs.
- Avoid look-ahead bias, survivorship bias, data snooping and overlapping-trade leakage.
- Compare with simple baseline strategies and no-trade baseline.
- Report sample size, date range, market regimes, assumptions and limitations.
- Metrics: expectancy, win rate, average R, profit factor, max drawdown, recovery factor, Sharpe/Sortino where appropriate, tail risk, turnover and cost sensitivity.
- Probability output only after calibration; show Brier score / calibration curve and confidence interval where appropriate.
- Stress-test parameters and nearby values; avoid selecting only the best historical parameter set.

## 9. Data and integration requirements

### Market data
- Prefer official broker/exchange-authorized APIs and current documented endpoints.
- Upstox is the initial candidate data adapter, subject to written confirmation that the intended private ChatGPT/cloud integration and data handling comply with its terms.
- No scraping, bypassing access controls, or redistributing market data.
- Separate market-data provider from strategy engine so another permitted provider can be added later.
- Handle OAuth securely; tokens stored only in server-side secrets, never in source code, logs, prompts or client UI.
- Data provider adapter must support health checks, reconnects, rate limits, retries, timestamps and graceful failure.
- Verify whether the API supplies NIFTY, BANK NIFTY and SENSEX spot, futures and options data, including required historical depth, WebSocket streaming, option-chain and Greeks.
- Do not assume all three indices or all fields are available until verified.

### Data quality monitor
- Live / delayed / stale / disconnected / partial status.
- Last message time, last completed candle, missing bars, duplicate bars, clock skew and out-of-order updates.
- Quote sanity checks and spread checks.
- Instrument-master version and refresh timestamp.
- Per-endpoint rate-limit and error status.
- Explicit degraded mode when any critical data field is missing.

### Security and privacy
- Least-privilege access; read-only broker permissions where possible.
- No order-placement, modification or cancellation permissions.
- Secret redaction and no secrets in logs.
- HTTPS, authentication, rate limiting and audit logs.
- User can revoke API access and delete stored journal data.
- Backups and retention policy documented.
- Never ask the user to share passwords, OTPs or API secrets in chat.

## 10. Mobile-first UI and information hierarchy

Design for a Samsung Android phone first, then adapt to larger screens. Avoid desktop-only tables and tiny text.

**Persistent navigation**
1. Home
2. Markets
3. Options
4. Setups
5. Risk
6. Journal
7. Research
8. Settings

**Visual language**
- Clear labels and restrained colours; colour must never be the only way to convey status.
- Green/red only for direction, neutral for unknown; add text and icons for accessibility.
- Compact cards, expandable detail, sticky index selector and quick timeframe controls.
- Large readable prices and timestamps.
- Show units, exchange and timezone.
- Every metric has a tooltip / explanation and source.
- Loading, empty, error, stale and disconnected states designed intentionally.
- A setup card should fit the essential decision in one screen, with expandable evidence.
- No flashing, misleading urgency or gamified trading prompts.
- User can customise panels and reorder widgets.

## 11. Settings and user controls

- Risk limits and preferred trade mode.
- Preferred indices and default expiry selection.
- Timeframes and chart overlays.
- Alert thresholds and quiet hours.
- Data provider connection state and permissions.
- Strategy enable/disable toggles (research only).
- Journal export and deletion.
- Theme, font size and compact/comfortable density.
- Clearly show which features are experimental, unavailable or disabled.

## 12. Operational dashboard

Admin/health page for the user:
- API health and app version.
- Data provider status and last successful update.
- Current market session and exchange calendar.
- Data latency and freshness.
- Worker status, queue lag and reconnect count.
- Error log summaries with secrets redacted.
- Storage use and backup status.
- Deployment version and rollback status.
- No hidden background trade execution.

## 13. Acceptance criteria

A release is not ready unless:
- Automated order routes and order actions are absent from API, OpenAPI schema, ChatGPT instructions and tests.
- The application cannot place, modify or cancel orders.
- All critical market values show source and timestamp.
- Stale or missing data reliably blocks trade recommendations.
- NIFTY, BANK NIFTY and SENSEX instrument mappings are verified against current official contract data.
- Futures and options calculations pass unit tests with edge cases.
- Risk sizing uses verified lot sizes and includes estimated costs.
- NO TRADE is returned when any critical gate fails.
- Backtests include realistic costs and leakage controls.
- Strategy metrics are reproducible from a versioned dataset and code commit.
- Mobile layout works on narrow Android screens.
- User can inspect why every setup was generated and why it was rejected.
- No paid plan, broker upgrade, deployment purchase or live trading is activated without explicit user approval.

## 14. Delivery roadmap

**Stage A — Safety foundation**
- Remove cTrader execution capability and all order actions.
- Audit old endpoints, schema, instructions, tests and dependencies.
- Add security and data-quality foundations.

**Stage B — Market data**
- Confirm provider terms and supported instruments.
- Build and test read-only market-data adapter.
- Add instrument master, session calendar and data monitor.

**Stage C — Core workbench**
- Home command center, charts, market structure, key levels and watchlists.
- Futures and options workbench.
- Trade-plan cards and risk cockpit.

**Stage D — Research and journaling**
- Strategy registry, replay, backtesting, journal and performance analytics.
- Walk-forward and paper-trading reports.

**Stage E — Mobile deployment**
- Secure cloud deployment and mobile UI.
- Observability, backups, rollback and user documentation.
- Enable live data only after policy, security and reliability checks.

## 15. Explicit exclusions

- No automated trade execution of any kind.
- No guaranteed returns, win rates or “sure-shot” calls.
- No fabricated real-time quotes, Greeks, OI, news or contract details.
- No use of unlicensed or scraped market data.
- No paid services or account upgrades without approval.
- No claim that a strategy is profitable until independently validated.
