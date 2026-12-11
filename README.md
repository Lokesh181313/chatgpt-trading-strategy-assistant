# Groww Trading Strategy Assistant (Read-Only)

A FastAPI backend that connects to Groww for market-data retrieval. This version is Groww-only and does not connect to cTrader.

## Features
- Live last-traded price (LTP)
- Current-session OHLC snapshots
- Historical candles
- Session tagging and session high/low calculations
- Read-only integration: no order placement, modification, or cancellation

## Configuration
Set the Groww access token as an environment variable named `GROWW_ACCESS_TOKEN`.
For local development, create a private `.env` file in the project root:

```env
GROWW_ACCESS_TOKEN=your_groww_access_token
```

Never commit `.env` or share the token. The repository's `.gitignore` excludes `.env`.

Groww access tokens expire daily at 6:00 AM, so generate a fresh token when required.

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
| POST | `/groww/ltp` | Live prices |
| POST | `/groww/ohlc` | Current-session OHLC |
| POST | `/groww/historical-candles` | Historical candles |
| POST | `/tag-sessions` | Add session labels to candles |
| POST | `/session-levels` | Calculate session highs and lows |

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

Use the exact symbol identifiers and supported candle intervals from Groww's current API documentation.

## Security
- Never put API tokens in source code, README files, or GitHub commits.
- Configure secrets in the hosting provider's environment-variable settings.
- This backend is market-data-only. Trades must be placed manually in Groww.
