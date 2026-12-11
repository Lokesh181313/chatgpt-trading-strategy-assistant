"""Versioned, source-traceable research playbooks; none are approved for live use."""
from copy import deepcopy

PLAYBOOKS = [
    {
        "strategy_id": "donchian_breakout_20",
        "name": "Donchian channel breakout",
        "family": "breakout",
        "market_fit": ["TRENDING"],
        "instruments": ["INDEX_FUTURES"],
        "timeframes_to_test": ["M15", "M30", "H1", "D1"],
        "hypothesis": "A close beyond the prior completed 20-bar range may capture directional expansion.",
        "entry_rules": [
            "Calculate the upper and lower channel from the prior 20 completed bars, excluding the signal bar.",
            "Require a completed candle close beyond the relevant channel.",
            "Simulate entry no earlier than the next bar open; never fill at the signal close."
        ],
        "exit_rules": [
            "Initial stop must be defined before entry using a pre-registered volatility or structure rule.",
            "Exit on a pre-registered opposite channel or trailing-stop rule.",
            "Apply a time stop only if specified in the tested variant."
        ],
        "invalid_when": [
            "Market regime is UNCERTAIN or HIGH_VOLATILITY.",
            "Candle history is stale, incomplete or not chronological.",
            "Breakout is not confirmed on a completed candle."
        ],
        "confirmation_fields": {"trigger_confirmed": True},
        "source_references": [
            {
                "title": "CMT Program Guide 2026 — Trend Analysis",
                "url": "https://cmtassociation.org/wp-content/uploads/2025/12/CMT-PROGRAM-GUIDE-2026-1.pdf",
                "supports": "Trend identification, breakout confirmation, trend-following process and risk-management curriculum.",
                "source_type": "Professional education curriculum"
            },
            {
                "title": "CME Group — Manager Skill and Trading System Edge",
                "url": "https://www.cmegroup.com/content/dam/cmegroup/education/files/wp_style_factors.pdf",
                "supports": "Describes breakout and moving-average mechanisms as possible trend-detection methods and emphasizes sizing, risk and execution.",
                "source_type": "Exchange educational white paper"
            }
        ],
        "evidence_status": "UNTESTED_HYPOTHESIS",
        "evidence_notes": "The sources describe methods; they do not validate this exact 20-bar rule on NIFTY, BANKNIFTY or SENSEX.",
        "required_validation": ["real historical data", "Indian transaction costs", "walk-forward", "untouched holdout", "paper trading"]
    },
    {
        "strategy_id": "moving_average_trend_pullback",
        "name": "Moving-average trend continuation",
        "family": "trend_following",
        "market_fit": ["TRENDING"],
        "instruments": ["INDEX_FUTURES"],
        "timeframes_to_test": ["M15", "M30", "H1", "D1"],
        "hypothesis": "A pullback during a persistent directional trend may offer a more controlled re-entry than chasing an extended candle.",
        "entry_rules": [
            "Pre-register a fast and slow moving-average pair and calculate them only from completed candles.",
            "Require fast average above slow average for bullish setups and below for bearish setups.",
            "Require price to pull back toward the fast average and then close back in the trend direction.",
            "Enter no earlier than the next bar; do not chase if the planned entry is missed."
        ],
        "exit_rules": [
            "Place the initial stop beyond a pre-defined recent swing or volatility threshold.",
            "Exit on the pre-registered trend invalidation or trailing rule."
        ],
        "invalid_when": [
            "Regime is not TRENDING or directional bias is neutral.",
            "Moving averages are flat or repeatedly crossing under the pre-registered filter.",
            "Data freshness or stop-risk cannot be verified."
        ],
        "confirmation_fields": {},
        "source_references": [
            {
                "title": "CMT Program Guide 2026 — Trend Analysis",
                "url": "https://cmtassociation.org/wp-content/uploads/2025/12/CMT-PROGRAM-GUIDE-2026-1.pdf",
                "supports": "One- and two-moving-average trend identification and trend-following process.",
                "source_type": "Professional education curriculum"
            },
            {
                "title": "CME Group — Manager Skill and Trading System Edge",
                "url": "https://www.cmegroup.com/content/dam/cmegroup/education/files/wp_style_factors.pdf",
                "supports": "Moving-average crossover as one possible trend-detection mechanism.",
                "source_type": "Exchange educational white paper"
            }
        ],
        "evidence_status": "UNTESTED_HYPOTHESIS",
        "evidence_notes": "Moving-average concepts are documented; these specific pullback and exit rules are a proposed test variant, not an established edge.",
        "required_validation": ["parameter stability", "cost sensitivity", "walk-forward", "untouched holdout", "paper trading"]
    },
    {
        "strategy_id": "range_mean_reversion_rsi_bollinger",
        "name": "Range mean reversion with RSI and Bollinger context",
        "family": "mean_reversion",
        "market_fit": ["RANGING"],
        "instruments": ["INDEX_FUTURES"],
        "timeframes_to_test": ["M15", "M30", "H1"],
        "hypothesis": "In a verified range, an extreme move may revert toward the range midpoint; momentum and band context can define a testable trigger.",
        "entry_rules": [
            "Require a separately confirmed range with stable boundaries before evaluating entries.",
            "Pre-register RSI and Bollinger parameters; do not tune them on the test window.",
            "Require price to reach a pre-defined outer range or band area and then close back inside with a confirmed reversal trigger.",
            "Enter no earlier than the next bar."
        ],
        "exit_rules": [
            "Use the range midpoint as a pre-registered first objective.",
            "Use the opposite range boundary only as a separately tested second objective.",
            "Use a pre-registered close-based percentage stop; separately cancel if the range breaks."
        ],
        "invalid_when": [
            "Regime changes to TRENDING, UNCERTAIN or HIGH_VOLATILITY.",
            "Range boundaries are not independently confirmed.",
            "A completed candle closes beyond the range invalidation level."
        ],
        "confirmation_fields": {"boundary_confirmed": True},
        "source_references": [
            {
                "title": "CMT Program Guide 2026 — Technical Indicators",
                "url": "https://cmtassociation.org/wp-content/uploads/2025/12/CMT-PROGRAM-GUIDE-2026-1.pdf",
                "supports": "RSI interpretation across trends and range-bound markets; Bollinger Bands and volatility analysis.",
                "source_type": "Professional education curriculum"
            }
        ],
        "evidence_status": "UNTESTED_HYPOTHESIS",
        "evidence_notes": "The curriculum covers these tools; it does not validate this combined entry/exit rule or its performance on Indian indices.",
        "required_validation": ["range-definition robustness", "cost sensitivity", "walk-forward", "untouched holdout", "paper trading"]
    },
    {
        "strategy_id": "smc_liquidity_sweep_reversal_research",
        "name": "SMC liquidity-sweep reversal research hypothesis",
        "family": "liquidity_sweep_reversal",
        "market_fit": ["RANGING"],
        "instruments": ["INDEX_FUTURES"],
        "timeframes_to_test": ["M5", "M15", "M30"],
        "hypothesis": "A move beyond a pre-defined prior swing followed by a close back inside and a structural shift may be testable as a failed-breakout reversal.",
        "entry_rules": [
            "Define swing highs/lows using a fixed, non-repainting algorithm before testing.",
            "Require a completed candle to trade beyond the swing and close back inside.",
            "Require a separately defined market-structure shift before considering entry.",
            "Enter no earlier than the next bar after all conditions are confirmed."
        ],
        "exit_rules": [
            "Stop beyond the sweep extreme plus a pre-registered buffer.",
            "Set targets at pre-defined range levels; no discretionary target changes in the test.",
            "Cancel if price retakes and holds beyond the sweep extreme."
        ],
        "invalid_when": [
            "Regime is not RANGING.",
            "Sweep and structural-shift definitions are ambiguous or repaint.",
            "The event cannot be reproduced from completed OHLC data."
        ],
        "confirmation_fields": {"trigger_confirmed": True},
        "source_references": [],
        "source_type": "User-requested SMC concept; operational definition proposed for testing",
        "evidence_status": "UNVALIDATED_HYPOTHESIS",
        "evidence_notes": "This is a formalized research hypothesis, not a claim that SMC terminology or this pattern has a proven edge.",
        "required_validation": ["non-repainting definitions", "inter-rater reproducibility", "walk-forward", "untouched holdout", "paper trading"]
    }
]


def list_research_playbooks():
    """Return defensive copies so callers cannot mutate the registry."""
    return {"playbooks": deepcopy(PLAYBOOKS), "count": len(PLAYBOOKS),
            "all_live_approved": False,
            "notice": "All entries are research hypotheses. Sources support concepts, not the exact rules or profitability."}
