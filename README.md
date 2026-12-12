# Indian Market Intelligence API (Read-Only Foundation)

A FastAPI backend that currently connects to Groww for read-only market data and provides India cash-market session-clock utilities. FYERS and additional research providers are planned; they are not implemented yet.

## Current features
- Groww last-traded price (LTP)
- Groww current-session OHLC snapshots
- Groww historical candles
- Existing session tagging and session high/low calculations
- India cash-market session clock classification in Asia/Kolkata
- Broker capability/status endpoint that distinguishes implemented integrations from unverified account permissions and live connectivity
- Provider-neutral read-only data interface and Groww adapter
- Common market-data endpoints for LTP, OHLC and historical candles; payloads remain provider-native until instrument/schema normalization is implemented
- Read-only integration: no order placement, modification, or cancellation

## India market session endpoint

`GET /market/india/session?timestamp=2026-12-14T04:00:00Z&exchange=NSE`

The endpoint converts the supplied timezone-aware timestamp to India time and classifies the clock window as pre-open, regular session, post-close, weekend, or outside the cash-session windows.

**Important:** This is a clock-window classification only. It does not confirm exchange operation on a date. Exchange holidays and special sessions must be checked against an authoritative exchange calendar before any live alert or trading decision relies on market-open status.

## Provider status

`GET /providers` reports the integration state and implemented endpoint coverage for Groww and FYERS. A configured credential is not proof of a successful connection or account entitlement. Provider permissions are marked `NOT_VERIFIED` until an authenticated capability check is implemented. FYERS is currently listed as `NOT_IMPLEMENTED`. Order execution is disabled for all providers.

## Configuration

Set the Groww access token as an environment variable named `GROWW_ACCESS_TOKEN`.
For local development, create a private `.env` file in the project root:

```env
GROWW_ACCESS_TOKEN=your_groww_access_token
```

Never commit `.env` or share the token. The repository's `.gitignore` excludes `.env`.

Groww access-token validity and API permissions must be checked against the current Groww developer documentation and account plan.

## Run locally

```bash
pip install -r requirements.txt
uvicorn app:app --reload
```

## Render deployment

- Runtime: Docker (use the repository Dockerfile)
- Environment variable: `GROWW_ACCESS_TOKEN`
- Health check path: `/health`

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Service status |
| GET | `/health` | Health check |
| GET | `/market/india/session` | India cash-market clock-window classification |
| GET | `/providers` | Broker integration, credential-configuration and capability status |
| POST | `/market-data/{provider}/ltp` | Provider-neutral LTP envelope (`groww` currently implemented) |
| POST | `/market-data/{provider}/ohlc` | Provider-neutral OHLC envelope (`groww` currently implemented) |
| POST | `/market-data/{provider}/historical-candles` | Provider-neutral historical-candle envelope (`groww` currently implemented) |
| POST | `/groww/ltp` | Groww last-traded prices |
| POST | `/groww/ohlc` | Groww current-session OHLC |
| POST | `/groww/historical-candles` | Groww historical candles |
| POST | `/tag-sessions` | Legacy global session labels |
| POST | `/session-levels` | Legacy session high/low calculations |

### LTP / OHLC example

```json
{
  "exchange_symbols": ["NSE_RELIANCE"],
  "segment": "CASH"
}
```

### Historical candles example

```json
{
  "exchange": "NSE",
  "segment": "CASH",
  "groww_symbol": "RELIANCE",
  "start_time": "2026-12-01 09:15:00",
  "end_time": "2026-12-01 15:30:00",
  "candle_interval": "5minute"
}
```

Use exact symbol identifiers and supported candle intervals from Groww's current API documentation.

## Security and execution policy

- Never put API tokens in source code, README files, logs, screenshots, or Git commits.
- Configure secrets in the hosting provider's environment-variable settings.
- This backend is market-data-only. Trades must be placed manually.
- No strategy score is a win probability, and no historical result guarantees future performance.
