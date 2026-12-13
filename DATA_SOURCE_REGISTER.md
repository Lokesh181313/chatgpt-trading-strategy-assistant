# Data Source Register

Last reviewed: 2026-12-13
Status: initial governance register; each feed must be re-verified before production use.

## Rules

- Prefer primary/official sources for material facts: NSE, BSE, SEBI, RBI, Ministry/company filings and issuer investor-relations releases.
- Newspapers and reputable financial publishers are discovery/context sources, not substitutes for primary verification.
- Store source URL, publisher, headline, original publication timestamp, timezone, ingestion timestamp, update/correction timestamp, language, affected entities, and content hash.
- Respect publisher terms, robots/access restrictions, licensing and API limits. Do not scrape paywalled or restricted content or redistribute copyrighted full text.
- Do not claim seconds-level delivery until source publication-to-ingestion latency is measured.
- Keep separate states for source configured, source reachable, data received, timestamp valid, entitlement/licence verified and coverage verified.

## Source groups

| Group | Intended use | Priority | Current implementation status |
|---|---|---:|---|
| NSE corporate announcements, circulars, market notices and bhavcopy/reference files | Primary exchange events, listed instruments, market statistics | P0 | NOT VERIFIED / ingestion not demonstrated |
| BSE corporate announcements, notices and reference files | Primary issuer/exchange events and cross-listed coverage | P0 | NOT VERIFIED / ingestion not demonstrated |
| Company investor-relations releases and results | Primary earnings, guidance, orders, management and corporate actions | P0 | NOT STARTED |
| SEBI, RBI, Ministry and government releases | Regulatory, monetary, policy and macro catalysts | P0 | NOT STARTED |
| FYERS market data and instrument masters | Current primary broker market-data adapter; quotes, history, derivatives, stream subject to entitlement | P0 | REST snapshot/history code exists; freshness/live feed/coverage not verified |
| Groww market data and instrument master | Existing secondary adapter and cross-check | P2 | Preserve untouched; do not call or change without explicit user approval |
| Newspapers and financial publishers | Discovery, context, archive and event narrative | P1 | No ingestion connector demonstrated; licensing/access review required |
| Financial websites, sector publications and public research | Discovery and corroboration | P1 | No ingestion connector demonstrated |
| Mutual-fund AMC factsheets, scheme disclosures, AMFI and SEBI data | NAV, portfolio, benchmark, fees, risk and scheme research | P0 for fund module | NOT STARTED / coverage not verified |
| Macro/global market references | Context for India market regime and sector impacts | P2 | NOT STARTED |

## Lookback policy

- Breaking events: ingest as soon as accessible; keep original and correction timestamps.
- Current-session reaction: intraday timestamped observations and comparable prior sessions.
- Technical baseline: 20–60 trading sessions.
- Swing context: 3–6 months.
- Current news archive discovery: 3–5 months initially; extend to 12 months for recurring themes.
- Company/sector event history: 6–12 months or longer when thesis requires it.
- Fundamentals: 3–5 years; structural thesis: 5–10 years where reliable data exists.

These are research defaults, not automatic rules. News age and relevance must be explicit.

## Event reliability hierarchy

1. Official exchange/regulator/company source.
2. Reputable publisher with named source and timestamp.
3. Multiple independent reputable reports.
4. Unverified social/public chatter — discovery only, never sufficient for an actionable alert.

## Event categories to normalize

Earnings/results/guidance; order wins/cancellations; mergers/acquisitions; fundraising/debt/default; management/governance; regulatory/legal; policy/tax/rates; commodity/input cost; sector demand/supply; cyber/operational disruption; rating actions; corporate actions; macro/geopolitical; rumours/unverified claims.

## Required event-to-market record

event_id, source_id, source_url, publisher, published_at, ingested_at, updated_at, entity_ids, affected_symbols, event_category, materiality, direction_hypothesis, confidence/evidence_quality, verification_status, market_window, baseline_window, price_return, relative_return, volume_multiple, traded_value_multiple, volatility_change, spread/liquidity, sector/index reaction, persistence/reversal, decision_state, reviewer/audit metadata.

No headline-only trade signal.