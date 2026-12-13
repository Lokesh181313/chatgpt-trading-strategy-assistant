# Project Status

Last updated: 2026-12-13
Master plan: PROJECT_MASTER_PLAN.md
Repository: Lokesh181313/chatgpt-trading-strategy-assistant
Active branch: institutional-market-intelligence-foundation

## Machine-readable acceptance tracking

Feature status and milestone acceptance criteria are maintained in [`docs/FEATURE_ACCEPTANCE_MATRIX.json`](docs/FEATURE_ACCEPTANCE_MATRIX.json). Update this file whenever implementation evidence changes; do not mark a requirement DONE from code presence alone.

## Overall status

**Foundation in progress. Full institutional market-intelligence product is NOT complete. FYERS instrument-master ingestion was changed to incremental JSON parsing and SQLite-backed storage; CI passed and the change is deployed. Runtime refresh/coverage is still unverified.**

## Milestones

| Milestone | Status | Evidence / notes |
|---|---|---|
| M0 Project control and audit | PARTIAL | Master plan, status and repository audit committed; architecture decisions, source register, test matrix and changelog remain. |
| M1 Reliable data foundation | PARTIAL / LIVE VERIFICATION BLOCKED | REST/history adapters and stream adapter exist; FYERS freshness UNKNOWN, socket stopped, first tick false, entitlement/coverage not verified. |
| M2 Full instrument coverage | PARTIAL / NOT VERIFIED | Instrument-master machinery exists; complete NSE/BSE cash, derivatives and mutual-fund coverage counts not established. |
| M3 Market analytics | PARTIAL | Basic candle scanner and options-chain snapshot exist; broader regime, sector, multi-timeframe and institutional flow analytics incomplete. |
| M4 News and event intelligence | NOT STARTED | No verified ingestion/correlation engine demonstrated. |
| M5 News/market correlation | NOT STARTED | Requires timestamped news and trustworthy market data. |
| M6 Strategy and ranking engine | PARTIAL | Basic technical watch/no-trade scanner exists; separate validated stock, futures, options and mutual-fund engines are missing. |
| M7 Paper trading and validation | PARTIAL / NOT VERIFIED | Backtest-related code/tests exist; realistic costs, out-of-sample evidence and forward paper-trade performance not established. |
| M8 Alerts and production hardening | PARTIAL | Private device notification plumbing exists; event-confirmed alerts and durable continuous operations not demonstrated. |

## Latest verified technical baseline

- FYERS auth configuration and encrypted stored token were reported configured.
- FYERS REST quote snapshots are available, but freshness is UNKNOWN and entitlement is not independently verified.
- FYERS options-chain data is a REST snapshot, explicitly NOT LIVE.
- FYERS SDK import is available; this does not prove authentication or WebSocket connection.
- Last observed stream status: FYERS STOPPED; Groww STOPPED; socket disconnected; first tick false; symbols seen 0.
- Android app has read-only FYERS stream status/start/stop controls.
- Do not start stream until an actual NSE trading session and explicit user authorization.
- Groww must remain untouched.
- Current service runs on Render Free; account for sleep/restarts.
- Instrument-master ingestion now streams FYERS top-level JSON records into SQLite rather than reading the full JSON file and retaining the entire catalogue in RAM. SQLite connections are explicitly closed and writes are transactional; provider-native duplicate-symbol conflicts are quarantined.
- CI run #478 passed after adding streaming-parser and SQLite restart tests. Render deploy for commit `bde29109b0ab2868ff82faff00b3559ecd0628bf` is LIVE. This proves deployment, not a successful large-master runtime refresh.
- SQLite/cache directory remains `/tmp` by default on Render Free and is ephemeral across instance replacement/restarts; durable storage is not solved by this change.

## Next task

**M1.1 — Verify runtime instrument-master status, then cautiously refresh one FYERS master at a time.**

The FYERS ingestion path now parses the public JSON response incrementally and writes normalized records to SQLite in a transaction, with duplicate-symbol collision quarantine. Automated CI passed and the Render deployment is LIVE. The runtime `/instruments/status` endpoint has not yet been independently verified after deployment, and no large master has been refreshed using the new implementation. First inspect status; then test a small/known source and verify counts before attempting NSE_FO. Do not infer complete coverage from the existence of these adapters.

Inspect the active branch and map existing files/endpoints/tests to M1–M8. Record each feature as:
- DONE — code, tests and runtime evidence exist.
- PARTIAL — some implementation exists, but acceptance criteria are incomplete.
- NOT STARTED — no implementation.
- BLOCKED — dependency, entitlement, source or access issue.

Repository audit: see REPOSITORY_AUDIT.md. Keep Groww untouched. Do not start FYERS stream outside an official market session or without explicit user approval.
