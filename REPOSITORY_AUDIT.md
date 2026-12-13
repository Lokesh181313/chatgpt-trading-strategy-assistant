# Repository Audit — Baseline

Audit date: 2026-12-13
Branch: institutional-market-intelligence-foundation
Scope: inspected repository root, README, API entry point, provider registry/factory, FYERS client, market-data normalization, scanner modules, scan coordinator/worker, selected tests, Android/CI presence and Render service configuration.

## Findings

### Existing implementation (partial foundations, not full product)

- FastAPI read-only API; order execution is disabled.
- FYERS REST quote, OHLC snapshot and historical-candle adapters are present.
- FYERS OAuth and encrypted token persistence are present; configured/stored token does not prove current authentication or market-data entitlement.
- FYERS SDK-backed WebSocket adapter and Android start/stop/status UI exist. Runtime evidence from the latest user-provided status: FYERS STOPPED, socket false, first tick false, zero symbols.
- Normalized tick store distinguishes connection from first tick and marks timestamp freshness.
- Instrument-master refresh/search and provider-specific instrument parsing are present. Complete NSE/BSE universe counts, derivatives coverage and mutual-fund coverage have not been demonstrated.
- Technical scanner exists for supplied candle histories and bounded pages from a loaded instrument master. It produces watch/no-trade classifications and illustrative risk plans. It is not yet a verified full-market, scheduled, multi-timeframe institutional ranking engine.
- Rotating scan cursor/history and an optional in-process background scanner exist. The background scanner is disabled by default; Render Free sleep/restarts and local SQLite persistence make it unsuitable as a reliable continuous scheduler without architectural changes.
- Android private-device notification registration and basic alert plumbing exist. Delivery of event-aware, market-confirmed recommendations has not been demonstrated.
- Automated tests exist for market data, scanner, background worker, auth/provider, Firebase device API and other components. A fresh full-suite CI result for this audit commit must be checked after push.

### Missing / unverified product capabilities

- Verified end-to-end live FYERS ticks, exchange timestamps, freshness, reconnects, entitlement and symbol capacity.
- Measured complete instrument coverage for NSE/BSE cash, indices, stock/index futures and options; mutual-fund scheme and NAV/portfolio data.
- Sector/market breadth, relative strength, institutional flow proxies, delivery/auction data where available, and robust market-regime analytics.
- News and official disclosure ingestion, source licensing/terms register, timestamped archive, deduplication, entity mapping, event classification and source reliability.
- Event-to-market reaction engine joining publication time to trustworthy price/volume/volatility observations.
- Separate validated strategy/ranking workflows for cash equities, futures, options and long-term mutual funds.
- Realistic backtesting with point-in-time universe, corporate actions, costs, slippage, liquidity, out-of-sample validation and paper-trade journal.
- Durable scheduler/queue, persistent event/market history, alert deduplication/cooldowns and operational monitoring suitable for continuous operation.

## Infrastructure observations

- Render service is configured on Free plan, Docker runtime, Singapore region, auto-deploy from the intended branch.
- App uses in-process stream storage and optional in-process background scanner. Render restarts/sleep can reset process state; do not claim always-on monitoring.
- Neon is used for encrypted FYERS token persistence per current setup. Durable event, candle/tick and research storage is not yet evidenced by this audit.
- Firebase-backed Android device auth/registration code and tests exist; this audit does not expose or inspect secret values.

## Milestone classification

| Milestone | Audit status | Reason |
|---|---|---|
| M0 Project control | PARTIAL | Master plan/status exist; audit/source register/decision log still being established. |
| M1 Reliable data | PARTIAL / BLOCKED on live verification | REST/history adapters and stream adapter exist; no verified live tick or coverage/entitlement proof. |
| M2 Universe coverage | PARTIAL | Instrument master exists; complete NSE/BSE/derivatives/fund coverage not measured. |
| M3 Market analytics | PARTIAL | Technical scanner exists; broader market, sector, volume and multi-timeframe framework incomplete. |
| M4 News intelligence | NOT STARTED / NOT VERIFIED | No event ingestion pipeline demonstrated. |
| M5 News-market correlation | NOT STARTED | Depends on M1 and M4. |
| M6 Strategy/ranking | PARTIAL | Basic technical watch scanner exists; no separate institutional-grade stock/futures/options/fund decision engines. |
| M7 Validation | PARTIAL | Backtest-related code/tests exist; no robust performance report or forward paper-trading evidence supplied. |
| M8 Alerts/operations | PARTIAL | Device registration/notification plumbing exists; no verified event-confirmed alerts or durable always-on scheduler. |

## Ordered next actions

1. Complete M0 control documents: architecture decisions, data-source register, acceptance/test matrix, changelog and this audit.
2. M1.1 verify current FYERS market-data entitlements and instrument master counts without starting the stream.
3. M1.2 validate historical candles and timestamp semantics; add explicit source/receipt/exchange time and stale-data gates.
4. M1.3 perform a live WebSocket acceptance test only during an official market session after explicit user approval.
5. M1.4 decide on durable storage and scheduling compatible with current free-tier constraints before enabling continuous scans.
6. Proceed to M2 coverage only after M1 data quality gates pass.
