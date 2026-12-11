# Indian Index Trading Research Assistant

A mobile-first research and decision-support workbench for NIFTY 50, BANK NIFTY and SENSEX futures and options.

## Safety status

- Manual execution only. The application must never place, modify or cancel broker orders.
- The legacy cTrader order-placement endpoint has been removed from the API implementation and the ChatGPT action schema on this branch.
- This repository is a work in progress. It is **not ready for live trading**.
- Existing cTrader market-data code is legacy prototype code and is not an approved Indian-market data source.
- Do not enter broker passwords, OTPs, access tokens or API secrets in ChatGPT messages or commit them to Git.

## Product direction

See:
- [Product requirements](docs/product_requirements_workbench.md)
- [Quant research blueprint](docs/quant_research_blueprint.md)

The target product combines transparent, testable strategy playbooks (including SMC, trend, momentum, breakout, VWAP and validated mean reversion), Indian index derivatives research, explicit READY / WAIT / NO TRADE decisions, full trade plans, risk controls, backtesting, paper trading and a trade journal.

## Current implementation status

The current branch is in the foundation and safety-remediation phase. It does not yet provide a verified Upstox feed, Indian index option-chain integration, validated strategy performance, a complete mobile dashboard or production deployment.

## Development principles

1. No trade recommendation from stale, missing or unverified data.
2. No forced trade quota. NO TRADE is a valid outcome.
3. A confluence score is not a win probability.
4. Position sizing stays disabled until risk budget, lot size, contract details and costs are verified.
5. No automated broker execution, including order placement, modification or cancellation.
6. Strategy ideas from books and public sources must be converted into explicit rules and independently tested. Do not copy copyrighted books or claim undocumented methods.
7. Do not deploy or incur paid costs without explicit approval.

## Legacy prototype

The original project was a cTrader/forex SMC prototype. Its existing analysis and data code must be reviewed and adapted before it can be relied on for Indian index derivatives. Historical tests do not establish a live trading edge.

## License

MIT. See [LICENSE](LICENSE).
