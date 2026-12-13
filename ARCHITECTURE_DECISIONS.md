# Architecture Decisions

Last updated: 2026-12-13

## ADR-001 — Read-only research and paper trading only
**Decision:** No order placement, modification, cancellation or automatic execution. Strategy outputs are research/watch states and hypothetical paper trades only.
**Reason:** User requirement and safety boundary.
**Status:** Binding.

## ADR-002 — Fail closed on data quality
**Decision:** Stale, missing, unauthenticated, unlicensed, contradictory or incorrectly timestamped inputs suppress actionable alerts. Use WAIT, NO TRADE or DATA UNAVAILABLE.
**Reason:** Avoid false confidence from incomplete market/news inputs.
**Status:** Binding.

## ADR-003 — Primary-source verification for material news
**Decision:** News publishers discover events; exchange/company/regulator/government sources verify material claims wherever possible. Preserve provenance and corrections.
**Reason:** Headlines can be wrong, repeated, delayed or already priced in.
**Status:** Binding.

## ADR-004 — Deterministic calculations; language model for explanation
**Decision:** Code calculates indicators, event windows, scores, position sizing, fees, slippage and performance. Language model may summarize cited sources and explain outputs but may not invent prices, timestamps, filings or metrics.
**Reason:** Reproducibility and auditability.
**Status:** Binding.

## ADR-005 — Separate decision systems by asset class and horizon
**Decision:** Build separate equity, futures, options and mutual-fund workflows. Separate intraday/swing/positional trading from long-term investing.
**Reason:** Different instruments have different liquidity, leverage, expiry, payoff and investment risks.
**Status:** Accepted.

## ADR-006 — FYERS first; Groww frozen
**Decision:** FYERS is the current primary integration. Do not call, enable, alter credentials or change Groww code/config without explicit user authorization.
**Reason:** Existing user constraint.
**Status:** Binding.

## ADR-007 — No assumption of continuous availability on Render Free
**Decision:** Do not describe the app as continuously monitoring while deployed only as a sleeping/restarting Free web service with in-process worker/state. First establish durable storage, scheduler/queue, retry/idempotency and monitoring. Any paid infrastructure change requires user approval.
**Reason:** Continuous event monitoring cannot rely on a process that may sleep/restart.
**Status:** Binding.

## ADR-008 — No licensed-data assumption
**Decision:** Source integration is gated on legal access, API availability, terms, latency, quotas and redistribution rights. Do not scrape restricted/paywalled publisher content.
**Reason:** Free/public access is not automatically a licence for automated collection or redistribution.
**Status:** Binding.

## ADR-009 — Backtests do not equal live profitability
**Decision:** Require point-in-time data, no look-ahead/survivorship bias, realistic next-bar fills, charges, taxes, spread, slippage, impact, out-of-sample tests and forward paper trading. Report expectancy, drawdown and sample size, not win rate alone.
**Reason:** Avoid overfit or misleading strategy claims.
**Status:** Binding.

## ADR-010 — User approval gates
**Decision:** User approval is required before any paid service, new paid data entitlement, Groww change, live stream start, real-money functionality or deployment action that risks downtime/data loss.
**Reason:** Preserve user control and current free-tier constraint.
**Status:** Binding.
