"""Regime-aware research shortlist; never creates signals or authorizes trades."""
from __future__ import annotations

ALLOWED_REGIMES = {"TRENDING", "RANGING", "UNCERTAIN", "HIGH_VOLATILITY"}
ALLOWED_FAMILIES = {
    "trend_following", "breakout", "mean_reversion", "liquidity_sweep_reversal"
}


def select_strategy_shortlist(regime, direction, candidates):
    """Filter caller-supplied playbooks by explicit regime and trigger conditions."""
    regime = str(regime).upper()
    direction = str(direction).upper()
    if regime not in ALLOWED_REGIMES:
        raise ValueError("Unsupported market regime.")
    if direction not in {"BULLISH", "BEARISH", "NEUTRAL"}:
        raise ValueError("direction must be BULLISH, BEARISH or NEUTRAL.")
    if not isinstance(candidates, list) or len(candidates) > 100:
        raise ValueError("candidates must be a list with at most 100 entries.")

    eligible, rejected = [], []
    if regime in {"UNCERTAIN", "HIGH_VOLATILITY"}:
        return {
            "status": "WAIT_NO_TRADE",
            "regime": regime,
            "direction": direction,
            "eligible_playbooks": [],
            "rejected_count": len(candidates),
            "reason": "Uncertain or high-volatility context blocks strategy shortlisting.",
            "trade_decision_allowed": False,
        }

    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            raise ValueError(f"candidate at index {index} must be an object.")
        strategy_id = candidate.get("strategy_id")
        family = candidate.get("family")
        if not isinstance(strategy_id, str) or not strategy_id.strip():
            raise ValueError(f"candidate at index {index} requires strategy_id.")
        if family not in ALLOWED_FAMILIES:
            raise ValueError(f"candidate {strategy_id} has an unsupported family.")
        trigger_confirmed = candidate.get("trigger_confirmed", False)
        boundary_confirmed = candidate.get("boundary_confirmed", False)
        if not isinstance(trigger_confirmed, bool) or not isinstance(boundary_confirmed, bool):
            raise ValueError(f"candidate {strategy_id} confirmation fields must be boolean.")

        reason = None
        if family == "trend_following":
            if regime != "TRENDING":
                reason = "Trend-following is only shortlisted in a trending regime."
            elif direction == "NEUTRAL":
                reason = "A directional trend is required."
        elif family == "breakout":
            if regime != "TRENDING":
                reason = "Breakout playbooks require a trending regime in this initial version."
            elif not trigger_confirmed:
                reason = "Breakout trigger has not been explicitly confirmed."
        elif family == "mean_reversion":
            if regime != "RANGING":
                reason = "Mean-reversion is only shortlisted in a ranging regime."
            elif not boundary_confirmed:
                reason = "A validated range boundary has not been confirmed."
        elif family == "liquidity_sweep_reversal":
            if regime != "RANGING":
                reason = "Sweep/reversal is only shortlisted in a ranging regime."
            elif not trigger_confirmed:
                reason = "Sweep and reversal trigger have not both been confirmed."

        if reason:
            rejected.append({"strategy_id": strategy_id, "reason": reason})
        else:
            eligible.append({
                "strategy_id": strategy_id,
                "family": family,
                "evidence_status": candidate.get("evidence_status", "UNVERIFIED"),
                "source_reference": candidate.get("source_reference"),
                "shortlist_reason": "Regime and explicit confirmation gates passed; independent evidence and risk checks remain required.",
            })

    return {
        "status": "RESEARCH_SHORTLIST" if eligible else "NO_STRATEGY_MATCH",
        "regime": regime,
        "direction": direction,
        "eligible_playbooks": eligible,
        "rejected_count": len(rejected),
        "rejections": rejected,
        "trade_decision_allowed": False,
    }
