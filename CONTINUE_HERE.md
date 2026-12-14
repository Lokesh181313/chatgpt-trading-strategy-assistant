# CONTINUE HERE — Project Handoff

Last updated: 2026-12-14
Repository: Lokesh181313/chatgpt-trading-strategy-assistant
Primary development branch: institutional-market-intelligence-foundation

This file is the quick-start handoff for every new ChatGPT development conversation. It does not replace the detailed project documents; it tells the next session what to read and what must not be forgotten.

## Start every new session here

1. Read this file.
2. Read `PROJECT_MASTER_PLAN.md`, `PROJECT_STATUS.md`, `ARCHITECTURE_DECISIONS.md`, `DATA_SOURCE_REGISTER.md`, `PROJECT_CHANGELOG.md`, and `REPOSITORY_AUDIT.md`.
3. Read `docs/MASTER_PRODUCT_ROADMAP.md` and `docs/FEATURE_ACCEPTANCE_MATRIX.json`.
4. Inspect the actual GitHub branch head, latest commits, relevant source files, tests and deployment state. Documentation is a guide, not proof that code or a deployment has a feature.
5. Identify the single next unfinished task from verified evidence. Explain it briefly and give the user only ONE action at a time. Wait for the user's screenshot or confirmation before proceeding.
6. After meaningful work, update the status, changelog and acceptance matrix with files changed, commit, tests, deployment evidence, limitations and next action.

## Product mission

Build a mobile-first, evidence-driven Indian-market intelligence and research application for NSE/BSE equities, indices, stock/index futures, CE/PE options and mutual funds. It should reason across verified real-world events, news, company fundamentals, live/timestamped market behaviour, professional and retail trading methods, technical structure, liquidity, derivatives and risk. It is a decision-support and paper-research system, not a basic BUY/SELL signal generator.

## Binding user principles

- **Quality over quantity.** There is no daily trade quota. Zero trades is acceptable; one qualified setup is enough; multiple trades are acceptable only if each independently passes every gate and combined risk is acceptable.
- Never force entries, chase a move, or issue immediate buy/sell prompts without confirmation. Wait for a well-defined, evidence-backed trigger. A setup can remain WATCH/WAIT or become NO TRADE.
- The user's aspiration is exceptionally high-quality entries (they have mentioned 95% confidence). Do not promise 95% win probability, perfect trades, guaranteed profits or zero losses. Keep evidence/quality scores distinct from statistically calibrated probabilities. Validate probabilities out of sample with adequate samples and realistic costs.
- Protect capital: every paper setup needs a thesis, trigger, invalidation, stop, targets, time stop, position sizing, costs/slippage and risk/reward. Missing, stale, contradictory or unauthenticated data must fail closed to WAIT / NO TRADE / DATA UNAVAILABLE.
- **Real-world intelligence and news-to-market correlation are core features.** Analyse newspapers and reputable financial publishers as discovery/context sources; verify material facts against primary sources such as NSE/BSE filings, company releases, SEBI, RBI and government announcements. Preserve source URL, publisher, publication/first-seen/update timestamps, affected entities and verification status. Compare the event with timestamped price, volume, volatility, liquidity, sector, peer and index behaviour before and after the event. Detect already-priced-in news, conflicting evidence, confounders, persistence and reversals. Correlation is not proof of causation. No headline-only trade.
- Research and compare professional/institutional and retail methods, books, websites, broker research where lawfully accessible, and academic research. Do not blindly copy strategies; formalize, backtest, validate out of sample and paper-trade before considering them useful.
- Keep separate workflows for equities, futures, options and mutual funds. Mutual funds are long-horizon investment research, not intraday trade signals.
- The application should explain why an opportunity qualifies or is rejected, what could happen next, what evidence would invalidate the thesis, and why WAIT/NO TRADE is appropriate.
- The user works primarily from an Android Samsung F15 and needs mobile-friendly, step-by-step guidance in English for this project.

## Architecture and integration constraints

- FYERS is the current primary broker/data integration.
- Preserve the existing Groww integration and keep it separate. Do not call, enable, alter or rotate Groww credentials/code unless the user explicitly authorizes a specific change.
- Keep broker-specific code behind provider adapters and preserve the ability to switch providers.
- Existing Neon PostgreSQL, Render backend, Firebase authentication and Android app should be reused; do not create replacement projects/services without approval.
- Current infrastructure is intended to remain free/minimal cost. Ask before adding paid feeds, services, subscriptions or infrastructure.
- Read-only broker access and paper trading only. No order placement, modification, cancellation or automated execution.
- Never ask the user to paste access tokens, API secrets, database URLs/passwords, Firebase secrets or service-account contents into chat. Never put secrets in GitHub or logs.
- Do not call a REST snapshot a live feed. Verify entitlement, source/exchange timestamp, receipt timestamp, freshness, actual authenticated WebSocket tick and coverage before claiming live data.
- Render Free can sleep/restart. Do not promise continuous scanning until durable storage, scheduling, retries, monitoring and operational constraints are verified.

## Repository and branches

Repository: `Lokesh181313/chatgpt-trading-strategy-assistant`

Known branches (inspect their current heads before use):
- `institutional-market-intelligence-foundation` — primary FYERS/institutional market-intelligence development branch.
- `groww-manual-trading-dev` — existing Groww development; preserve it.
- `android-mobile-app-foundation` — Android foundation work.
- `data-quality-contract-foundation` — data-quality contract work.
- `upstox-india-index-assistant` — separate Upstox/index work.
- `main` — repository main branch.

Do not assume a branch is deployed to a particular Render service; verify the Render service's configured repository, branch and deployed commit before making deployment claims.

## Latest handoff point (2026-12-14)

The detailed committed status documents last reported:
- FYERS REST quote/options snapshots existed but freshness/entitlement were not verified.
- FYERS authenticated WebSocket first tick was not verified; last documented stream state was stopped/disconnected with zero symbols.
- Instrument-master ingestion had an incremental JSON-to-SQLite implementation; CI run #478 passed and a Render deploy was documented, but runtime refresh and full coverage were not verified.
- SQLite under Render `/tmp` is ephemeral and does not provide durable persistence across instance replacement/restarts.
- News ingestion and news-to-market correlation were specified but not yet demonstrated as implemented.
- Full-market coverage, institutional-grade analytics, validated strategies and end-to-end push alerts were not demonstrated complete.

Additional latest runtime output reported by the user in the conversation on 2026-12-14:
```json
{
  "sources": {
    "NSE_CM": {
      "status": "ERROR",
      "error": "AttributeError",
      "instrument_count": 0
    }
  },
  "total_provider_instruments": 0,
  "cache_dir": "/tmp/indian-market-instrument-master",
  "storage": "NEON_POSTGRESQL"
}
```

Important: this is a user-reported runtime result, not yet reconciled with the checked-in branch. Do not assume the Neon instrument persistence migration is present in the current branch merely because the runtime output says `NEON_POSTGRESQL`. Inspect the actual branch, deployment commit, source code and full traceback. The immediate engineering task is to establish which code produced this output and diagnose the exact `AttributeError`; do not guess, rewrite the ingestion system, or alter Neon data/schema before identifying the failing line and confirming the deployed commit.

## Current engineering priority

1. Reconcile the reported Neon migration runtime with the actual GitHub branch and Render deployed commit.
2. Obtain/inspect the complete traceback for the `AttributeError` and identify the exact failing code path.
3. Fix the smallest verified cause, add regression tests, and preserve existing instrument-master parsing/validation behaviour.
4. Verify NSE_CM records persist in Neon, survive a Render restart, and support a known-symbol lookup (previously Reliance was used as a validation instrument; re-verify rather than assume).
5. Only then expand carefully to NSE_FO and other segments with memory/resource safeguards.
6. Continue the broader roadmap only after the relevant data-quality acceptance gates pass.

## Working protocol

- Do not restart the project, create another repository, or repeat completed setup.
- Do not make speculative code edits.
- Inspect before changing; use the exact active branch and confirm latest commit.
- One user action at a time; mobile-friendly instructions; wait for screenshot/confirmation.
- Distinguish implemented, tested, deployed and runtime-verified states.
- After each session, update `PROJECT_STATUS.md`, `PROJECT_CHANGELOG.md`, and `docs/FEATURE_ACCEPTANCE_MATRIX.json` as appropriate. Record the exact next action.

## Copy/paste prompt for a new chat

Continue my existing Institutional Market Intelligence project. First read `CONTINUE_HERE.md` and all linked project-control documents in the GitHub repository `Lokesh181313/chatgpt-trading-strategy-assistant`, branch `institutional-market-intelligence-foundation`. Verify the current branch head, deployed commit, code, tests and runtime state before deciding what is complete. Preserve all existing work, especially the separate Groww integration, FYERS integration, Neon, Firebase and Android app. Our binding principles are quality over quantity, no forced trades, verified real-world/news-to-live-market correlation, evidence-based professional and retail strategy research, strict risk controls, and WAIT/NO TRADE when evidence is insufficient. Read-only and paper-research only; never promise profits or a 95% win rate. Give me only ONE mobile-friendly next action and wait for my screenshot or confirmation.