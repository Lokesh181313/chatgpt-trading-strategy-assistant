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
- Groww is the selected read-only data adapter, subject to confirmation that the intended private integration, hosting model and data handling comply with its current terms.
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


## 16. Exact trade decision and execution-information ticket

This is a mandatory, high-priority feature. The user should not need to interpret several screens to discover what the system is proposing. Every eligible setup must generate one standardized, plain-language **Manual Trade Ticket**. It is a decision-support instruction, not an order sent to a broker.

### 16.1 First line: the decision

Display one unambiguous headline:
- **ACTION:** BUY / SELL / WAIT FOR TRIGGER / NO TRADE.
- **MARKET:** NIFTY 50 / BANK NIFTY / SENSEX.
- **PRODUCT:** FUTURES or OPTIONS.
- **CONTRACT:** exact exchange-listed symbol/instrument key, expiry, strike and CE/PE where applicable.
- **SETUP STATUS:** READY FOR MANUAL REVIEW / WAIT / INVALIDATED / EXPIRED / NO TRADE.
- **AS OF:** exchange-local timestamp, quote timestamp and data freshness.

Never say “BUY NOW” if the entry trigger has not occurred. If price has moved outside the valid entry zone, mark the plan MISSED / DO NOT CHASE.

### 16.2 Contract selection — answer “which one should I buy?”

For every candidate across the three indices, compare:
- NIFTY vs BANK NIFTY vs SENSEX opportunity quality and data quality.
- Futures vs options suitability for the setup.
- For options: CE/PE, expiry, strike, lot size, LTP, bid, ask, spread, volume, OI, IV and Greeks where reliable.
- Liquidity and expected slippage.
- Theta / IV / expiry risk.
- Why this contract is preferred over the next-best alternative.

Select a single preferred candidate only if it passes every data, liquidity and risk gate. Otherwise show a ranked watchlist or NO TRADE; do not force a “best” pick. Explain that index direction alone does not determine which option contract is suitable.

### 16.3 Exact entry and exit fields

The ticket must display the following in a large, readable layout:
- Underlying reference price.
- Contract LTP and quote time.
- Entry trigger (the event/price condition that must happen).
- Entry price or narrow entry range.
- Entry order suggestion for the user to consider manually (for example, limit near a stated price); do not transmit an order.
- Stop-loss / invalidation price and the condition that invalidates the setup.
- Target 1 and Target 2, with the reason each target is chosen.
- Time stop and setup expiry time.
- Conditions to cancel the idea before entry.
- Conditions to exit early if structure changes.
- “Do not chase” threshold if the price runs away from the entry zone.

For option trades, entry, stop and targets must be expressed in the option premium as well as the corresponding underlying invalidation/target levels when the model can calculate them reliably. Do not confuse index points with option premium points.

### 16.4 Risk, loss and reward calculation

Show both per-lot and proposed-total figures:
- Stop distance in points and rupees.
- Estimated brokerage, taxes/fees, bid-ask spread and slippage assumptions.
- **Estimated maximum planned loss** if stop executes at the assumed price, including costs. Explicitly warn that gaps and slippage can make actual loss larger.
- Gross and net Target 1 / Target 2 profit estimates.
- Risk/reward at Target 1 and Target 2, before and after estimated costs.
- Break-even price after estimated costs.
- Maximum quantity allowed by user risk limit and verified lot size.
- Total capital/margin estimate only when a reliable source provides it; label it as an estimate.
- Risk as a percentage of configured trading capital, if the user has provided that value.

Calculation rules:
- For a linear futures position, gross P&L = (exit price − entry price) × verified quantity for BUY; reverse the sign for SELL.
- For a long option, gross P&L = (exit premium − entry premium) × verified quantity. Short-option calculations must remain disabled unless separately approved and fully risk-modelled; default strategy scope is long CE/PE only.
- Estimated net P&L = gross P&L − applicable estimated costs. Cost schedules must be configurable and date-versioned.
- Planned risk/reward = estimated net reward ÷ estimated net loss at the corresponding target. If net risk is zero/negative, costs are unknown, or reward is not positive, do not show a misleading ratio; block the candidate.
- Quantity = floor(user rupee risk budget ÷ estimated per-lot stop loss including costs), bounded by lot multiples, liquidity, margin and daily/portfolio risk limits. If any required input is missing, quantity = 0 and status = NO TRADE / INCOMPLETE RISK DATA.
- Use official current lot sizes, tick sizes, expiry and instrument metadata. Never hard-code them.
- Show calculation inputs and formula details behind an expandable “How this was calculated” section.

### 16.5 Illustrative ticket layout (not a live signal)

**Decision:** WAIT FOR TRIGGER  
**Index:** BANK NIFTY  
**Product:** Options — long CE or PE only if the verified setup supports it  
**Contract:** Not selected until current option chain, expiry and liquidity are verified  
**Entry:** Pending trigger — no entry price invented  
**Stop loss:** Pending validated contract and structure  
**Target 1 / Target 2:** Pending validated contract and structure  
**Risk per lot:** Not calculated until premium, lot size, spread and costs are known  
**Risk/reward:** Not available — do not estimate without valid inputs  
**Reason:** Live data and contract validation are required before a responsible recommendation.

### 16.6 Three-index opportunity comparison

The home screen should include a comparison table/card:
- Index
- Regime and bias
- Setup direction
- Product/contract candidate
- Entry status
- Net planned R:R
- Estimated rupee risk per lot
- Liquidity/data quality
- Setup expiry / last updated

Sort eligible opportunities by a transparent, documented quality/risk framework, not by an uncalibrated “win probability.” A lower-risk, liquid opportunity may be preferred over a higher-scoring but poorly executable setup. If no index passes, show **NO VALID SETUP ACROSS ALL THREE INDICES**.

### 16.7 Post-trade review and execution reconciliation

After a user manually executes or skips a ticket, let them record:
- Taken / skipped / cancelled.
- Actual contract and quantity.
- Actual entry and exit prices, timestamps and charges.
- Partial exits, slippage and reason for early exit.
- Whether stop/targets were followed.
- Realized gross and net P&L and realized R multiple.

Never claim that an order was placed or filled. Only label execution as confirmed if the user records it or a permitted read-only broker source confirms it. The app itself remains incapable of order placement, modification or cancellation.

### 16.8 Ticket quality gates

A ticket must be blocked or downgraded to WAIT / NO TRADE when:
- The feed is stale, delayed beyond configured tolerance, disconnected or missing a required field.
- The current contract cannot be matched unambiguously to the official instrument master.
- Bid/ask or liquidity is insufficient.
- Lot size, tick size, expiry or transaction costs are unknown.
- Stop placement is structurally invalid or the stop distance makes position sizing zero.
- Net reward/risk fails the configured minimum.
- Daily loss, open risk or trade-count limit is breached.
- The entry trigger has not occurred, has already expired, or price has moved beyond the chase threshold.
- A high-impact event or expiry condition breaches configured policy.
- The setup has contradictory evidence or fails its validated strategy rules.

**Usability rule:** the user should be able to read the action, selected index/contract, entry, stop, targets, rupee risk and reward/risk ratio in one glance. All assumptions, evidence and calculations must be expandable below it.


## 17. Continuous opportunity scanner, entry timing and daily trade discipline

The application should continuously monitor the three supported indices during valid exchange sessions and identify high-quality opportunities. Continuous analysis does **not** mean continuous trading. The system must be comfortable waiting for hours and returning NO TRADE.

### 17.1 Daily trade objective — a ceiling, never a quota

- Configure a preferred daily activity range of 2–3 trades, with **3 as the default maximum**, subject to the user's risk settings.
- This is not a target that the engine must fill. Never lower quality filters, invent signals or force another trade to reach the count.
- Zero trades is a valid and sometimes best outcome. One valid trade is enough when only one setup qualifies.
- Count only user-confirmed executed trades toward the daily count; separately track signals, skipped setups and cancelled ideas.
- Stop presenting new entry candidates when the configured daily trade limit or daily loss limit is reached. Continue to show market context and risk status.
- Allow the user to configure a lower limit, including 1 or 2 trades. Do not allow the application to override the user's limit.

### 17.2 Continuous scanner and setup lifecycle

Monitor NIFTY 50, BANK NIFTY and SENSEX, their eligible futures and long-option candidates using validated live data. Re-evaluate when a new completed candle, material quote update, volatility change, liquidity change or event-risk update arrives.

Every setup must move through explicit states:
1. **SCANNING** — looking for a rule-defined pattern; no trade suggestion.
2. **DEVELOPING** — early evidence exists but confirmation is incomplete.
3. **WATCH** — a potential setup is near its trigger; show the exact condition to watch.
4. **READY FOR MANUAL REVIEW** — all strategy, data, liquidity and risk gates pass and the entry trigger is satisfied.
5. **MISSED / DO NOT CHASE** — price has moved beyond the valid entry zone or the risk/reward has deteriorated.
6. **INVALIDATED** — the structural or strategy invalidation condition occurred.
7. **EXPIRED** — the setup's time window ended.
8. **NO TRADE** — no eligible setup or a blocking risk/data condition exists.

Record state transitions with timestamp, underlying price, contract quote, strategy version and the reason for the transition. Do not repeatedly notify the user about an unchanged setup.

### 17.3 Entry-timing engine — wait for evidence, not prediction

For each strategy, define measurable trigger rules before testing it. Depending on the strategy, confirmation may require:
- A completed candle close beyond or back inside a documented level.
- A retest and hold/rejection of the breakout or reclaimed level.
- A confirmed BOS/CHOCH or liquidity sweep, not a still-forming candle.
- VWAP reclaim/rejection or opening-range confirmation.
- Volume/participation confirmation, only where reliable data exists.
- Acceptable volatility, bid-ask spread, option liquidity and contract behaviour.
- A valid stop location and positive net reward/risk after estimated costs.

Show the user:
- What has already happened.
- What exact event/price must happen next.
- Whether confirmation is based on a completed candle or live developing candle.
- The valid entry zone and its expiry.
- The maximum acceptable chase price.
- Why the entry is considered timely and what evidence would cancel it.

Never call an entry “perfect.” Describe it as a rule-qualified entry with uncertainty. Do not anticipate a trigger or use future candle information. If the price gaps through the entry, the stop distance expands, or the net reward/risk falls below the configured threshold, cancel the idea rather than chase.

### 17.4 Explicit NO-TRADE checklist

Return **NO TRADE** or **WAIT** when one or more blocking conditions apply:
- Market is closed, in an unverified session, or in a special session not supported by the calendar.
- Live feed is disconnected, stale, delayed beyond tolerance, incomplete or inconsistent.
- No strategy setup has completed its required confirmation.
- The price is between levels with no defined edge, or the market is choppy/whipsawing for the selected strategy.
- Volatility is abnormally low for the setup or too high for the configured risk policy.
- Spread is too wide, depth/liquidity is inadequate, or slippage estimate is unreliable.
- Option premium, Greeks, expiry, lot size or instrument identity cannot be verified.
- Entry has moved outside the allowed zone or the setup has expired.
- Stop cannot be placed at a valid structural level within the user's risk budget.
- Net reward/risk after costs is below the configured minimum.
- Daily/weekly loss limit, maximum open risk, consecutive-loss cooldown or daily trade cap has been reached.
- A scheduled high-impact event or expiry-related condition falls inside a configured restricted window.
- Conflicting timeframes or evidence make the strategy's required conditions fail.
- The strategy has not passed the required backtest, walk-forward and paper-trading validation for that instrument/regime.

The UI must name the actual blocking reason(s), not just display a generic red warning. Distinguish hard blockers from caution flags. A caution flag cannot silently override a hard blocker.

### 17.5 Session and time-of-day research

- Analyse performance by time-of-day and market phase using historical data; do not assume a particular opening or closing period is always best.
- Configure strategy-specific eligible time windows only after out-of-sample validation.
- Include opening volatility, lunch-period liquidity changes, closing activity, expiry sessions and scheduled-event windows as research categories.
- Display the next scheduled review/check time for a WATCH setup, but do not promise that a signal will appear.
- Respect exchange holidays, special sessions and daylight/timezone handling; use Asia/Kolkata.

### 17.6 Quality and outcome feedback loop

- Log every eligible, rejected, missed and taken setup so the system can measure false positives and missed opportunities, not only winning trades.
- Evaluate results by strategy, index, product, time window, volatility regime, expiry proximity and market condition.
- Use realistic spreads, slippage, charges and missed-fill assumptions in replay and backtests.
- Review whether 2–3 trades/day is supported by the evidence; reduce the cap or frequency if more trades degrade expectancy or increase drawdown.
- Do not optimise for trade count, win rate alone or visually attractive historical entries. Prioritise net expectancy, drawdown, tail risk and rule adherence.
- Do not claim that continuous scanning improves profitability until measured in out-of-sample and forward paper-trading results.


## 18. Professional trading-desk decision framework

### 18.1 Design philosophy

The application should reproduce a disciplined, evidence-led decision process commonly used in professional discretionary and systematic trading. It must not claim to know secret methods used by famous or "legendary" traders, copy an individual's trades, or imply that any named trader's returns can be replicated. The goal is to encode observable, testable practices: preparation, market-context assessment, a defined setup, confirmation, risk-first sizing, execution discipline and post-trade review.

The current repository's SMC concepts are a starting strategy module, not a complete professional trading system. CHOCH, BOS, order blocks, FVGs, sweeps, candle confirmations and the existing confluence score must each be validated for the target Indian index instruments and timeframes. The existing 70-point threshold is a rule threshold, not a 70% win probability or proof of edge.

### 18.2 The professional decision sequence

For every candidate, the engine must follow this sequence and preserve the evidence behind each decision:

1. **Prepare:** verify market session, instrument master, data freshness, scheduled events, current volatility and daily risk state.
2. **Understand context:** classify trend, range, transition or volatility expansion; identify higher-timeframe structure, important prior-session levels and likely liquidity areas.
3. **Form a thesis:** state bullish, bearish or neutral bias and the evidence supporting it. State what would disprove the thesis.
4. **Identify a location:** wait for price to reach a pre-defined level/zone such as previous day high/low, opening range, VWAP, confirmed swing, order block or FVG. A location alone is not an entry.
5. **Require a trigger:** use a strategy-specific, testable confirmation such as a completed-candle structure break, sweep-and-reclaim, retest/hold, rejection or breakout-and-retest. Distinguish a completed candle from a forming candle.
6. **Choose the instrument:** compare NIFTY, BANK NIFTY and SENSEX; then compare futures with eligible long CE/PE contracts. Select only a liquid, verified contract whose premium behaviour, spread, expiry and risk fit the setup.
7. **Plan the trade before entry:** define entry zone, stop/invalidation, target logic, time stop, cancellation rule, no-chase level, quantity and estimated net costs.
8. **Check the asymmetry:** calculate net reward versus net risk after estimated costs. Reject trades where the expected reward does not justify the risk under the tested strategy rules.
9. **Wait and act manually:** show READY FOR MANUAL REVIEW only when the trigger and all gates are satisfied. The user decides and executes in the broker app; the application never transmits an order.
10. **Manage and review:** show the pre-defined management plan, record the user's actual fills and exits, then compare actual behaviour with the original thesis and rules.

### 18.3 Strategy playbooks, not one magic indicator

Create separate, versioned playbooks. Each playbook must specify eligible market regimes, instruments, timeframes, setup conditions, entry trigger, invalidation, target method, time stop, no-trade conditions and cost assumptions.

Initial research playbooks:
- **Trend continuation:** higher-timeframe directional structure, pullback to a pre-defined value/structure area, then lower-timeframe continuation confirmation.
- **Liquidity sweep and reversal:** price takes a meaningful prior high/low or session level, then closes back through the level and confirms a structural shift; do not treat every wick as a valid sweep.
- **Breakout and retest:** a completed close beyond a defined range/level, adequate participation and a successful retest; reject weak breakouts that immediately return into the range.
- **VWAP reclaim/rejection:** only when the regime and historical testing support the setup; define the exact reclaim/rejection and invalidation rules.
- **Opening-range setup:** define the opening range from the official exchange session, then test breakout, failed-breakout and retest variants separately.
- **Range mean reversion:** only in a validated range regime, with defined range boundaries and a hard invalidation if the range breaks.
- **SMC confluence setup:** combine structure, OB/FVG and liquidity evidence only with explicit rules; avoid double-counting correlated signals.

No playbook becomes live-eligible merely because it sounds professional. It must pass historical, out-of-sample, walk-forward and forward paper-trading evaluation with realistic Indian-market costs and contract changes.

### 18.4 Evidence hierarchy and conflict handling

- Instrument identity, exchange session, quote freshness, spread and contract metadata are hard data gates.
- Higher-timeframe context informs direction but does not override a failed lower-timeframe trigger.
- A sweep, order block, FVG, indicator or candle pattern in isolation is not sufficient.
- Independent confirmations should be distinguished from correlated descriptions of the same price movement; do not count the same evidence several times.
- When timeframes conflict, show the conflict and wait unless a specific, separately tested countertrend playbook applies.
- A confluence score may summarise rule completion, but it must expose components and cannot be described as probability.
- If evidence is incomplete, ambiguous or unavailable, downgrade to WATCH or NO TRADE.

### 18.5 Professional risk and execution discipline

Before a setup can become READY FOR MANUAL REVIEW, the application must verify:
- User-configured risk budget and remaining daily/weekly loss allowance.
- Verified lot size, tick size, expiry and contract identity.
- Stop distance and estimated per-lot loss including charges, spread and slippage.
- Position quantity rounded to valid lot multiples and within risk, liquidity and margin constraints.
- Net reward/risk at each target against the playbook's validated minimum.
- No active cooldown, trade cap, event restriction or portfolio-risk breach.

The system must never encourage increasing size after a loss, moving a stop farther away to avoid taking a loss, averaging down, chasing a missed entry or taking a marginal trade to meet the daily 2–3 trade preference. A stop is a planned exit level, not a guaranteed fill. Actual losses can exceed the estimate due to gaps and slippage.

### 18.6 The application must explain its thinking

Every decision should include a compact, plain-language explanation:
- **Market context:** what kind of market is this?
- **Thesis:** what direction is favoured, and why?
- **Location:** what important price area is being watched?
- **Trigger:** what exactly must happen before entry?
- **Contract choice:** why this index and this futures/option contract?
- **Risk:** where is the idea wrong, how much could be lost, and what are the targets?
- **Opposing evidence:** what argues against the trade?
- **Decision:** READY FOR MANUAL REVIEW, WATCH, MISSED / DO NOT CHASE, INVALIDATED or NO TRADE.

Show facts, calculated metrics, assumptions and interpretation as separate fields. Link each technical claim to source candles/quotes and the strategy rule that generated it. Never fabricate institutional activity, "smart money" intent, order flow, news, probability or a trader's supposed rationale from price alone.

### 18.7 Learning loop and strategy governance

- Keep a versioned record of each playbook and every rule/parameter change.
- Log all qualified, rejected, missed, skipped and user-taken setups to prevent cherry-picking winners.
- Evaluate net expectancy, average R, profit factor, drawdown, tail losses, slippage and rule adherence by instrument, regime, time window and setup family.
- Compare strategy performance with a no-trade baseline and simple benchmarks.
- Require independent review after material rule changes; never tune a strategy on the final holdout set.
- Disable or downgrade a playbook when forward performance materially deteriorates or data quality changes.
- Do not let the system rewrite its own live rules from a small number of recent wins/losses. Any proposed change must be researched, tested, versioned and approved before use.


## 19. Trading knowledge library — books, practitioners and public research

### 19.1 Purpose and source discipline

Build an internal, searchable research library of trading methods, risk principles, psychology, market structure, execution and strategy evaluation. The library is for learning and hypothesis generation; it is not a source of unverified live signals.

Use lawfully available material: public educational articles, exchange/market-education resources, public interviews, research papers, publisher-authorised excerpts, user-owned materials where permitted, and original notes/summaries. Do not scrape paywalled websites, bypass access controls, reproduce entire copyrighted books, or store unauthorised copies. For copyrighted books, record bibliographic metadata and create brief original summaries of ideas; link to legitimate sources. Respect licences and terms.

Every research note must identify:
- Author / practitioner and title or source.
- Publisher or issuing organisation, publication date and URL/edition where available.
- The exact principle or method described, in original concise wording.
- Whether the claim is a documented method, an interview anecdote, a secondary-source interpretation or an application hypothesis.
- Relevant market, asset class, timeframe and historical context.
- What is unknown, disputed or not transferable to Indian index derivatives.
- Proposed test specification, version and test status.
- Citation / source reference and review date.

Never state that a famous trader used a method unless a reliable source supports the attribution. Never imply that the method made them profitable solely because it appears in a book or interview.

### 19.2 Initial research catalogue

Use these works as a starting reading and research catalogue, not as an endorsement or guarantee:
- Jack D. Schwager — *Market Wizards* and related interviews: extract process, risk control, preparation, adaptability and differences between trader approaches; separate anecdotes from testable rules.
- Mark Douglas — *Trading in the Zone*: translate discipline, uncertainty, consistency and execution psychology into pre-trade checklists and journal questions, not market-direction signals.
- Edwin Lefèvre — *Reminiscences of a Stock Operator*: study patience, trend participation, avoiding impulsive trades and the danger of acting on tips; treat historical narrative as context, not a mechanical system.
- John J. Murphy — *Technical Analysis of the Financial Markets*: research trend, chart structure, support/resistance, volume, momentum and intermarket context.
- Alexander Elder — *Trading for a Living*: research the interaction of market analysis, trading psychology and money management; validate each indicator/setup independently.
- Van K. Tharp — *Trade Your Way to Financial Freedom*: research expectancy, position sizing, risk units and system design; do not copy any sample risk percentage without user-specific policy and testing.
- Curtis Faith / Richard Dennis and the Turtle system literature: research systematic breakout rules, volatility-based sizing, pyramiding rules as historical material, and strict risk controls. Pyramiding must not be enabled in the initial product.
- Michael Covel — *Trend Following*: research diversified trend-following principles, systematic entries/exits and the distribution of many small losses versus occasional large trends.
- Perry J. Kaufman — *Trading Systems and Methods*: research systematic strategy families, parameter robustness and evaluation methods.
- John F. Carter — *Mastering the Trade*: research intraday setup hypotheses and execution planning; validate each pattern on Indian index data.
- Thomas N. Bulkowski — *Encyclopedia of Chart Patterns*: use pattern definitions as hypotheses and independently test occurrence, failure rate and conditional outcomes.
- Richard Wyckoff's published work and later educational interpretations: research accumulation/distribution, cause/effect, effort versus result and price-volume behaviour; label interpretation differences and avoid claiming access to hidden institutional intent.

This catalogue is expandable. New books, interviews and studies enter the library only with source metadata, provenance and a clear separation between source claim and our interpretation.

### 19.3 Strategy families to extract and test

The research engine should classify methods into reusable families, including:
- Trend following: moving-average trend filters, channel breakouts, volatility breakouts, pullback continuation and trailing exits.
- Momentum: relative strength, rate-of-change and momentum confirmation.
- Breakout: range, opening-range, volatility contraction/expansion, breakout retest and failed breakout.
- Mean reversion: range extremes, deviation from VWAP/mean and overextension; enabled only in a validated range regime.
- Market structure / price action: support-resistance, swing structure, BOS/CHOCH, trendlines, chart patterns and retests.
- Volume and participation: price-volume confirmation, relative volume, breadth and open-interest context where reliable and meaningful.
- Options-specific research: long-premium directional setups, delta/theta/IV sensitivity, volatility expansion/contraction, expiry effects, spread/liquidity and scenario analysis. Do not infer option profitability from an underlying-only signal.
- Risk and portfolio methods: fixed-fractional sizing, volatility-based sizing, risk units, drawdown limits, correlation/exposure controls and trade-frequency discipline.
- Psychology and process: pre-commitment, rule adherence, cooldowns, avoiding FOMO/revenge trading, planned exits and structured review.

### 19.4 Regime-aware strategy selector

Classify market conditions with measurable, testable features such as trend strength, realised volatility, range compression/expansion, directional persistence, breadth and liquidity. Use the classification to select which already-validated playbooks are eligible:
- Strong, persistent trend: evaluate trend-following / pullback-continuation playbooks.
- Compression followed by confirmed expansion: evaluate breakout playbooks.
- Stable, well-defined range: evaluate mean-reversion playbooks.
- Transition, conflicting or uncertain regime: reduce eligible playbooks or return NO TRADE.

Do not hard-code universal thresholds from a book or article. Estimate thresholds on training data, freeze them before out-of-sample testing, and monitor regime-classification errors. The regime selector can return NO TRADE.

### 19.5 From reading to a tested playbook

For each extracted idea:
1. Capture source and provenance.
2. Write an original, unambiguous hypothesis.
3. Define objective inputs, setup, trigger, invalidation, exit, timeframe and eligible instruments.
4. Define what would falsify the hypothesis.
5. Test on point-in-time historical data with Indian-market contract rules and realistic costs.
6. Use chronological train/validation/test splits and walk-forward analysis.
7. Report sample size, dates, regimes, net expectancy, average R, profit factor, drawdown, tail loss, slippage sensitivity and uncertainty.
8. Forward-test in paper mode.
9. Approve, revise or reject the playbook with a versioned decision record.

No strategy is promoted because it comes from a famous name, a compelling story, a high backtest win rate alone or a small sample. Avoid look-ahead bias, survivorship bias, data snooping and repeated parameter tuning on the holdout set.

### 19.6 Knowledge-to-decision traceability

When the app recommends or rejects a setup, it may identify the relevant playbook and research note. It must show the actual rule and current market evidence, not simply cite a famous trader's name as justification. A book or article cannot override live data-quality gates, user risk limits or a NO TRADE condition.


## 20. Derivative contract metadata validation

Before any options/futures decision workflow, normalize the underlying (NIFTY, BANKNIFTY, SENSEX), product (FUT/OPT), option right (CE/PE), strike (options only), expiry, exchange, trading symbol, provider instrument token, lot size, tick size, source and metadata timestamp. Never hardcode or infer lot sizes, strike intervals, expiry weekdays or active contracts. Obtain them from a current, permitted and verified instrument master. Reject incomplete or internally inconsistent metadata. A structurally valid record is not proof that a contract is active, liquid, tradable or suitable; quote freshness, market status, spreads, depth and exchange rules require separate checks. The contract-validation endpoint is metadata-only and cannot authorize a trade.


## 21. Groww instrument CSV ingestion foundation

The official Groww instrument CSV documents exchange, exchange token, trading symbol, Groww symbol, instrument type, segment, underlying, expiry, strike, lot size, tick size and buy/sell availability flags. The application now has a parser for caller-supplied CSV content, restricted to NIFTY, BANKNIFTY and SENSEX F&O rows. It records the caller-supplied retrieval timestamp and validates required columns and row metadata. This is only a parsing foundation: it does not fetch the CSV, prove the source file is authentic or fresh, confirm a contract is active today, or authorize a trade. Actual download, refresh scheduling, file integrity, expiry/calendar checks and live quote checks remain separate work.
