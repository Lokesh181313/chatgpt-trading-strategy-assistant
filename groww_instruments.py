"""Groww instrument-master CSV parsing.

This module parses caller-supplied CSV content only. It does not download data,
authenticate, place orders, or claim that a row is currently tradable.
"""
import csv
import io
from datetime import date, datetime
from typing import Any


SUPPORTED_UNDERLYINGS = {"NIFTY", "BANKNIFTY", "SENSEX"}
REQUIRED_COLUMNS = {
    "exchange", "exchange_token", "trading_symbol", "groww_symbol",
    "instrument_type", "segment", "underlying_symbol", "expiry_date",
    "strike_price", "lot_size", "tick_size", "buy_allowed", "sell_allowed",
}


def _flag(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def parse_groww_instrument_csv(csv_text: str, as_of: str) -> dict:
    """Parse Groww's documented CSV columns into supported index instruments."""
    errors = []
    try:
        parsed_as_of = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return {
            "valid": False,
            "errors": [{"code": "INVALID_AS_OF", "message": "as_of must be an ISO-8601 timestamp."}],
            "instruments": [],
            "count": 0,
            "source": "groww",
            "as_of": None,
        }

    try:
        reader = csv.DictReader(io.StringIO(csv_text))
        columns = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_COLUMNS - columns)
        if missing:
            return {
                "valid": False,
                "errors": [{"code": "MISSING_COLUMNS", "columns": missing}],
                "instruments": [],
                "count": 0,
                "source": "groww",
                "as_of": parsed_as_of.isoformat(),
            }

        instruments = []
        for line_number, row in enumerate(reader, start=2):
            segment = (row.get("segment") or "").strip().upper()
            underlying = (row.get("underlying_symbol") or "").strip().upper()
            instrument_type = (row.get("instrument_type") or "").strip().upper()
            exchange = (row.get("exchange") or "").strip().upper()

            # Keep only the three requested index underlyings and their F&O.
            if segment != "FNO" or underlying not in SUPPORTED_UNDERLYINGS:
                continue
            if instrument_type not in {"FUT", "CE", "PE"}:
                continue

            try:
                lot_size = int(row["lot_size"])
                tick_size = float(row["tick_size"])
                exchange_token = str(row["exchange_token"]).strip()
                trading_symbol = str(row["trading_symbol"]).strip()
                groww_symbol = str(row["groww_symbol"]).strip()
                expiry_text = str(row["expiry_date"]).strip()
                expiry = date.fromisoformat(expiry_text)
                strike_text = str(row["strike_price"]).strip()
                strike = float(strike_text) if instrument_type in {"CE", "PE"} else None
                if not exchange_token or not trading_symbol or not groww_symbol:
                    raise ValueError("missing symbol/token")
                if lot_size <= 0 or tick_size <= 0:
                    raise ValueError("invalid lot/tick size")
                if instrument_type in {"CE", "PE"} and (strike is None or strike <= 0):
                    raise ValueError("invalid option strike")
                if exchange not in {"NSE", "BSE"}:
                    raise ValueError("unsupported exchange")
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                errors.append({
                    "code": "INVALID_INSTRUMENT_ROW",
                    "line": line_number,
                    "message": str(exc),
                })
                continue

            instruments.append({
                "exchange": exchange,
                "segment": "FNO",
                "underlying": underlying,
                "product": "FUT" if instrument_type == "FUT" else "OPT",
                "option_type": instrument_type if instrument_type in {"CE", "PE"} else None,
                "strike": strike,
                "expiry": expiry.isoformat(),
                "trading_symbol": trading_symbol,
                "groww_symbol": groww_symbol,
                "instrument_token": exchange_token,
                "lot_size": lot_size,
                "tick_size": tick_size,
                "buy_allowed": _flag(row.get("buy_allowed")),
                "sell_allowed": _flag(row.get("sell_allowed")),
                "source": "groww",
                "as_of": parsed_as_of.isoformat(),
            })

    except csv.Error as exc:
        errors.append({"code": "CSV_PARSE_ERROR", "message": str(exc)})
        instruments = []

    return {
        "valid": not errors and bool(instruments),
        "errors": errors,
        "instruments": instruments,
        "count": len(instruments),
        "source": "groww",
        "as_of": parsed_as_of.isoformat(),
        "note": (
            "Parsed caller-supplied Groww instrument CSV. This is not proof of "
            "current tradability; refresh the file and verify expiry, buy/sell "
            "flags, market status, quotes, liquidity and permissions before use."
        ),
    }
