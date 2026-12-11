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