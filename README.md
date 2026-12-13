# Indian Market Intelligence API (Read-Only Foundation)

A FastAPI backend with read-only Groww and FYERS market-data adapters and India cash-market session-clock utilities. Provider credentials, account entitlements and live connectivity must still be verified in the user's broker accounts.

## Current features
- Groww last-traded price (LTP)
- Groww current-session OHLC snapshots
- Groww historical candles
- Existing session tagging and session high/low calculations
- India cash-market session clock classification in Asia/Kolkata
- Broker capability/status endpoint that distinguishes implemented integrations from unverified account permissions and live connectivity
- Provider-neutral read-only data interface with Groww and FYERS REST adapters
- Common market-data endpoints for LTP, OHLC quote snapshots and historical candles
- Batch technical scanner for caller-supplied candle histories with trend, breakout, RSI, ATR, relative-volume evidence and risk-budget sizing
- Read-only integration: no order placement, modification, or cancellation

## India market session endpoint

`GET /market/india/session?timestamp=2026-12-14T04:00:00Z&exchange=NSE`

The endpoint converts the supplied timezone-aware timestamp to India time and classifies the clock window as pre-open, regular session, post-close, weekend, or outside the cash-session windows.

**Important:** This is a clock-window classification only. It does not confirm exchange operation on a date. Exchange holidays and special sessions must be checked against an authoritative exchange calendar before any live alert or trading decision relies on market-open status.

## Provider status

`GET /providers` reports the integration state and implemented endpoint coverage for Groww and FYERS. A configured credential is not proof of a successful connection or account entitlement. Provider permissions are marked `NOT_VERIFIED` until an authenticated capability check is implemented. FYERS REST quote snapshots and historical candles are implemented, but credentials, account permissions and connectivity remain unverified. FYERS and Groww streaming adapters have been added, but their account permissions and end-to-end live connectivity remain unverified. Tick-by-tick ingestion is not implemented. The quote snapshot contains LTP and OHLC-related fields; it is not a persistent live stream. Order execution is disabled for all providers.

## Configuration

Set `GROWW_ACCESS_TOKEN` for Groww. For FYERS OAuth, set `FYERS_CLIENT_ID`, `FYERS_APP_SECRET`, and the exact registered `FYERS_REDIRECT_URI` (your Render URL ending in `/fyers/auth/callback`). The backend encrypts the resulting access token and stores it in Neon PostgreSQL when `DATABASE_URL` is configured; OAuth state is also persisted there. Without `DATABASE_URL`, local development uses SQLite at `FYERS_TOKEN_DB`. Do not set or paste an access token manually.
For local development, create a private `.env` file in the project root:

```env
GROWW_ACCESS_TOKEN=your_groww_access_token
FYERS_CLIENT_ID=your_fyers_app_id
# Optional for hosted deployment: Neon PostgreSQL connection URL (keep private)
DATABASE_URL=postgresql://...
SCAN_STATE_DB=./data/scan_state.sqlite3
SCAN_ALERTS_DB=./data/scan_alerts.sqlite3
NOTIFICATION_DB=./data/notifications.sqlite3
# Set a private random value to unlock notification preference changes
NOTIFICATION_SETTINGS_KEY=replace_with_private_random_secret
PROVIDER_MIN_INTERVAL_SECONDS=0.25
PROVIDER_MAX_ATTEMPTS=3
PROVIDER_RETRY_BACKOFF_SECONDS=0.5
BACKGROUND_SCANNER_ENABLED=false
BACKGROUND_SCANNER_INTERVAL_SECONDS=300
BACKGROUND_SCANNER_SHUTDOWN_TIMEOUT_SECONDS=10
# Set only when enabling the worker; JSON matching RotatingUniverseScannerRequest
BACKGROUND_SCANNER_CONFIG={}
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
- Environment variables: `DATABASE_URL` (Neon PostgreSQL URL, private), `FYERS_CLIENT_ID`, `FYERS_APP_SECRET`, `FYERS_REDIRECT_URI`, `GROWW_ACCESS_TOKEN` (only if using Groww), `INSTRUMENT_MASTER_REFRESH_KEY` (private). When `DATABASE_URL` is set, encrypted FYERS tokens and single-use OAuth states use Neon; without it, FYERS auth falls back to local SQLite.
- Health check path: `/health`

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Service status |
| GET | `/health` | Health check |
| GET | `/market/india/session` | India cash-market clock-window classification |
| GET | `/providers` | Broker integration, credential-configuration and capability status |\n| GET | `/fyers/auth/status` | FYERS OAuth configuration status (no secrets or tokens) |\n| GET | `/fyers/auth/login` | Start daily user-authorized FYERS login and 2FA |\n| GET | `/fyers/auth/callback` | Validate OAuth state and encrypt the returned token |
| GET | `/instruments/status` | Instrument-master source freshness and counts |
| GET | `/instruments/search` | Search locally loaded official instrument masters |
| POST | `/instruments/refresh` | Refresh official masters using private `X-Refresh-Key` header |
| GET | `/market-data/stream/status` | In-process stream runtime status |
| GET | `/market-data/stream/latest` | Latest normalized tick(s) received by this process |
| GET | `/market-data/stream/alerts` | Local percentage-move threshold alerts |
| POST | `/market-data/{provider}/ltp` | Provider-neutral LTP envelope (`groww` and `fyers` REST adapters implemented) |
| POST | `/market-data/{provider}/ohlc` | Provider-neutral OHLC quote snapshot (`groww` and `fyers` REST adapters implemented) |
| POST | `/market-data/{provider}/historical-candles` | Provider-neutral historical-candle envelope (`groww` and `fyers` REST adapters implemented) |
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


## Instrument master

The instrument master uses the official Groww combined CSV and FYERS segment-specific JSON masters. Refresh is manual and protected by `INSTRUMENT_MASTER_REFRESH_KEY`; set the same secret in the deployment environment and send it in the `X-Refresh-Key` header. `POST /instruments/refresh?provider=all` loads Groww plus the supported FYERS segment masters. Search the loaded records with `GET /instruments/search?q=RELIANCE`. Equity cross-broker matching uses ISIN where available; derivatives use exchange, underlying, expiry, strike and option type. Ambiguous duplicate provider symbols are quarantined rather than silently selected. The cache falls back to the last successful master and marks it `STALE_CACHE` if refresh fails. Default cache location is `/tmp`, which may not survive deployment restarts.

## Live streaming foundation

The repository includes optional SDK-backed streaming adapters in `streaming_adapters.py`:
- Groww Feed for LTP, index-value and market-depth subscriptions. Instrument exchange tokens must come from the current Groww instrument master.
- FYERS Data WebSocket for symbol updates or five-level depth updates. FYERS defaults to 100 symbols (Standard); set `FYERS_MAX_SYMBOLS=5000` only if the account has the Prime entitlement.
- `live_market.py` normalizes tick timestamps and LTP, stores latest ticks in a thread-safe in-process store, marks unknown/stale timestamps explicitly, and supports user-configured percentage-move threshold alerts.

The stream adapters are not automatically started by the API. The coordinator in `streaming_service.py` routes provider callbacks into the shared tick store. FYERS symbol capacity defaults conservatively to 100; do not increase it unless the account is entitled. No live connection, notification delivery, complete-market coverage or alert delivery is claimed until credentials, plan entitlements, deployment lifecycle, symbol mapping and end-to-end feed tests are completed. In-process state is not durable across restarts. Do not treat a threshold alert as a forecast or a trade recommendation.


## Technical stock scanner

`POST /scanner/technical` accepts 1–200 instruments, each with at least 55 chronological OHLCV candles. It returns per-symbol evidence, BUY_WATCH / SELL_WATCH / NO_TRADE classification, ranked eligible setups, EMA20/EMA50, ATR14, RSI14, relative volume, prior-range breakout/breakdown levels, and illustrative stop/targets/quantity based on the supplied capital and risk budget.

The scanner deliberately evaluates only the candles supplied by the caller. It does not yet fetch the full NSE/BSE universe, automatically rotate subscriptions, or claim live market-wide screening. Use completed candles and verify broker data freshness before acting. The score is a confluence score, not a win probability. Quantity is a theoretical estimate and excludes lot sizes, fees, slippage, liquidity, gaps and applicable short-sale constraints. No orders are placed.


### Broker-connected technical scanner

`POST /scanner/technical/fetch` retrieves historical candles from Groww or FYERS for up to 50 explicitly supplied provider-native symbols, normalizes their timestamps and OHLCV fields, and runs the same technical scanner. Each item specifies `provider`, `symbol`, `exchange` and `segment`. The request supplies `start_time`, `end_time` and `interval` (for example `5minute`). The endpoint does not automatically discover the full market universe or guarantee that the requested range is permitted by the account plan. Groww historical API limits differ by interval; FYERS has plan-dependent history windows and request-range limits. Historical candles are not live prices. Confirm the final candle is complete before acting. API errors and insufficient candle histories are returned per symbol; no fabricated fallback data is used.


### Bounded instrument-universe scanner

`POST /scanner/universe/fetch` selects a stable page from the loaded official instrument master, then fetches and scans historical candles for up to 50 instruments. Filters include provider (`groww` or `fyers`), exchange, instrument type, optional text query and pagination offset. Defaults target NSE equities. Use the returned `universe.total`, `offset` and `has_more` fields to request subsequent pages. The endpoint scans only instruments already loaded in the selected broker master; refresh it using the protected `/instruments/refresh` route first. Requests are sequential and bounded to avoid uncontrolled API bursts. This is not yet a scheduled full-market scan; broker rate limits, historical data windows, account entitlements and current-candle completion still apply.


### Automatic rotating scanner and scan history

`POST /scanner/universe/rotate` automatically selects the next page of the filtered official instrument master; the caller no longer supplies an offset. The cursor advances in bounded batches and wraps to the beginning after the last page. `GET /scanner/history` returns recent per-symbol historical scan records and `GET /scanner/rotation/status` exposes cursor and history status. Duplicate symbols within one scan batch are suppressed. The coordinator stores cursors and up to 1,000 history records in SQLite. Configure `SCAN_STATE_DB` on a persistent mounted disk to survive host restarts. This remains request-triggered historical scanning, not an always-running scheduler or live alert service.


## Scanner reliability and state

The rotating scanner now stores its pagination cursors and bounded per-symbol scan history in SQLite. Configure `SCAN_STATE_DB` to an absolute path on a persistent mounted disk (for example, a Render persistent-disk mount path) if state must survive service restarts. The default `./data/scan_state.sqlite3` is local filesystem storage and may be ephemeral on hosted platforms without a persistent disk. SQLite WAL and transaction locking support multiple application workers sharing the same local database file; do not point separate hosts at an ordinary local path and expect shared state.

Historical scanner requests use provider-specific pacing and bounded retries. Defaults are a 250 ms minimum interval between attempts per provider, at most three attempts, and exponential backoff starting at 500 ms. Only recognized transient/rate-limit failures (HTTP 429/5xx, rate-limit wording, timeouts and connectivity failures) are retried. Authentication/permission failures such as HTTP 401/403 are not retried. These defaults are configurable with `PROVIDER_MIN_INTERVAL_SECONDS`, `PROVIDER_MAX_ATTEMPTS` and `PROVIDER_RETRY_BACKOFF_SECONDS`. Broker plan quotas still apply; this pacing is a conservative client-side guard, not a guarantee of quota compliance. The scanner remains request-triggered and does not run on a background schedule.


## Optional background scanner worker

The service includes an opt-in scheduled historical scanner worker. It is **disabled by default**. To enable it, set `BACKGROUND_SCANNER_ENABLED=true`, provide `BACKGROUND_SCANNER_CONFIG` as JSON matching the rotating scanner request (provider, start_time and end_time are required), and set `BACKGROUND_SCANNER_INTERVAL_SECONDS` (minimum 10 seconds). The worker scans one rotating batch per cycle. It reports state, last start/completion/success, run count and consecutive failures at `GET /scanner/worker/status`; `GET /health` also includes worker state.

FastAPI lifespan starts and stops the worker. Shutdown waits up to `BACKGROUND_SCANNER_SHUTDOWN_TIMEOUT_SECONDS`; if a broker request is still running, status reports `STOPPING` rather than claiming a clean stop. Errors are recorded by exception type only, not raw messages that could contain account details. The worker continues after an individual scan failure and retries at the next scheduled cycle; provider-level transient retries remain bounded by the request controller.

**Deployment safety:** do not enable the worker until instrument masters, provider credentials/entitlements, broker quotas, persistent-disk configuration and historical request behavior are verified. Run exactly one Uvicorn worker/one service instance while using this in-process scheduler; multiple replicas would each start their own scheduled worker. SQLite is suitable for a single host with a persistent mounted disk, not as a cross-host shared database. The worker is request-triggered historical scanning on a schedule, not a continuous tick stream, full-universe scan in one cycle, or a guarantee of alerts before market moves. Notifications are not implemented.


## Technical scan alerts

Every rotating historical-universe scan evaluates its eligible BUY_WATCH / SELL_WATCH results and records deduplicated review alerts in a separate SQLite database. Configure `SCAN_ALERTS_DB` to a persistent-disk path if alerts must survive service restarts. Alerts use the scanner's confluence score (60–79 MEDIUM; 80–100 HIGH); this score is not a probability or win rate. Duplicate events are suppressed using provider, symbol, signal and completed-candle timestamp. A new completed candle can create a new event. Retention is bounded (default 2,000 records).

`GET /scanner/alerts?limit=100&provider=fyers&severity=HIGH` returns the alert records and their evidence. Alerts are explicitly marked `HISTORICAL` and `REVIEW_REQUIRED`: they are generated from historical candle scans, not validated live ticks. They require manual confirmation and do not constitute entry instructions. Notification delivery (push, SMS, email or browser) is not implemented; the endpoint only exposes stored events. No automatic order is placed.


## Notification preferences and delivery outbox

`GET /scanner/notification-status` reports the deployment-wide notification preferences and outbox state. Preferences are disabled by default. To change them, configure a strong private `NOTIFICATION_SETTINGS_KEY` on the server and call `PUT /scanner/notification-preferences` with the matching `X-Notification-Settings-Key` header. The request supports `enabled`, `min_severity` (`MEDIUM` or `HIGH`) and desired channels (`email`, `push`, `webhook`). These settings apply to the whole deployment; user accounts and per-user preferences are not implemented yet.

New alerts that meet the selected severity are added to the persistent outbox. Delivery is **not** active: no email, push or webhook dispatcher is registered, no background delivery worker runs, and no external message is sent. The outbox supports idempotent channel records, explicit dispatcher callbacks, bounded attempts and exponential retry scheduling for future verified integrations. A record is marked `SENT` only after a dispatcher returns successfully; failures expose only the exception type. Keep preferences disabled until a channel provider is integrated and tested. Configure `NOTIFICATION_DB` on persistent storage to retain preferences and outbox state.


### Optional Firebase Cloud Messaging push

A Firebase Cloud Messaging HTTP v1 topic dispatcher is available for the `push` channel. It is disabled unless all three server-side settings are present: `FCM_PROJECT_ID`, `FCM_TOPIC` and `FCM_SERVICE_ACCOUNT_JSON` (the complete service-account JSON string). Add the service account only as a private Render environment variable; never commit it. Install the `google-auth` and `requests` requirements. Create and configure a Firebase project, enable the Firebase Cloud Messaging API, and subscribe a trusted client app to the configured topic. Topic messages are broadcast to all clients subscribed to that topic and are not private. The dispatcher therefore also requires explicit `FCM_TOPIC_BROADCAST_ACK=true`; keep it false unless you intentionally accept broadcast delivery. Do not put account-specific or sensitive content on a topic. The app currently has no user identity/authentication layer, so per-device private push is deliberately not implemented yet.

`POST /scanner/notifications/dispatch` manually processes due outbox rows and requires the private `X-Notification-Settings-Key` header. There is no automatic dispatcher or scheduled delivery worker. The endpoint reports actual send outcomes; FCM HTTP errors return the outbox item to retry scheduling. A successful FCM API response means FCM accepted the message, not that a device displayed or a person read it. Push content explicitly says `Historical scan alert` and `Manual review required`. This remains historical technical screening, not live market alerts or trade advice.


### Authenticated Android device registration

The backend now exposes `POST /devices/register`, `GET /devices`, and `DELETE /devices/{device_id}`. These routes require a Firebase Authentication ID token in the `Authorization: Bearer` header. The server verifies the token (including revocation checks) and derives the user ID from the verified claims; clients cannot submit or choose another user ID. FCM tokens are encrypted at rest with Fernet using `DEVICE_TOKEN_ENCRYPTION_KEY`; API responses list device metadata only and never return tokens. Token rotation is supported for the same user/device, a token already bound to another device/user is rejected, and each user is limited to 10 registered devices.

Configure `DEVICE_TOKEN_ENCRYPTION_KEY` as a private Fernet key and persist `DEVICE_TOKENS_DB` on the Render persistent disk. The same Firebase service-account JSON used for Firebase Admin verification must be configured privately as `FCM_SERVICE_ACCOUNT_JSON`. Back up the encryption key securely: losing it makes stored device tokens undecryptable. This registration milestone does not yet connect the user-scoped device registry to a private per-user notification dispatcher. Topic push remains broadcast-only and disabled without explicit acknowledgement.


### Private, user-specific push preferences and delivery

Authenticated users can manage their own subscriptions using:
- `GET /notifications/private/preferences`
- `PUT /notifications/private/preferences` with `enabled`, `min_severity` (`MEDIUM` or `HIGH`), and up to 100 broker-native/canonical `symbols`.
- `GET /notifications/private/status` returns only that Firebase user's outbox counts.

The scanner queues a historical alert only for users who enabled private notifications, subscribed to that exact symbol, and meet their severity threshold. Delivery uses direct FCM registration tokens owned by that Firebase UID; it does not use topic broadcasts. Per-device delivery records prevent successfully sent devices from being resent when another device needs retry.

An administrator can manually process a batch with `POST /notifications/private/dispatch` and the private `X-Notification-Settings-Key`. This is manual dispatch only: no background dispatcher is enabled, and a successful FCM API response confirms provider acceptance, not that a phone displayed the notification. Keep `PRIVATE_NOTIFICATION_DB`, `DEVICE_TOKENS_DB`, and their encryption key on the persistent disk. Private delivery is not production-verified until Firebase project credentials and real Android device tokens are configured and an end-to-end test succeeds.


### Android app integration guide

The backend repository does not yet contain an Android Gradle project. See [docs/android-client-integration.md](docs/android-client-integration.md) for Firebase Android setup, authenticated device registration, token rotation, private notification preferences, Kotlin integration outline, and release acceptance tests. Use a non-production preview deployment first; never put Firebase service-account credentials or backend admin/encryption keys in the mobile app.


### FYERS daily OAuth login

Configure `FYERS_CLIENT_ID`, `FYERS_APP_SECRET`, and `FYERS_REDIRECT_URI` as private Render variables. Register the exact same redirect URI in the FYERS API Dashboard; it must point to this backend at `/fyers/auth/callback`. Set `DATABASE_URL` in Render to the Neon connection string (private environment variable). The service then stores the encrypted FYERS token and single-use OAuth state in the pre-provisioned `app_private` Neon tables. For local development without `DATABASE_URL`, SQLite uses `FYERS_TOKEN_DB`. Open `/fyers/auth/login` after 6:30 AM on each trading day, complete FYERS login and 2FA, and let the callback exchange the one-time authorization code. The access token is encrypted at rest using a key derived from the server-only app secret and is never returned by an API route. A successful callback only confirms token issuance; verify the provider status and a read-only quote request before relying on market data. Never automate or bypass the daily user login/2FA.
