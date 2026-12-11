"""Research-only historical backtest engine.

Baseline: long-only Donchian channel breakout on supplied OHLC candles.
Signals use completed candles; orders execute at the next candle open.
This is a futures/underlying point-value model, not an options-pricing model.
"""
from datetime import datetime
import math


def _finite_number(value, name, minimum=None, allow_zero=True):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be numeric.")
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite.")
    if minimum is not None and (number < minimum if allow_zero else number <= minimum):
        comparator = "at least" if allow_zero else "greater than"
        raise ValueError(f"{name} must be {comparator} {minimum}.")
    return number


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Candle timestamps must be ISO-8601 strings.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Candle timestamps must be valid ISO-8601 strings.")
    return parsed


def validate_backtest_candles(candles):
    if not isinstance(candles, list) or len(candles) < 3:
        raise ValueError("At least three candles are required.")
    normalized = []
    previous = None
    for index, row in enumerate(candles):
        if not isinstance(row, dict):
            raise ValueError(f"Candle {index} must be an object.")
        stamp = _timestamp(row.get("time"))
        if previous is not None and stamp <= previous:
            raise ValueError("Candle timestamps must be strictly increasing and unique.")
        previous = stamp
        candle = {"time": row["time"]}
        for field in ("open", "high", "low", "close"):
            candle[field] = _finite_number(row.get(field), f"candle[{index}].{field}", 0, False)
        if candle["high"] < max(candle["open"], candle["close"], candle["low"]):
            raise ValueError(f"Candle {index} has an invalid high.")
        if candle["low"] > min(candle["open"], candle["close"], candle["high"]):
            raise ValueError(f"Candle {index} has an invalid low.")
        normalized.append(candle)
    return normalized


def chronological_split(candles, train_fraction=0.7):
    rows = validate_backtest_candles(candles)
    fraction = _finite_number(train_fraction, "train_fraction", 0, False)
    if fraction >= 1:
        raise ValueError("train_fraction must be below 1.")
    split_index = int(len(rows) * fraction)
    if split_index < 2 or len(rows) - split_index < 2:
        raise ValueError("Training and test partitions must each contain at least two candles.")
    return {
        "train": rows[:split_index],
        "test": rows[split_index:],
        "split_index": split_index,
        "train_end": rows[split_index - 1]["time"],
        "test_start": rows[split_index]["time"],
        "method": "CHRONOLOGICAL_HOLDOUT",
        "random_shuffle": False,
    }


def _metrics(trades, equity_curve, initial_capital):
    pnl = [trade["net_pnl_rupees"] for trade in trades]
    wins = [value for value in pnl if value > 0]
    losses = [value for value in pnl if value < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    peak = initial_capital
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak * 100)
    count = len(trades)
    return {
        "trade_count": count,
        "win_rate_pct": round(len(wins) / count * 100, 4) if count else 0.0,
        "net_pnl_rupees": round(sum(pnl), 2),
        "gross_profit_rupees": round(gross_profit, 2),
        "gross_loss_rupees": round(gross_loss, 2),
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if gross_profit == 0 else "UNDEFINED_NO_LOSSES"),
        "expectancy_per_trade_rupees": round(sum(pnl) / count, 2) if count else 0.0,
        "average_win_rupees": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "average_loss_rupees": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "max_drawdown_pct": round(max_drawdown, 4),
        "ending_equity_rupees": round(equity_curve[-1] if equity_curve else initial_capital, 2),
    }


def run_donchian_backtest(candles, lookback=20, quantity=1, point_value=1,
                          fee_bps_per_side=1.0, slippage_bps_per_side=1.0,
                          initial_capital=100000.0, evaluation_start_index=None):
    """Run a long-only breakout baseline; no orders are sent to any broker."""
    rows = validate_backtest_candles(candles)
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 2:
        raise ValueError("lookback must be an integer of at least 2.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        raise ValueError("quantity must be a positive whole number.")
    multiplier = _finite_number(point_value, "point_value", 0, False)
    fee_bps = _finite_number(fee_bps_per_side, "fee_bps_per_side", 0)
    slip_bps = _finite_number(slippage_bps_per_side, "slippage_bps_per_side", 0)
    capital = _finite_number(initial_capital, "initial_capital", 0, False)

    start_index = lookback if evaluation_start_index is None else evaluation_start_index
    if isinstance(start_index, bool) or not isinstance(start_index, int) or start_index < lookback or start_index >= len(rows):
        raise ValueError("evaluation_start_index must be an integer between lookback and the final candle.")
    trades, equity_curve = [], [capital]
    position = None
    for index in range(start_index, len(rows)):
        candle = rows[index]
        history = rows[index - lookback:index]
        prior_high = max(item["high"] for item in history)
        prior_low = min(item["low"] for item in history)
        signal = "EXIT" if position and candle["close"] < prior_low else (
            "ENTRY" if position is None and candle["close"] > prior_high else "HOLD"
        )
        if signal == "ENTRY" and index + 1 < len(rows):
            next_open = rows[index + 1]["open"]
            fill = next_open * (1 + slip_bps / 10000)
            notional = fill * quantity * multiplier
            fee = notional * fee_bps / 10000
            position = {"entry_index": index + 1, "entry_time": rows[index + 1]["time"],
                        "entry_fill": fill, "entry_fee": fee, "entry_notional": notional}
        elif signal == "EXIT" and position and index + 1 < len(rows):
            next_open = rows[index + 1]["open"]
            exit_fill = next_open * (1 - slip_bps / 10000)
            exit_notional = exit_fill * quantity * multiplier
            exit_fee = exit_notional * fee_bps / 10000
            gross = (exit_fill - position["entry_fill"]) * quantity * multiplier
            net = gross - position["entry_fee"] - exit_fee
            trades.append({"entry_time": position["entry_time"], "exit_time": rows[index + 1]["time"],
                "entry_price": round(position["entry_fill"], 6), "exit_price": round(exit_fill, 6),
                "quantity": quantity, "point_value": multiplier, "gross_pnl_rupees": round(gross, 2),
                "fees_rupees": round(position["entry_fee"] + exit_fee, 2), "net_pnl_rupees": round(net, 2),
                "exit_reason": "DONCHIAN_LOWER_BREAK"})
            capital += net
            equity_curve.append(capital)
            position = None

    if position:
        final = rows[-1]
        exit_fill = final["close"] * (1 - slip_bps / 10000)
        exit_notional = exit_fill * quantity * multiplier
        exit_fee = exit_notional * fee_bps / 10000
        gross = (exit_fill - position["entry_fill"]) * quantity * multiplier
        net = gross - position["entry_fee"] - exit_fee
        trades.append({"entry_time": position["entry_time"], "exit_time": final["time"],
            "entry_price": round(position["entry_fill"], 6), "exit_price": round(exit_fill, 6),
            "quantity": quantity, "point_value": multiplier, "gross_pnl_rupees": round(gross, 2),
            "fees_rupees": round(position["entry_fee"] + exit_fee, 2), "net_pnl_rupees": round(net, 2),
            "exit_reason": "END_OF_DATA"})
        capital += net
        equity_curve.append(capital)

    return {
        "status": "RESEARCH_BACKTEST_COMPLETE",
        "strategy": "DONCHIAN_LONG_ONLY_BASELINE",
        "parameters": {"lookback": lookback, "quantity": quantity, "point_value": multiplier,
            "fee_bps_per_side": fee_bps, "slippage_bps_per_side": slip_bps},
        "metrics": _metrics(trades, equity_curve, _finite_number(initial_capital, "initial_capital", 0, False)),
        "trades": trades,
        "equity_curve_rupees": [round(value, 2) for value in equity_curve],
        "execution_model": "SIGNAL_ON_COMPLETED_CLOSE_NEXT_BAR_OPEN_FILL",
        "cost_model": "USER_SUPPLIED_BPS_PER_SIDE",
        "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED",
        "trade_decision_allowed": False,
        "limitations": [
            "Futures/underlying point-value model only; not an options premium or Greeks backtest.",
            "No exchange calendar, corporate actions, missing-bar inference or contract-roll model.",
            "No intrabar stop/target ordering, queue position, partial fills or market impact model.",
            "Fees and slippage are user-supplied estimates, not broker-verified charges.",
            "This baseline is not evidence of future profitability.",
        ],
    }



def _wilson_interval(wins, count, z=1.96):
    if count == 0:
        return None
    proportion = wins / count
    denominator = 1 + z * z / count
    center = (proportion + z * z / (2 * count)) / denominator
    margin = z * math.sqrt((proportion * (1 - proportion) / count) +
                           (z * z / (4 * count * count))) / denominator
    return [round(max(0.0, center - margin) * 100, 2),
            round(min(1.0, center + margin) * 100, 2)]


def run_donchian_walk_forward(candles, lookback_candidates=(5, 10, 20),
                              train_size=100, test_size=30, step_size=30,
                              min_training_trades=3, quantity=1, point_value=1,
                              fee_bps_per_side=1.0, slippage_bps_per_side=1.0,
                              initial_capital=100000.0, min_oos_trades=30,
                              min_tested_folds=5, min_profit_factor=1.2,
                              max_drawdown_pct=15.0):
    """Sequential rolling walk-forward selection; each test fold is untouched by tuning."""
    rows = validate_backtest_candles(candles)
    if not isinstance(lookback_candidates, (list, tuple)) or not lookback_candidates:
        raise ValueError("lookback_candidates must be a non-empty list of integers.")
    candidates = sorted(set(lookback_candidates))
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 2 for v in candidates):
        raise ValueError("Every lookback candidate must be an integer of at least 2.")
    for name, value in (("train_size", train_size), ("test_size", test_size),
                        ("step_size", step_size), ("min_training_trades", min_training_trades)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if train_size <= max(candidates):
        raise ValueError("train_size must be greater than the largest lookback candidate.")
    if test_size < 2:
        raise ValueError("test_size must be at least 2.")
    if step_size < test_size:
        raise ValueError("step_size must be at least test_size to prevent overlapping out-of-sample folds.")
    if isinstance(min_oos_trades, bool) or not isinstance(min_oos_trades, int) or min_oos_trades < 1:
        raise ValueError("min_oos_trades must be a positive integer.")
    if isinstance(min_tested_folds, bool) or not isinstance(min_tested_folds, int) or min_tested_folds < 1:
        raise ValueError("min_tested_folds must be a positive integer.")
    required_pf = _finite_number(min_profit_factor, "min_profit_factor", 0, False)
    drawdown_limit = _finite_number(max_drawdown_pct, "max_drawdown_pct", 0, False)
    capital = _finite_number(initial_capital, "initial_capital", 0, False)
    folds, all_test_trades = [], []
    start = 0
    while start + train_size + test_size <= len(rows):
        train = rows[start:start + train_size]
        test = rows[start + train_size:start + train_size + test_size]
        scored = []
        for lookback in candidates:
            train_result = run_donchian_backtest(
                train, lookback=lookback, quantity=quantity, point_value=point_value,
                fee_bps_per_side=fee_bps_per_side,
                slippage_bps_per_side=slippage_bps_per_side,
                initial_capital=capital,
            )
            metrics = train_result["metrics"]
            if metrics["trade_count"] >= min_training_trades:
                scored.append((metrics["expectancy_per_trade_rupees"], lookback, metrics["trade_count"]))
        if not scored:
            folds.append({
                "fold": len(folds) + 1, "status": "SKIPPED_INSUFFICIENT_TRAINING_TRADES",
                "train_start": train[0]["time"], "train_end": train[-1]["time"],
                "test_start": test[0]["time"], "test_end": test[-1]["time"],
                "selected_lookback": None, "test_metrics": _metrics([], [capital], capital),
            })
            start += step_size
            continue
        # Deterministic tie break: smaller lookback after equal training expectancy.
        best_expectancy = max(item[0] for item in scored)
        selected = min(item[1] for item in scored if item[0] == best_expectancy)
        warmup = train[-selected:]
        test_input = warmup + test
        oos = run_donchian_backtest(
            test_input, lookback=selected, quantity=quantity, point_value=point_value,
            fee_bps_per_side=fee_bps_per_side,
            slippage_bps_per_side=slippage_bps_per_side,
            initial_capital=capital,
            evaluation_start_index=len(warmup),
        )
        test_trades = oos["trades"]
        all_test_trades.extend(test_trades)
        capital += oos["metrics"]["net_pnl_rupees"]
        folds.append({
            "fold": len(folds) + 1, "status": "OUT_OF_SAMPLE_TESTED",
            "train_start": train[0]["time"], "train_end": train[-1]["time"],
            "test_start": test[0]["time"], "test_end": test[-1]["time"],
            "selected_lookback": selected,
            "training_candidates": [
                {"lookback": item[1], "expectancy_rupees": round(item[0], 2),
                 "trade_count": item[2]} for item in sorted(scored, key=lambda x: x[1])
            ],
            "test_metrics": oos["metrics"],
            "test_trades": test_trades,
        })
        start += step_size
    tested_folds = [fold for fold in folds if fold["status"] == "OUT_OF_SAMPLE_TESTED"]
    aggregate_equity = [ _finite_number(initial_capital, "initial_capital", 0, False) ]
    equity = aggregate_equity[0]
    for trade in all_test_trades:
        equity += trade["net_pnl_rupees"]
        aggregate_equity.append(equity)
    oos_metrics = _metrics(all_test_trades, aggregate_equity, aggregate_equity[0])
    wins = sum(1 for trade in all_test_trades if trade["net_pnl_rupees"] > 0)
    win_interval = _wilson_interval(wins, len(all_test_trades))
    evidence_checks = {
        "minimum_out_of_sample_trades_met": len(all_test_trades) >= min_oos_trades,
        "minimum_tested_folds_met": len(tested_folds) >= min_tested_folds,
        "positive_out_of_sample_expectancy": oos_metrics["expectancy_per_trade_rupees"] > 0,
        "minimum_profit_factor_met": isinstance(oos_metrics["profit_factor"], (int, float))
            and oos_metrics["profit_factor"] >= required_pf,
        "maximum_drawdown_limit_met": oos_metrics["max_drawdown_pct"] <= drawdown_limit,
    }
    evidence_ready = all(evidence_checks.values())
    return {
        "status": "WALK_FORWARD_COMPLETE" if tested_folds else "INSUFFICIENT_DATA",
        "strategy": "DONCHIAN_LONG_ONLY_WALK_FORWARD",
        "method": "ROLLING_CHRONOLOGICAL_TRAIN_SELECT_THEN_UNTOUCHED_TEST",
        "random_shuffle": False,
        "lookback_candidates": candidates,
        "train_size": train_size, "test_size": test_size, "step_size": step_size,
        "min_training_trades": min_training_trades,
        "fold_count": len(folds), "tested_fold_count": len(tested_folds),
        "skipped_fold_count": len(folds) - len(tested_folds),
        "out_of_sample_metrics": oos_metrics,
        "win_rate_95pct_wilson_interval_pct": win_interval,
        "evidence_review": {
            "status": "ELIGIBLE_FOR_PAPER_TRADING_REVIEW" if evidence_ready else "INSUFFICIENT_OR_WEAK_EVIDENCE",
            "checks": evidence_checks,
            "thresholds": {"min_oos_trades": min_oos_trades,
                "min_tested_folds": min_tested_folds, "min_profit_factor": required_pf,
                "max_drawdown_pct": drawdown_limit},
            "interpretation": "A statistical screening aid only. Caller-supplied data and costs are unverified; passing does not establish an edge or authorize live trading.",
        },
        "folds": folds,
        "data_status": "CALLER_SUPPLIED_NOT_PROVIDER_VERIFIED",
        "trade_decision_allowed": False,
        "limitations": [
            "Lookback selection uses only each fold's training window; no random shuffle is used.",
            "Test folds are sequential and non-overlapping; step_size must be at least test_size.",
            "The strategy is a simple long-only underlying/futures point-value baseline, not an options model.",
            "This is research evidence only; it does not establish future profitability or authorize trades.",
            "Transaction costs and slippage are caller-supplied estimates.",
        ],
    }
