import unittest

from scanner_engine import ScannerInputError, analyze_stock, rank_stock_setups


def make_candles(count=70, trend=0.25, last_volume=1000):
    candles = []
    price = 100.0
    for index in range(count):
        open_ = price
        close = price + trend
        high = max(open_, close) + 0.2
        low = min(open_, close) - 0.2
        volume = last_volume if index == count - 1 else 500
        candles.append({
            "time": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:00:00+00:00",
            "open": open_, "high": high, "low": low,
            "close": close, "volume": volume
        })
        price = close
    return candles


class ScannerEngineTests(unittest.TestCase):
    def test_bullish_breakout_returns_watch_and_risk_plan(self):
        candles = make_candles()
        result = analyze_stock("TEST", candles, capital=100000, risk_percent=0.5)
        self.assertEqual(result["signal"], "BUY_WATCH")
        self.assertEqual(result["direction"], "LONG")
        self.assertGreater(result["trade_plan"]["estimated_quantity"], 0)
        self.assertEqual(result["trade_plan"]["risk_reward_multiple"], [1.5, 2.0, 3.0])
        self.assertFalse(result["score_is_probability"])

    def test_no_trade_when_no_breakout(self):
        candles = make_candles(trend=0.0)
        result = analyze_stock("TEST", candles)
        self.assertEqual(result["signal"], "NO_TRADE")
        self.assertEqual(result["trade_plan"]["estimated_quantity"], 0)

    def test_short_breakdown_is_detected(self):
        candles = make_candles(trend=-0.25, last_volume=1000)
        result = analyze_stock("TEST", candles)
        self.assertEqual(result["signal"], "SELL_WATCH")

    def test_requires_sufficient_history(self):
        with self.assertRaises(ScannerInputError):
            analyze_stock("TEST", make_candles(count=30))

    def test_rejects_non_chronological_candles(self):
        candles = make_candles()
        candles[10]["time"] = candles[9]["time"]
        with self.assertRaises(ScannerInputError):
            analyze_stock("TEST", candles)

    def test_rejects_invalid_risk_percent(self):
        with self.assertRaises(ScannerInputError):
            analyze_stock("TEST", make_candles(), risk_percent=5)

    def test_rejects_inconsistent_ohlc(self):
        candles = make_candles()
        candles[-1]["high"] = candles[-1]["low"] - 1
        with self.assertRaises(ScannerInputError):
            analyze_stock("TEST", candles)

    def test_ranking_excludes_no_trade(self):
        items = [
            {"signal": "NO_TRADE", "score": 100},
            {"signal": "BUY_WATCH", "score": 60},
            {"signal": "SELL_WATCH", "score": 80},
        ]
        self.assertEqual([x["score"] for x in rank_stock_setups(items)], [80, 60])


if __name__ == "__main__":
    unittest.main()
