"""India cash-market session clock helpers.

This module classifies exchange clock windows only. It deliberately does not
claim that an exchange is open on a given date because holiday and special-
session calendars must be supplied by a verified exchange calendar source.
"""
from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

INDIA_TZ = ZoneInfo("Asia/Kolkata")
SUPPORTED_CASH_EXCHANGES = {"NSE", "BSE"}


def _parse_aware_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be a valid ISO-8601 datetime") from exc
    else:
        raise ValueError("timestamp must be an ISO-8601 string or datetime")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset")
    return parsed.astimezone(INDIA_TZ)


def classify_indian_cash_session(
    timestamp: str | datetime,
    exchange: str = "NSE",
) -> dict:
    """Classify an NSE/BSE cash-market clock window in Asia/Kolkata.

    Session labels describe clock windows, not confirmed exchange operation.
    Holiday/special-session verification is intentionally left to a separate
    authoritative exchange-calendar integration.
    """
    normalized_exchange = exchange.strip().upper() if isinstance(exchange, str) else ""
    if normalized_exchange not in SUPPORTED_CASH_EXCHANGES:
        raise ValueError("exchange must be NSE or BSE")

    local_dt = _parse_aware_timestamp(timestamp)
    local_time = local_dt.timetz().replace(tzinfo=None)
    weekday = local_dt.weekday() < 5

    if not weekday:
        session = "WEEKEND"
    elif time(9, 0) <= local_time < time(9, 15):
        session = "PRE_OPEN_WINDOW"
    elif time(9, 15) <= local_time < time(15, 30):
        session = "REGULAR_SESSION_WINDOW"
    elif time(15, 30) <= local_time < time(16, 0):
        session = "POST_CLOSE_WINDOW"
    else:
        session = "OUTSIDE_CASH_SESSION_WINDOWS"

    return {
        "exchange": normalized_exchange,
        "timezone": "Asia/Kolkata",
        "local_timestamp": local_dt.isoformat(),
        "local_date": local_dt.date().isoformat(),
        "weekday": local_dt.strftime("%A"),
        "weekday_candidate": weekday,
        "session_window": session,
        "regular_session_clock_time": session == "REGULAR_SESSION_WINDOW",
        "exchange_open_confirmed": False,
        "calendar_status": "HOLIDAY_AND_SPECIAL_SESSION_CALENDAR_NOT_CHECKED",
    }
