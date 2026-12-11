import unittest
from datetime import datetime, timedelta

from market_regime import classify_market_regime


def candles_from_closes(closes):
    start = datetime.fromisoformat("2026-01-01T09:00:00+05:30")
    return [{"time": (start + timedelta(minutes=i)).isoformat(),
             "open": close - 0.2, "high": close + 0.5,
             "low": close - 0.5, "close": close}
            for i, close in enumerate(closes)]


class MarketRegimeTests(unittest.TestCase):
    def test_strong_monotonic_rise_is_bullish_trend(self):
        result = classify_market_regime(candles_from_closes([100 + i for i in range(40)]))
        self.assertEqual(result["regime"], "TRENDING")
        self.assertEqual(result["direction"], "BULLISH")
        self.assertFalse(result["trade_decision_allowed"])

    def test_strong_monotonic_fall_is_bearish_trend(self):
        result = classify_market_regime(candles_from_closes([140 - i for i in range(40)]))
        self.assertEqual(result["regime"], "TRENDING")
        self.assertEqual(result["direction"], "BEARISH")

    def test_sideways_prices_are_range(self):
        closes = [100, 100.2, 99.9, 100.1, 100, 99.8, 100.2, 100] * 5
        result = classify_market_regime(candles_from_closes(closes))
        self.assertEqual(result["regime"], "RANGING")

    def test_short_history_is_uncertain(self):
        result = classify_market_regime(candles_from_closes([100 + i for i in range(8)]))
        self.assertEqual(result["regime"], "UNCERTAIN")
        self.assertEqual(result["reason"], "INSUFFICIENT_CANDLES")

    def test_bad_order_and_invalid_ohlc_rejected(self):
        rows = candles_from_closes([100 + i for i in range(40)])
        rows[-2], rows[-1] = rows[-1], rows[-2]
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            classify_market_regime(rows)
        rows = candles_from_closes([100 + i for i in range(40)])
        rows[-1]["high"] = 1
        with self.assertRaisesRegex(ValueError, "invalid OHLC"):
            classify_market_regime(rows)

    def test_invalid_thresholds_rejected(self):
        with self.assertRaisesRegex(ValueError, "trend threshold"):
            classify_market_regime(candles_from_closes([100 + i for i in range(40)]),
                                   trend_efficiency_min=0.2, range_efficiency_max=0.3)


if __name__ == "__main__":
    unittest.main()
