"""Groww instrument-master CSV parsing.

This module parses caller-supplied CSV content only. It does not download data,
authenticate, place orders, or claim that a row is currently tradable.
"""
import csv
import hashlib
import io
import time
from urllib.request import Request, urlopen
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


def select_groww_contract(
    csv_text: str,
    as_of: str,
    underlying: str,
    product: str,
    expiry: str,
    strike: float = None,
    option_type: str = None,
) -> dict:
    """Resolve one exact contract from a supplied Groww instrument-master CSV.

    The supplied CSV and as_of timestamp are not independently authenticated.
    This function never infers symbols, lot sizes or tick sizes.
    """
    parsed = parse_groww_instrument_csv(csv_text, as_of)
    if not parsed["valid"]:
        return {
            "valid": False, "errors": parsed["errors"], "contract": None,
            "trade_decision_allowed": False, "source": "groww",
        }

    underlying = str(underlying).strip().upper()
    product = str(product).strip().upper()
    option_type = str(option_type).strip().upper() if option_type else None
    try:
        expiry_date = date.fromisoformat(str(expiry))
        reference_date = datetime.fromisoformat(as_of.replace("Z", "+00:00")).date()
    except (TypeError, ValueError, AttributeError):
        return {
            "valid": False,
            "errors": [{"code": "INVALID_SELECTION_DATE", "message": "Expiry and as_of must be valid ISO dates/timestamps."}],
            "contract": None, "trade_decision_allowed": False, "source": "groww",
        }

    errors = []
    if underlying not in SUPPORTED_UNDERLYINGS:
        errors.append({"code": "UNSUPPORTED_UNDERLYING"})
    if product not in {"FUT", "OPT"}:
        errors.append({"code": "INVALID_PRODUCT"})
    if product == "OPT" and option_type not in {"CE", "PE"}:
        errors.append({"code": "INVALID_OPTION_TYPE"})
    if product == "FUT" and option_type is not None:
        errors.append({"code": "FUTURES_OPTION_TYPE"})
    if expiry_date < reference_date:
        errors.append({"code": "EXPIRED_CONTRACT", "message": "Requested expiry is before the supplied reference date."})

    selected_strike = None
    if product == "OPT":
        try:
            selected_strike = float(strike)
            if selected_strike <= 0:
                raise ValueError()
        except (TypeError, ValueError, OverflowError):
            errors.append({"code": "INVALID_STRIKE", "message": "Options require a positive numeric strike."})
    elif strike is not None:
        errors.append({"code": "FUTURES_STRIKE"})

    if errors:
        return {"valid": False, "errors": errors, "contract": None, "trade_decision_allowed": False, "source": "groww"}

    matches = [
        item for item in parsed["instruments"]
        if item["underlying"] == underlying
        and item["product"] == product
        and item["expiry"] == expiry_date.isoformat()
        and (product == "FUT" or (
            item["option_type"] == option_type and item["strike"] == selected_strike
        ))
    ]
    if not matches:
        return {
            "valid": False,
            "errors": [{"code": "CONTRACT_NOT_FOUND", "message": "No exact matching contract exists in the supplied Groww instrument master."}],
            "contract": None, "trade_decision_allowed": False, "source": "groww",
        }
    if len(matches) != 1:
        return {
            "valid": False,
            "errors": [{"code": "AMBIGUOUS_CONTRACT", "message": "More than one exact contract matched; selection is blocked."}],
            "contract": None, "trade_decision_allowed": False, "source": "groww",
        }

    contract = matches[0]
    if not contract["buy_allowed"]:
        return {
            "valid": False,
            "errors": [{"code": "BUY_NOT_ALLOWED", "message": "Groww instrument master does not allow buying this contract."}],
            "contract": contract, "trade_decision_allowed": False, "source": "groww",
        }
    return {
        "valid": True, "errors": [], "contract": contract,
        "instrument_master_as_of": parsed["as_of"],
        "trade_decision_allowed": False,
        "note": "Exact metadata match only. The supplied CSV timestamp is caller-provided and not authenticated. Verify current exchange status, quote timestamp, bid/ask spread, liquidity and permissions before considering any trade.",
        "source": "groww",
    }



GROWW_INSTRUMENT_CSV_URL = "https://growwapi-assets.groww.in/instruments/instrument.csv"
MAX_INSTRUMENT_CSV_BYTES = 30 * 1024 * 1024


def download_groww_instrument_master(timeout: int = 10) -> dict:
    """Download the official public Groww instrument CSV with strict bounds.

    The retrieval timestamp is local UTC time, not an exchange-effective date.
    No broker token is sent to the public asset host.
    """
    timeout = max(2, min(int(timeout), 15))
    request = Request(
        GROWW_INSTRUMENT_CSV_URL,
        headers={"Accept": "text/csv", "User-Agent": "IndianIndexResearchWorkbench/1.0"},
        method="GET",
    )
    started = time.monotonic()
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.geturl() != GROWW_INSTRUMENT_CSV_URL:
                return {
                    "valid": False,
                    "error": "Instrument CSV download redirected away from the documented Groww asset URL.",
                    "trade_decision_allowed": False,
                    "source": "groww",
                }
            raw = response.read(MAX_INSTRUMENT_CSV_BYTES + 1)
    except Exception:
        return {
            "valid": False,
            "error": "Could not retrieve the official Groww instrument CSV.",
            "trade_decision_allowed": False,
            "source": "groww",
        }

    if not raw or len(raw) > MAX_INSTRUMENT_CSV_BYTES:
        return {
            "valid": False,
            "error": "Groww instrument CSV is empty or exceeds the download size limit.",
            "trade_decision_allowed": False,
            "source": "groww",
        }
    try:
        csv_text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {
            "valid": False,
            "error": "Groww instrument CSV is not valid UTF-8.",
            "trade_decision_allowed": False,
            "source": "groww",
        }

    fetched_at = datetime.now().astimezone().isoformat()
    parsed = parse_groww_instrument_csv(csv_text, fetched_at)
    parsed.update({
        "downloaded": True,
        "download_url": GROWW_INSTRUMENT_CSV_URL,
        "retrieved_at": fetched_at,
        "content_sha256": hashlib.sha256(raw).hexdigest(),
        "download_duration_ms": round((time.monotonic() - started) * 1000, 2),
        "effective_date_verified": False,
        "trade_decision_allowed": False,
        "note": (
            "Downloaded from Groww's documented public instrument CSV URL. "
            "retrieval time is not the exchange-effective date; verify the "
            "instrument master, expiry, permissions and live quote before use."
        ),
    })
    return parsed
