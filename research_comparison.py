"""Strict comparability checks for independent research backtest results."""
import hashlib
import json
import math


def dataset_fingerprint(candles):
    """Stable SHA-256 for an exact ordered OHLC input payload."""
    try:
        encoded = json.dumps(candles, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Candles must be finite JSON-compatible values.") from exc
    return hashlib.sha256(encoded).hexdigest()


def compare_backtest_results(results):
    """Compare only runs with identical data fingerprint and execution assumptions."""
    if not isinstance(results, list) or len(results) < 2:
        raise ValueError("At least two backtest results are required.")
    normalized = []
    for item in results:
        if not isinstance(item, dict):
            raise ValueError("Each result must be an object.")
        label = item.get("label")
        result = item.get("result")
        context = item.get("context")
        if not isinstance(label, str) or not label.strip() or not isinstance(result, dict) or not isinstance(context, dict):
            raise ValueError("Each item requires label, result and context objects.")
        fingerprint = context.get("dataset_sha256")
        if not isinstance(fingerprint, str) or len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
            raise ValueError("Each context requires a lowercase SHA-256 dataset fingerprint.")
        required = ("symbol", "timeframe", "start_time", "end_time", "fee_bps_per_side",
                    "slippage_bps_per_side", "quantity", "point_value", "initial_capital")
        if any(key not in context for key in required):
            raise ValueError("Comparison context is missing required data or execution assumptions.")
        metrics = result.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("Each result must contain metrics.")
        for key in ("net_pnl_rupees", "trade_count", "expectancy_per_trade_rupees",
                    "max_drawdown_pct", "profit_factor"):
            if key not in metrics:
                raise ValueError("Backtest metrics are incomplete.")
        normalized.append({"label": label.strip(), "context": context, "metrics": metrics,
                           "strategy": result.get("strategy", "UNSPECIFIED")})
    reference = normalized[0]["context"]
    keys = ("dataset_sha256", "symbol", "timeframe", "start_time", "end_time",
            "fee_bps_per_side", "slippage_bps_per_side", "quantity", "point_value", "initial_capital")
    mismatches = [key for key in keys if any(row["context"].get(key) != reference.get(key) for row in normalized[1:])]
    if mismatches:
        raise ValueError("Results are not directly comparable; mismatched context: " + ", ".join(mismatches))
    rows = []
    for row in normalized:
        metrics = row["metrics"]
        for key in ("net_pnl_rupees", "trade_count", "expectancy_per_trade_rupees", "max_drawdown_pct"):
            value = metrics[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Comparison metrics must be finite numbers.")
        pf = metrics["profit_factor"]
        if pf is not None and (isinstance(pf, bool) or not isinstance(pf, (int, float)) or not math.isfinite(pf)):
            raise ValueError("Profit factor must be finite or null.")
        rows.append({"label": row["label"], "strategy": row["strategy"],
                     "net_pnl_rupees": metrics["net_pnl_rupees"],
                     "trade_count": metrics["trade_count"],
                     "expectancy_per_trade_rupees": metrics["expectancy_per_trade_rupees"],
                     "profit_factor": pf, "max_drawdown_pct": metrics["max_drawdown_pct"]})
    rows.sort(key=lambda x: (x["expectancy_per_trade_rupees"], x["net_pnl_rupees"]), reverse=True)
    for rank, row in enumerate(rows, 1):
        row["descriptive_rank"] = rank
    return {"status": "COMPARISON_COMPLETE", "comparison_basis": {key: reference[key] for key in keys},
            "results": rows, "interpretation": "Descriptive ranking only. Same input data and assumptions are required; this report does not prove an edge, adjust for multiple testing, establish statistical significance, or approve a strategy.",
            "trade_decision_allowed": False,
            "limitations": ["Dataset fingerprint confirms identical supplied payload only, not authenticity or market-data quality.",
                            "Different strategy complexity and parameter searches can create selection bias.",
                            "Use untouched holdout data and paper trading before considering any strategy further."]}
