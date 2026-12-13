# Market Intelligence & Disciplined Trading Assistant — Master Plan

Last updated: 2026-12-13
Repository: Lokesh181313/chatgpt-trading-strategy-assistant
Active branch: institutional-market-intelligence-foundation

## 1. Product vision

Build a mobile-first, read-only Indian-market intelligence and research platform that continuously evaluates market conditions, identifies evidence-backed opportunities, explains risks, and sends private alerts. It must behave like a disciplined research/trading desk, not a signal generator that forces trades.

The system supports research and paper trading only. No live order placement or automatic execution.

## 2. Binding user requirements

- Coverage target: Indian listed equities (NSE and BSE where data access permits), indices, stock/index futures, CE/PE options, and mutual funds.
- Daily and coming-days opportunity discovery for intraday, swing, and positional horizons.
- Research using official exchange disclosures/filings, company announcements, newspapers, public news channels, financial websites, and broker research/suggestions where lawfully accessible.
- Historical context: 3-, 5-, and 10-year research where data availability and the question justify it.
- Detect important events, breaking news, crashes, rallies, unusual activity, and changes in market behaviour; correlate verified event timestamps with live or timestamped market data.
- Explain why an instrument is selected or rejected. NO TRADE is a valid and often preferred output.
- Every actionable paper-trade setup must include instrument/contract, direction, timeframe, evidence, entry trigger, stop-loss, targets, exit/invalidation rules, quantity/position sizing, risk/reward, costs/slippage assumptions, confidence/evidence quality, and expiry where applicable.
- Mutual-fund research must distinguish investing from trading and assess returns, risk, drawdowns, costs, portfolio/sector exposure, benchmark and time horizon.
- Professional discipline: liquidity first, confirmation, predefined risk, no chasing, no revenge trading, no uncontrolled averaging down, and no recommendation without a defined invalidation.
- Broker flexibility is a product goal. FYERS is current primary data integration. Preserve existing Groww integration; do not change, call, or enable Groww without explicit user authorization.
- Mobile-first Android experience; user works primarily from a Samsung F15.
- Use current free-tier infrastructure and free data access where possible. Do not introduce paid services/subscriptions without explicit approval.

## 3. Non-negotiable safety and integrity rules

1. Read-only market access. Never implement order placement, automated execution, or trade submission.
2. Paper trading only. Clearly label hypothetical results.
3. Never expose broker tokens, app secrets, Firebase tokens, database credentials, or service-account contents in chat, logs, screenshots, or API responses.
4. Never call a quote snapshot a live tick. Display source, exchange/event timestamp, receipt timestamp, freshness, and entitlement/coverage state separately.
5. Never infer data freshness from API receipt time or a field that is not documented as exchange last-trade time.
6. Never claim full NSE/BSE coverage until the instrument master and provider entitlements have been verified.
7. Never claim news is real-time unless the source publication timestamp and ingestion latency are measured.
8. Never claim a strategy has a minimum win probability or low-loss guarantee. Validate with out-of-sample tests, costs, slippage, drawdown and paper-trading evidence.
9. Fail closed: missing, stale, contradictory or unauthenticated data must suppress actionable alerts and show WAIT / DATA UNAVAILABLE / NO TRADE.
10. Groww remains untouched unless the user explicitly authorizes a specific change.

## 4. Research lookback policy

Use different horizons for different evidence; do not apply one newspaper lookback to every task.

- Breaking news: ingest immediately when available; preserve source publication time, ingestion time, update/correction time, and original URL.
- Intraday reaction: current session plus comparable recent sessions; use timestamped intraday bars/ticks as available.
- Short-term technical context: approximately 20–60 trading sessions.
- Swing context: approximately 3–6 months.
- Sector/company event context: approximately 6–12 months.
- Newspaper/news archive search: begin with a relevant 3–5 month window for current catalysts, extend to 12 months for recurring themes and event history; search older archives when the catalyst or thesis requires it.
- Fundamentals: approximately 3–5 years of financial statements and disclosures.
- Long-term/structural research: 5–10 years where reliable data exists.

These are initial research defaults, not rigid rules. Every item must be timestamped and source-attributed. Old news must not be presented as today's catalyst.

## 5. News-to-market correlation workflow

For each detected event:
1. Ingest headline/body, publisher, URL, publication timestamp, ingestion timestamp, language, and update/correction status.
2. Deduplicate syndicated/repeated stories and link updates to the original event.
3. Identify affected issuer, securities, sector, peers, index/derivatives exposure, and event category.
4. Prefer primary verification from NSE/BSE filings, company investor relations, regulators, government sources, or official releases.
5. Classify likely direction and materiality, but retain uncertainty and conflicting interpretations.
6. Determine whether the information is genuinely new, already priced in, or a repeat of known information.
7. Align event time to timestamped market observations.
8. Measure price return, relative strength, traded value/volume versus baseline, volatility, spread/liquidity, VWAP behaviour, gap, breadth, sector/index reaction and persistence/reversal.
9. Compare affected security with sector, peers and broad market to separate company-specific reaction from market-wide movement.
10. Require price/volume confirmation and risk checks before creating a setup.
11. Record false positives, delayed reactions, source reliability, and subsequent outcomes.

A headline alone must never trigger a BUY/SELL recommendation. Public web pages may be delayed; seconds-level alerting requires a suitable licensed/entitled feed and measured latency.

## 6. Analysis modules

### A. Market regime
NIFTY, BANK NIFTY, relevant indices, market breadth, sector rotation, volatility, gaps, global cues where available, and trend/range classification.

### B. Universe and liquidity
Maintain a verified instrument master with exchange, symbol, ISIN where available, segment, lot size, tick size, expiry, trading status and provider coverage. Screen liquidity, traded value, spread, volume, volatility and tradability. Exclude illiquid or unsupported instruments.

### C. Technical and price action
Multi-timeframe trend/context; support/resistance; swing structure; VWAP; moving averages; RSI and other indicators only as supporting evidence; breakouts/breakdowns; retests; relative strength; volume expansion; delivery data only when reliable and available. Avoid indicator-only signals.

### D. Fundamentals and company quality
Revenue/profit/cash-flow trends, balance sheet, debt, margins, valuation, corporate governance disclosures, earnings quality, business/sector outlook and material risks.

### E. Derivatives
Futures basis, rollover/open interest where available, option-chain OI and change, volume, IV, Greeks, expiry/time decay, bid-ask liquidity, strike selection and payoff/risk. Distinguish option buyer and seller risk. No strategy without defined maximum loss or risk controls.

### F. Mutual funds
Scheme category, benchmark, rolling returns, volatility, drawdown, risk-adjusted measures, expense ratio, exit load, portfolio concentration, overlap, fund-manager/process context and investor time horizon. Do not treat mutual funds as intraday trading instruments.

### G. Risk and portfolio controls
Per-trade risk budget, daily loss limit, max concurrent exposure, sector/correlation concentration, gap risk, event risk, liquidity/impact costs, position sizing and kill-switch conditions. Exact limits must be configurable and approved before use.

## 7. Recommendation contract

Every candidate must be explainable and auditable:
- Instrument, exchange, segment, contract/expiry/strike if applicable.
- Strategy horizon: intraday / swing / positional / investment.
- Decision: WATCH / SETUP VALID / NO TRADE / DATA UNAVAILABLE.
- Bullish/bearish/neutral thesis and counter-thesis.
- News/event evidence with source links and timestamps.
- Market regime, sector context, technical and volume evidence.
- Entry trigger (not just a price guess), stop-loss, targets, exit and invalidation.
- Position size based on approved risk budget; reward/risk and estimated charges/slippage.
- Data quality, freshness, source coverage and confidence explanation.
- What would change the view and when the setup expires.

Confidence is evidence quality, not a promise or guaranteed probability of profit.

## 8. Validation and performance

- Historical backtests must avoid look-ahead bias, survivorship bias, timestamp leakage and data snooping.
- Separate training/design data from validation and out-of-sample periods.
- Include brokerage, taxes, exchange charges, spread, slippage, liquidity constraints and realistic fills.
- Track win rate, average win/loss, expectancy, profit factor, net P/L, max drawdown, risk/reward, exposure, missed/false alerts and results by regime/setup.
- Paper-trade before considering any real-world use. Do not promote a strategy based on a small sample or win rate alone.

## 9. Architecture target

1. Data adapters: FYERS first; broker abstraction for future broker switching; preserve Groww but keep it disabled/untouched unless authorized.
2. Instrument master and market-data normalization: quotes, historical bars, ticks, option chain, futures and mutual-fund data, each with source and timestamps.
3. News/event ingestion: source connectors, deduplication, entity mapping, event classification, timestamp and provenance store.
4. Feature and analysis services: market regime, technicals, fundamentals, liquidity, derivatives, mutual funds and event reaction.
5. Decision/risk engine: deterministic rules, evidence thresholds, position sizing, invalidation and NO TRADE gates.
6. Paper-trading and evaluation engine.
7. Alert service: private device notifications with severity, explanation, source links and expiry.
8. Android dashboard: coverage/freshness indicators, ranked candidates, evidence, watchlists, alerts, paper journal and performance.
9. Observability: health checks, ingestion latency, provider errors, missing data, job status, audit trail and resource usage.

Keep provider-specific code behind adapters. Never let an LLM invent prices, timestamps, filings or financial metrics; it may summarize sourced evidence, while deterministic code calculates indicators, sizing and risk.

## 10. Delivery milestones (do not skip gates)

### M0 — Project control and audit
Create and maintain this plan, a live status file, architecture decisions, data-source register, test matrix and changelog. Audit actual code before declaring features complete.

### M1 — Reliable data foundation
Verify FYERS auth, REST quotes, historical data, instrument master, timestamps, freshness, entitlement, reconnect/error behaviour and read-only WebSocket ticks. Add coverage and data-quality UI. Keep Groww untouched.

### M2 — Full instrument coverage
Build and verify NSE/BSE equity universe, indices, stock/index futures, CE/PE options and mutual-fund universe/data. Publish coverage counts and explicit exclusions.

### M3 — Market analytics
Build market regime, liquidity, multi-timeframe technicals, volume/relative-strength, sector analysis and deterministic risk calculations. Add unit and integration tests.

### M4 — News and event intelligence
Build source register, official filing ingestion, reputable news ingestion, historical archive search, deduplication, entity mapping, timestamps, event classification and latency monitoring.

### M5 — News/market correlation
Join verified events to market data; measure event reaction, abnormal volume, relative performance, persistence/reversal and false positives. Alert only when data quality and confirmation gates pass.

### M6 — Strategy and ranking engine
Build separate strategies for stocks, futures, options and mutual funds. Rank candidates with explainable evidence and explicit NO TRADE. Do not mix investment recommendations with short-term trading setups.

### M7 — Paper trading and validation
Simulate realistic entries/exits, position sizing, costs, slippage and portfolio limits. Backtest with leakage controls, then forward paper-trade and report statistical performance.

### M8 — Alerts and production hardening
Private notifications, deduplication/cooldowns, severity, stale-data suppression, monitoring, mobile usability, recovery and deployment checks.

## 11. Definition of done

A feature is DONE only when:
- Code exists on the intended branch.
- Automated tests pass.
- Data source and permissions are documented.
- Real endpoint or UI behaviour is verified.
- Failure/stale/empty-data cases are tested.
- Security and read-only constraints are checked.
- Deployment status is confirmed when applicable.
- This plan/status/changelog is updated with commit and evidence.

A screen, placeholder, SDK import check, successful REST snapshot or START_REQUESTED status is not proof of a live feed or completed intelligence feature.

## 12. Current verified baseline (2026-12-13)

- Android app installed and opening.
- FYERS OAuth configuration and encrypted stored token were reported configured.
- FYERS REST quote snapshot works; freshness remains UNKNOWN and quote entitlement is not independently verified.
- FYERS options-chain REST snapshot is displayed and explicitly labelled NOT LIVE / freshness UNKNOWN.
- FYERS WebSocket SDK import is available, but no authenticated socket connection or first tick has been verified.
- Latest stream status: FYERS STOPPED; Groww STOPPED; socket disconnected; no first tick; zero symbols.
- Android read-only FYERS stream controls exist. Do not start until an actual trading session and explicit user authorization.
- Limited instruments currently displayed are not proof of full NSE/BSE coverage.
- No complete daily stock scanner, news ingestion/correlation engine, institutional analysis engine, mutual-fund analysis engine or validated recommendation system has been demonstrated.
- Render Free is current infrastructure; account for sleeping/restarts and avoid assuming always-on operation.

## 13. Development-session handoff protocol

At the start of every new chat/session:
1. Read this file and PROJECT_STATUS.md.
2. Read relevant architecture decisions and changelog.
3. Inspect current branch, latest commits, CI and deployment.
4. State the current milestone, verified completed work, known blockers and one next task.
5. Do not repeat completed steps or ask the user to re-enter known details.
6. Work one step at a time with mobile-friendly instructions.
7. After each task, update status and record commit/test/deployment evidence.
8. Never claim a feature is complete without evidence.

## 14. Current next priority

M0 project-control documentation and M1 reliable FYERS data foundation. First verify the repository's actual implementation and deployment against this plan. Do not begin news or strategy recommendations until the data foundation, timestamps, instrument coverage and tests are reliable.
