# Master Product Roadmap — Indian Market Intelligence (Read-Only)

**Status:** Living source of truth. Update this file whenever scope, architecture, acceptance criteria, or delivery status changes.

## 1. Product mission and non-negotiable rules

Build a disciplined Indian-market research and decision-support platform that combines verified market data, company/fundamentals research, dated news and filings, technical/volume behaviour, derivatives positioning, risk controls, and explainable alerts.

- Read-only broker integration. No order placement, modification, or cancellation.
- No automatic execution. A recommendation is a research alert, not an instruction.
- No promised or engineered 80%, 90%, or 100% win rate. Measure out-of-sample results after costs; report uncertainty and sample size.
- If required data is missing, stale, conflicting, or an entry/risk rule fails: **NO TRADE / NO ALERT**.
- Keep Groww untouched unless the owner explicitly authorizes a specific change. FYERS is the current primary integration.
- Never expose credentials, access tokens, service-account JSON, or encryption keys.
- Do not label a REST snapshot as live. Live requires authenticated stream connectivity plus an actual tick with a trustworthy exchange timestamp and freshness check.
- Keep free-tier constraints visible. Do not add paid services or upgrade plans without approval.


## 1A. Selectivity-first mandate (owner requirement, 2026-12-13)

The system optimizes for selectivity and capital preservation, not number of trades or alerts.

- Daily eligible trade count is variable: zero, one, two, three, or more only when each independent candidate passes every mandatory gate. There is no daily trade quota or target.
- Zero qualified setups is a successful system outcome: show **NO TRADE TODAY**, explain which gates failed, and do not manufacture a candidate.
- One genuinely strong setup is sufficient; multiple setups are allowed only when each independently passes and combined portfolio/sector/correlation risk remains within limits.
- Do not lower thresholds late in the session, after missed trades, after a loss, or to satisfy a daily activity expectation.
- A setup may be "watching" or "forming" but is not "entry triggered" until the predefined trigger occurs on valid, fresh data.
- "Perfect trade" is not a measurable or promiseable state. Use "qualified setup" with explicit evidence, risk and invalidation. Even a qualified setup can lose or gap through a stop.
- No trade is guaranteed loss-free. The objective is to avoid preventable losses, cap planned risk, and reject poor reward-to-risk setups. Disclose residual gap, slippage, liquidity and event risks.
- Separate trading from investing. Long-term stock/fund candidates must pass a distinct investment thesis, valuation, quality, risk, time-horizon and diversification review. Do not force a daily investment purchase.
- Recommendations must be ranked by evidence quality and expected net payoff/risk, not by excitement, headline tone or raw technical score. Never present a confluence score as a win probability.
- The user may choose to act on or ignore any research alert. App remains read-only; no orders are placed.

### Mandatory trade qualification gates

1. Instrument, exchange, segment, expiry/lot size and tradability verified.
2. Market data is authenticated, fresh, complete enough for the strategy and correctly timestamped.
3. Market regime and sector context are suitable for the setup.
4. Catalyst/news facts are verified when the thesis relies on an event; otherwise state that the setup is purely technical/fundamental.
5. Price structure and participation confirm the thesis; no headline-only entry.
6. A precise trigger, invalidation, stop, target, time stop and exit plan are defined.
7. Net reward/risk remains acceptable after realistic costs, spread and slippage.
8. Position size and total portfolio exposure satisfy the approved risk budget.
9. No unresolved event, liquidity, volatility, data-quality or concentration veto applies.
10. If any mandatory gate fails or is unknown, decision is **NO TRADE** or **WAIT**, not BUY.

### Investment qualification gates

1. Scheme/security identity, data source and reporting dates verified.
2. Business/fund quality and durable thesis supported by dated evidence.
3. Financial strength, valuation, governance, risk and major downside scenarios reviewed.
4. Long-term return/risk, drawdown, benchmark, costs and portfolio overlap assessed.
5. Investment horizon, liquidity needs, diversification and concentration fit assessed.
6. Thesis invalidation and review triggers documented.
7. If evidence or valuation is not compelling, decision is **WATCH / WAIT**, not INVEST.

## 2. Scope: asset classes are separate workflows

1. **Cash equities (NSE/BSE):** universe discovery, liquidity/quality filters, corporate actions, fundamentals, news, technicals, market breadth, event risk, and trade plans.
2. **Index and stock futures:** expiry/contract master, lot size, rollover, basis, open interest, volume, margin/risk assumptions, and futures-specific execution constraints.
3. **Options:** expiry/strike/lot-size master, chain snapshots, OI and OI change, IV, Greeks, bid/ask spread and liquidity, underlying confirmation, volatility/event risk, defined-risk strategy analysis. Never choose an option from OI or Greeks alone.
4. **Mutual funds:** long-horizon investment research, scheme category/benchmark, rolling returns, drawdown, expense ratio, AUM, portfolio concentration, manager tenure, risk, consistency and suitability. This is not an intraday trading signal.

Coverage is not “all Indian markets” until exchange segments, instruments, entitlements, symbol masters, historical data, and data-quality checks are individually verified. Display coverage and exclusions explicitly.

## 3. Evidence model and decision pipeline

Every candidate moves through ordered gates; a failed gate blocks a trade idea.

1. **Data integrity:** symbol identity, exchange/segment, corporate-action adjustment, timestamp, source, freshness, completeness, duplicates and outlier checks.
2. **Market regime:** index trend/volatility, advance-decline breadth, sector strength, India VIX where licensed/available, gaps, event calendar and liquidity regime.
3. **News and event intelligence:** ingest dated source items; retain original URL, publisher, published time, observed time, affected entities, event type, direction hypothesis, confidence, novelty and corroboration. Separate facts from inference. Detect duplicates and recycled stories. Track revisions.
4. **Impact verification:** compare the news timestamp with price/volume/volatility/sector/index behaviour before and after publication; use event windows and a suitable benchmark. Do not assume a headline caused a move. Flag confounders and market-wide moves.
5. **Fundamental/quality context:** financial statements, growth, margins, leverage, cash flow, valuation, governance, ownership/shareholding and corporate actions, using dated primary sources where possible.
6. **Technical structure:** multi-timeframe trend, market structure, support/resistance, completed-candle breakouts, EMA alignment, RSI, ATR, VWAP where intraday data is reliable, relative volume, gap behaviour and volatility contraction/expansion.
7. **Participation/derivatives:** delivery/volume, relative volume, block/bulk deals and institutional flow only where authoritative data is available; futures basis/OI and options OI/Greeks with liquidity and timestamp controls.
8. **Setup and trigger:** explicit thesis, entry trigger, invalidation, stop, target(s), reward/risk after costs, time horizon, position size and expiry/event risks.
9. **Portfolio/risk gate:** per-trade and daily loss limits, correlated exposure, sector concentration, liquidity, gap risk, maximum open ideas and cooldown after losses.
10. **Decision:** WATCH / SETUP FORMING / ENTRY TRIGGERED (paper-only) / NO TRADE / INVALIDATED / EXIT REVIEW. Never convert a score into a win probability.
11. **Audit and learning:** persist input snapshots, source citations, rule versions, timestamps, alert decisions, hypothetical fills, slippage, fees/taxes assumptions, exits and outcomes. Keep rejected candidates to measure selectivity and missed opportunities.

## 4. News history and real-time handling

- Do not use one arbitrary lookback for every story. Store a long searchable archive when licensing and storage permit; use **90 days** as an initial active context window for recent developments and **5 months** as an initial research/event-study window. Long-term company events, results, guidance, regulatory changes, litigation and structural changes require older history and primary filings.
- Intraday breaking-news monitoring must be a separate low-latency path from slower daily newspaper/website research.
- Prefer primary sources: NSE/BSE corporate announcements and filings, company investor-relations releases, SEBI, RBI, government ministries and official data. Reputable newspapers and financial publishers add context, not substitute for filings.
- Every item needs published_at, first_seen_at, updated_at, source, URL, entity mapping, event category and confidence. Preserve timezone and original text/hash for audit.
- A headline arriving now is not automatically tradable. Require corroboration where possible, verify whether it is new/price-sensitive, then test actual market response using timestamped trades/quotes/volume and benchmark/sector comparisons.
- Respect publisher terms, robots/licensing, API terms and copyright. Do not scrape paywalled newspapers or republish full articles without permission. Store metadata, short permitted excerpts and concise summaries with links.
- If publication time or market timestamp is unknown, mark impact timing **UNVERIFIED** and suppress urgent alerts.

## 5. Strategy research and validation standards

- Build a small set of transparent, testable strategy families (trend pullback, range breakout with relative-volume confirmation, mean reversion only in suitable regimes, event-driven continuation after verified news, and defined-risk options structures).
- Write exact entry, exit, stop, sizing, time-stop, no-trade and regime rules before backtesting.
- Use point-in-time data; avoid look-ahead, survivorship and selection bias. Separate train/validation/test periods; use walk-forward and out-of-sample testing.
- Include brokerage, exchange charges, taxes, GST, STT, stamp duty, slippage, spread, impact, lot sizes, partial fills and realistic liquidity. For options include expiry/IV/skew and spread assumptions.
- Report trade count, win rate with confidence interval, average win/loss, expectancy, profit factor, net P/L, max drawdown, tail loss, exposure, turnover, missed signals and performance by regime. A small sample or a high win rate with large losses is not acceptable.
- Paper-trade prospectively before any real-money use. No “perfect entry” exists; the system should be selective and comfortable returning NO TRADE.

## 6. Current implementation — verified from repository review (2026-12-13)

Implemented foundations:
- FastAPI read-only backend; FYERS and Groww REST adapters for selected quotes/OHLC/history; FYERS option-chain endpoint/client.
- Official instrument-master refresh/search foundation for supported provider masters.
- Technical scanner for caller-supplied candles and bounded universe pages; EMA20/50, ATR14, RSI14, relative volume and prior-range breakout/breakdown.
- Rotating historical scanner, scan history and historical review alerts.
- FYERS/Groww streaming adapter foundation and Android FYERS start/stop/status controls.
- Firebase-authenticated device registration and private notification preference/outbox foundation.
- Neon-backed encrypted FYERS OAuth token storage.
- Android client exists in a separate app directory/repository tree as documented in project.

Known gaps (do not describe as completed):
- No verified full-market coverage or continuous all-symbol live feed.
- No verified authenticated FYERS live WebSocket tick in production yet; current status last checked was STOPPED, socket false, first tick false, zero symbols.
- Current market and options screens explicitly show REST SNAPSHOT / NOT LIVE and freshness UNKNOWN.
- Current technical score is a confluence score, not a probability; scanner does not include news, fundamentals, breadth or derivatives confirmation.
- Background scanner is disabled; Render Free can sleep/restart and local in-process/SQLite state is not durable without a supported persistent store.
- News ingestion, publisher/source licensing, entity resolution, event impact studies and real-time news-to-market correlation are not implemented.
- Push delivery is not end-to-end verified; no automated live-news alert pipeline is verified.
- Futures and mutual-fund research workflows are not implemented/verified end-to-end.
- Strategy backtesting, point-in-time data, transaction-cost model, paper-trade ledger and performance dashboard are not yet complete.
- Provider entitlements, exchange coverage, data timestamps, complete symbol mapping and alert latency need verification.

## 7. Delivery phases and acceptance gates

### Phase 0 — Baseline, safety and product contract
- Inventory every endpoint, screen, database, scheduled process, test, secret/config requirement and provider capability.
- Add this roadmap as the canonical scope; maintain a feature/acceptance matrix and architecture/data-flow diagrams.
- Confirm backups, persistence, free-tier limits, service sleep/restart behaviour, logs and health checks.
- Acceptance: no secrets in code/logs; order execution absent/disabled; Groww remains untouched; tests pass; deployment health verified.

### Phase 1 — Data foundation and coverage truth
- Normalize instrument master and asset types; validate NSE/BSE cash, index, futures, options and mutual-fund data separately.
- Add source, timestamp, freshness, entitlement, completeness and coverage metadata to every dataset and screen.
- Persist normalized candles/snapshots and corporate-action/reference data safely.
- Acceptance: coverage report lists exact segments/instruments supported, unsupported and stale; no “all market” claim without evidence.

### Phase 2 — Market data reliability
- Verify FYERS authentication and WebSocket on a valid exchange session with a real tick, timestamp, reconnect, heartbeat and stale-feed tests.
- Add controlled subscriptions/rotation within verified plan limits; handle rate limits and Render lifecycle.
- Separate socket-connected, tick-received, fresh, stale and disconnected states.
- Acceptance: repeatable end-to-end test with recorded evidence; no false LIVE status; graceful stop/reconnect; no Groww activity.

### Phase 3 — News and corporate-event intelligence
- Choose permitted sources/APIs and publisher licensing; implement polling/stream ingestion, deduplication, entity mapping, event taxonomy, sentiment/stance with evidence and source links.
- Include official exchange filings, company releases, SEBI/RBI and government releases before secondary commentary.
- Build historical archive and 90-day active context / 5-month initial event-study window; support older structural events.
- Acceptance: each alert is traceable to source and times; duplicates/revisions handled; unknown times and unverified facts suppress urgent alerts.

### Phase 4 — News-to-market impact engine
- Join news events to timestamped price, volume, volatility, sector and index data.
- Calculate pre/post event returns, relative volume, abnormal returns versus benchmark, spread/liquidity and persistence/reversal.
- Label correlation as correlation, not causation; identify confounders and delayed/anticipated news.
- Acceptance: replayable event studies with audit trail; no headline-only trade recommendations.

### Phase 5 — Institutional research and strategy engine
- Add fundamentals/quality/valuation and technical multi-timeframe analysis, breadth, sector rotation, futures/options positioning and liquidity.
- Implement transparent strategy rules with setup, trigger, invalidation, risk sizing, costs and no-trade gates.
- Keep separate decision models for equities, futures, options and mutual funds.
- Acceptance: every recommendation explains evidence, missing evidence, risk, expiry/horizon and why rejected alternatives failed.

### Phase 6 — Backtest and paper-trade laboratory
- Build point-in-time backtesting, walk-forward validation, realistic cost/slippage models and a durable paper-trade ledger.
- Record every candidate, including no-trades, and compare strategies/regimes.
- Acceptance: out-of-sample results with adequate sample size and confidence intervals; no strategy promoted based only on in-sample win rate.

### Phase 7 — Private alerts and Android experience
- Deliver user-specific alerts with source links, urgency, confidence, freshness, impacted instruments, evidence, entry trigger, invalidation and risk.
- Add quiet hours, cooldowns, deduplication, alert acknowledgements and audit history.
- Acceptance: end-to-end Android push test; retries/idempotency; alert arrives only when all data and risk gates pass.

### Phase 8 — Operations, monitoring and controlled expansion
- Monitor uptime, data gaps, source latency, feed health, rate limits, storage, costs, false alerts and model drift.
- Expand universe/asset coverage only after each segment passes its acceptance suite.
- Acceptance: documented runbooks, rollback path, backup/restore test and periodic strategy review.

## 8. Immediate next engineering tasks

1. Finish a code-level baseline inventory and map existing endpoints/screens/modules to the phases above.
2. Add a machine-readable feature status/acceptance checklist so progress survives chat changes.
3. Add a common data-quality envelope (provider, exchange, segment, symbol, source_time, received_time, freshness, entitlement, source_id, warnings) without breaking existing APIs.
4. Add tests for stale/unknown timestamps, missing entitlements, market holidays, duplicate news, symbol resolution, and no-trade gates.
5. Only after baseline tests, implement the first missing vertical slice: official-source corporate-announcement/news ingestion → entity mapping → event record → market-response correlation → explainable review alert. Do not enable unattended live execution.

## 9. Change-control and progress log

For each task record: date, phase, files changed, tests run, deployment result, evidence, known limitations, next task and any user approval required. Never silently change scope or enable paid services, new data vendors, broadcast notifications, or trading execution.
