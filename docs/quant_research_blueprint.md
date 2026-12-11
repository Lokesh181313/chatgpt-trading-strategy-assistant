# Quant Research Blueprint — India Index F&O Assistant

## Mission

Build a research-grade, decision-support assistant for NIFTY 50, BANK NIFTY and SENSEX futures and options. It must help the user make informed manual decisions. It must never place, modify or cancel orders.

The goal is not to promise an extraordinary win rate. The goal is to produce repeatable, measurable decisions with controlled downside and evidence that survives out-of-sample testing.

## Non-negotiable principles

1. **No guaranteed returns or win rate.** A confluence score is not a probability of profit. A model probability may be shown only after calibration against an adequately sized, representative, out-of-sample dataset, with calibration error and sample size disclosed.
2. **No-trade is a valid output.** Missing, stale, conflicting or low-quality data must result in NO TRADE / DATA UNAVAILABLE, never a guessed setup.
3. **Manual execution only.** No broker order endpoints, order-placement actions, order modification, cancellation, or automated execution.
4. **Risk before reward.** Every candidate must include invalidation, rupee risk per lot, quantity assumptions, estimated costs and slippage, and portfolio/day risk checks. Never assume a lot size; resolve it from current contract master data.
5. **Evidence and timestamps.** Every input has source, exchange/instrument identifier, timestamp, timeframe, and freshness status. Never mix live and delayed values without an explicit warning.
6. **Reproducibility.** Persist versioned strategy parameters, data snapshots where permitted, decision rationale, and test results.
7. **No look-ahead or survivorship bias.** Backtests use point-in-time instruments, expiry/lot-size changes, realistic fills, brokerage, taxes, exchange charges, slippage and bid/ask spread.

## Instruments and modes

- Underlyings: NIFTY 50, BANK NIFTY and SENSEX.
- Products: index futures and listed call/put options.
- Modes: intraday first; swing mode only after separate validation.
- Timeframes: daily/4-hour/1-hour context, 15-minute setup, 5-minute execution context. Add 1-minute only after data-quality and noise tests.
- Option selection: expiry, strike, CE/PE, bid/ask spread, volume, OI, IV and Greeks where available and fresh. Do not recommend a contract if its market is illiquid or quote is stale.

## Analysis pipeline

1. **Data gate:** validate ISO-8601 timestamps, reject duplicate or out-of-order candles, verify finite OHLCV values and OHLC high/low consistency, and evaluate freshness only against a declared timeframe and reference time. Do not infer missing bars across overnight/weekend or special-session gaps without an authoritative calendar. Normalize timestamps to Asia/Kolkata; verify the NSE trading date against an authoritative holiday/special-session calendar, then verify session clock (regular session 09:15–15:30 IST), timestamp freshness, instrument identity, candle continuity, quote validity and feed status. A clock bucket alone must never be treated as proof that the exchange is open.
2. **Regime classification:** trend, range, high-volatility, low-volatility, event-risk and transition regimes. Regime labels must be evidence-based and testable.
3. **Structure:** swing structure, BOS/CHOCH, prior day/week levels, opening range, VWAP and session levels; SMC concepts such as order blocks, fair-value gaps and liquidity sweeps are hypotheses to test, not assumed edges.
4. **Confirmation:** momentum, volatility, volume/OI context, breadth or index-relative context when reliable data exists. Avoid double-counting correlated indicators.
5. **Options selection:** compare suitable expiries and strikes using delta, theta, IV, spread, liquidity, premium and estimated slippage. Distinguish underlying levels from option premium levels.
6. **Candidate construction:** direction, instrument, expiry/strike, entry zone or trigger, invalidation/stop, target 1, target 2, time stop, risk/reward and reasons.
7. **Risk gate:** reject trades whose rupee risk, daily loss limit, spread, slippage, event exposure or data confidence breaches configured limits.
8. **Decision:** TRADE CANDIDATE or NO TRADE, with reasons and confidence limitations.
9. **Journal:** record the full decision, data timestamp, model/strategy version and eventual user-reported outcome.

## Probability and performance standard

- Do not label a raw score as “70% probability” or “win probability.”
- If probabilities are introduced, estimate them from strictly out-of-sample outcomes and calibrate them (for example, reliability plots / Brier score). Report sample size, confidence interval, market regime and date range.
- Evaluate win rate alongside expectancy, average win/loss, profit factor, max drawdown, tail loss, turnover, exposure, and performance after all costs.
- Use chronological train/validation/test splits, walk-forward testing and a final untouched holdout. Prevent leakage between overlapping trades and option contracts.
- Compare against simple baselines (buy-and-hold where applicable, opening-range, VWAP or random-entry controls) and test parameter stability.
- Require paper-trading forward evidence before any real-money reliance. A backtest is not proof of future performance.

## Safety defaults

- Default position size is zero until the user configures a maximum rupee risk and the contract lot size is verified.
- No averaging down, martingale, doubling after losses or revenge-trading prompts.
- Daily stop threshold and consecutive-loss cooldown are configurable; when breached, show NO TRADE for the rest of the session.
- Avoid entries when the option spread is too wide relative to premium or expected move.
- Do not invent news, OI, Greeks, depth, lot size, expiry or prices. Mark unavailable fields explicitly.
- A stop-loss is a planned invalidation level, not a guarantee of execution price.

## Delivery phases

### Phase 0 — Safety and architecture
- Isolate this work on a dedicated Git branch.
- Remove legacy cTrader order execution and all order-placement actions from the user-facing API contract.
- Audit dependencies, secrets, startup behaviour and deployment configuration.
- Keep original branch unchanged.

### Phase 1 — Groww read-only data adapter
- Implement OAuth/token handling without exposing secrets in logs or ChatGPT messages.
- Use current supported Groww market-data endpoints and current streaming-feed documentation; do not use discontinued feed endpoints.
- Load current instrument master and contract metadata; map the three indices and their derivative contracts from authoritative instrument records.
- Add data freshness, reconnect, rate-limit and market-session handling.
- Confirm the intended personal-use integration, hosting model and market-data handling are permitted by Groww terms before enabling it.

### Phase 2 — Research engine
- Build index/futures/options-aware features and transparent trade-plan output.
- Add risk sizing, transaction-cost model and explicit NO TRADE states.
- Unit-test calculations and edge cases.

### Phase 3 — Validation
- Historical backtests with realistic costs and point-in-time contract metadata.
- Walk-forward and untouched holdout testing.
- Paper-trading forward test with daily reports.
- Publish metrics and known failure modes; do not optimize only for win rate.

### Phase 4 — Mobile-first delivery
- Secure hosted backend and mobile-friendly status/report view.
- ChatGPT integration only after data-provider terms and security review.
- User manually reviews every plan and enters any trade in their broker app.

## Current known project gap

The original repository was a cTrader/forex-oriented prototype. Its cTrader runtime has now been removed from this branch, but its SMC calculations still require Indian-index-specific review. The project is not ready for live trading.
