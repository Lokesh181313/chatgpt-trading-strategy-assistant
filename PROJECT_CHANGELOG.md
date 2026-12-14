# Project Changelog

## 2026-12-14
- User successfully validated FYERS symbol-level search using `/instruments/search?q=RELIANCE&provider=fyers&exchange=NSE&limit=5`. The first result was Reliance Industries Ltd, `NSE:RELIANCE-EQ`, canonical ID `EQ:NSE:ISIN:INE002A01018`, ISIN `INE002A01018`, provider `fyers`, source `NSE_CM`, `active=true`. This confirms a successful runtime lookup through the deployed API and is consistent with Neon-backed retrieval; persistence across a Render restart is still unverified. Next: ask user to confirm readiness, then perform a controlled restart-persistence check and repeat status/search.
- User rechecked FYERS service `/instruments/status`: NSE_CM READY with 10,293 instruments, zero duplicate collisions, and `storage=NEON_POSTGRESQL`; Groww READY with 153,168 instruments. The prior AttributeError is absent from this response. Inspected deployed `data-quality-contract-foundation/instrument_master.py`: Neon-enabled `_source_count()` queries `app_private.market_instrument_master_records`; streamed JSON is staged in SQLite and then published to Neon. The 10,293 NSE_CM count is therefore read from Neon. `total_provider_instruments` sums FYERS masters only and does not include the separate Groww catalogue. Next validation: Reliance symbol-level FYERS search, then controlled restart-persistence test.
- Verified Render configuration: FYERS-related service `chatgpt-trading-strategy-assistant-1` deploys `data-quality-contract-foundation`; latest observed LIVE deploy is `f90c3496ff9d2c54de78e6cf59df9cd8e9c65b92`. Groww service `chatgpt-trading-strategy-assistant` remains on `groww-manual-trading-dev`. The separate `institutional-market-intelligence-foundation` branch is not the branch currently configured on the FYERS Render service.
- Inspected FYERS service logs: an earlier 2026-12-13 09:17 UTC refresh failed with `psycopg.InterfaceError: the cursor is closed` in the Neon copy path on a prior deployment. No matching app error logs were found after the latest observed LIVE deploy. This historical error is distinct from the user's latest reported `AttributeError`; recheck current runtime before fixing.
- Added `CONTINUE_HERE.md` as the durable quick-start handoff for new ChatGPT sessions. It records the product mission, binding quality-first and news-to-market requirements, architecture constraints, branch map, safety rules, latest known blocker and copy/paste continuation prompt.
- Updated `PROJECT_STATUS.md` to record the user's reported `NEON_POSTGRESQL` / NSE_CM `AttributeError` result as UNRECONCILED with the checked-in SQLite baseline. Next step is to verify the Render deployed commit and obtain the full traceback before making code or database changes.
- No application code, broker credentials, Neon schema/data, Render settings or Groww integration changed.

## 2026-12-13
- Reworked FYERS instrument-master ingestion to incrementally parse the streamed JSON response and transactionally store normalized instruments in SQLite; eliminated whole-file JSON loading and in-memory FYERS catalogue retention.
- Added tests for incremental parsing across small read chunks and SQLite catalogue recovery after object restart. CI run #478 passed; Render deployment commit `bde29109b0ab2868ff82faff00b3559ecd0628bf` is LIVE. Runtime large-master refresh remains unverified; do not retry NSE_FO until status is checked and a controlled refresh is validated.
- Added PROJECT_MASTER_PLAN.md: product vision, binding requirements, research lookbacks, news-to-market workflow, analysis modules, recommendation contract, validation gates and milestones.
- Added PROJECT_STATUS.md: milestone tracking and session handoff.
- Added REPOSITORY_AUDIT.md: first evidence-based repository capability audit.
- Added DATA_SOURCE_REGISTER.md: source hierarchy, data governance, research lookbacks and required event provenance.
- Added ARCHITECTURE_DECISIONS.md: read-only, fail-closed, primary-source, deterministic calculation, provider, infrastructure and approval guardrails.
- Confirmed Render service uses Free plan, Docker, Singapore region and auto-deploy from institutional-market-intelligence-foundation.
- Confirmed current user-reported runtime status: FYERS stream STOPPED; socket disconnected; first tick false; zero symbols; Groww STOPPED.
- No live stream started and no Groww integration changed.
