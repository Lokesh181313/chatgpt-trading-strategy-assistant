"""Normalize Groww option-chain snapshots without inventing quote timestamps."""
from datetime import datetime, timezone
import math

GREEK_FIELDS = ("delta", "gamma", "theta", "vega", "rho", "iv")


def _number(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric market value.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Market value must be finite.")
    return number


def normalize_groww_option_chain(payload, captured_at=None):
    """Return a validated display snapshot; freshness remains unverified.

    Groww option-chain response examples do not expose a per-quote source timestamp.
    captured_at is the local retrieval time, not the exchange quote timestamp.
    """
    captured = captured_at or datetime.now(timezone.utc).isoformat()
    errors = []
    if not isinstance(payload, dict):
        return {"valid": False, "errors": [{"code": "INVALID_PAYLOAD"}], "strikes": [], "trade_decision_allowed": False}
    try:
        underlying_ltp = _number(payload.get("underlying_ltp"))
        if underlying_ltp <= 0:
            raise ValueError("Underlying LTP must be positive.")
    except (TypeError, ValueError, OverflowError):
        underlying_ltp = None
        errors.append({"code": "INVALID_UNDERLYING_LTP", "message": "Option chain requires a positive finite underlying LTP."})
    raw_strikes = payload.get("strikes")
    if not isinstance(raw_strikes, dict) or not raw_strikes:
        errors.append({"code": "MISSING_STRIKES", "message": "Option chain must contain a non-empty strikes object."})
        raw_strikes = {}
    strikes = []
    for raw_strike, legs in raw_strikes.items():
        try:
            strike = _number(raw_strike)
            if strike <= 0 or not isinstance(legs, dict):
                raise ValueError("Invalid strike or legs.")
        except (TypeError, ValueError, OverflowError):
            errors.append({"code": "INVALID_STRIKE", "message": "Strike keys must be positive numeric values."})
            continue
        normalized_legs = {}
        for option_type in ("CE", "PE"):
            leg = legs.get(option_type)
            if leg is None:
                continue
            if not isinstance(leg, dict):
                errors.append({"code": "INVALID_OPTION_LEG", "strike": strike, "option_type": option_type})
                continue
            try:
                ltp = _number(leg.get("ltp"))
                oi = _number(leg.get("open_interest"))
                volume = _number(leg.get("volume"))
                symbol = str(leg.get("trading_symbol", "")).strip()
                if ltp < 0 or oi < 0 or volume < 0 or not symbol:
                    raise ValueError("Invalid option leg fields.")
            except (TypeError, ValueError, OverflowError):
                errors.append({"code": "INVALID_OPTION_LEG", "strike": strike, "option_type": option_type, "message": "Leg requires symbol and non-negative finite LTP, OI and volume."})
                continue
            raw_greeks = leg.get("greeks")
            greeks = {}
            if isinstance(raw_greeks, dict):
                for field in GREEK_FIELDS:
                    if field in raw_greeks and raw_greeks[field] is not None:
                        try:
                            greeks[field] = _number(raw_greeks[field])
                        except (TypeError, ValueError, OverflowError):
                            errors.append({"code": "INVALID_GREEK", "strike": strike, "option_type": option_type, "field": field})
            else:
                errors.append({"code": "MISSING_GREEKS", "strike": strike, "option_type": option_type})
            normalized_legs[option_type] = {
                "trading_symbol": symbol, "ltp": ltp, "open_interest": oi,
                "volume": volume, "greeks": greeks,
                "greeks_complete": all(field in greeks for field in GREEK_FIELDS),
            }
        strikes.append({"strike": strike, **normalized_legs})
    strikes.sort(key=lambda item: item["strike"])
    return {
        "valid": not errors, "errors": errors, "underlying_ltp": underlying_ltp,
        "strikes": strikes, "strike_count": len(strikes),
        "captured_at_utc": captured, "source_quote_timestamp": None,
        "freshness": {"status": "UNVERIFIED", "reason": "Groww option-chain response does not provide a per-quote source timestamp in the documented response."},
        "trade_decision_allowed": False, "source": "groww",
        "note": "Display and research normalization only. Verify contract master, bid/ask spread, exchange timestamp and market status separately before any decision.",
    }

def reconcile_option_chain_with_instruments(
    normalized_chain: dict,
    instruments: list,
    underlying: str,
    expiry: str,
) -> dict:
    """Cross-check option-chain legs against already parsed instrument rows."""
    from datetime import date

    errors = []
    if not isinstance(normalized_chain, dict) or not normalized_chain.get("valid"):
        errors.append({"code": "INVALID_OPTION_CHAIN", "message": "A structurally valid normalized option chain is required."})
    try:
        selected_underlying = str(underlying).strip().upper()
        selected_expiry = date.fromisoformat(str(expiry)).isoformat()
        if selected_underlying not in {"NIFTY", "BANKNIFTY", "SENSEX"}:
            raise ValueError()
    except (TypeError, ValueError):
        errors.append({"code": "INVALID_UNDERLYING_OR_EXPIRY"})
        selected_underlying, selected_expiry = None, None

    if not isinstance(instruments, list) or not instruments:
        errors.append({"code": "INVALID_INSTRUMENT_MASTER"})
    if errors:
        return {
            "valid": False, "errors": errors, "matched_contracts": [],
            "trade_decision_allowed": False, "source": "groww",
            "freshness": "UNVERIFIED",
        }

    master = {
        (item["trading_symbol"], item["underlying"], item["expiry"],
         item["strike"], item["option_type"]): item
        for item in instruments
        if item.get("product") == "OPT"
    }
    matched = []
    for strike_row in normalized_chain.get("strikes", []):
        strike = strike_row["strike"]
        for option_type in ("CE", "PE"):
            leg = strike_row.get(option_type)
            if not leg:
                continue
            key = (leg["trading_symbol"], selected_underlying,
                   selected_expiry, strike, option_type)
            instrument = master.get(key)
            if instrument is None:
                errors.append({
                    "code": "CHAIN_MASTER_MISMATCH",
                    "strike": strike, "option_type": option_type,
                    "trading_symbol": leg["trading_symbol"],
                    "message": "Option-chain symbol/strike/expiry does not exactly match the supplied instrument master.",
                })
                continue
            matched.append({
                "trading_symbol": instrument["trading_symbol"],
                "exchange": instrument["exchange"],
                "underlying": instrument["underlying"],
                "expiry": instrument["expiry"],
                "strike": instrument["strike"],
                "option_type": instrument["option_type"],
                "lot_size": instrument["lot_size"],
                "tick_size": instrument["tick_size"],
                "instrument_token": instrument["instrument_token"],
                "buy_allowed": instrument["buy_allowed"],
                "sell_allowed": instrument["sell_allowed"],
            })
    return {
        "valid": not errors and bool(matched),
        "errors": errors,
        "matched_contracts": matched,
        "matched_count": len(matched),
        "option_chain_quote_timestamp": normalized_chain.get("source_quote_timestamp"),
        "freshness": "UNVERIFIED",
        "trade_decision_allowed": False,
        "note": "Metadata consistency only. Instrument-master effective date and option quote freshness remain unverified.",
        "source": "groww",
    }


def reconcile_option_chain_with_instrument_master(
    normalized_chain: dict,
    instrument_csv: str,
    instrument_as_of: str,
    underlying: str,
    expiry: str,
) -> dict:
    """Compatibility wrapper for caller-supplied CSV reconciliation."""
    from groww_instruments import parse_groww_instrument_csv

    parsed = parse_groww_instrument_csv(instrument_csv, instrument_as_of)
    if not parsed.get("valid"):
        return {
            "valid": False,
            "errors": [{"code": "INVALID_INSTRUMENT_MASTER", "details": parsed.get("errors", [])}],
            "matched_contracts": [],
            "trade_decision_allowed": False,
            "source": "groww",
            "freshness": "UNVERIFIED",
        }
    result = reconcile_option_chain_with_instruments(
        normalized_chain, parsed["instruments"], underlying, expiry
    )
    result["instrument_master_as_of"] = parsed["as_of"]
    return result
