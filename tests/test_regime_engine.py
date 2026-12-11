import unittest
from regime_engine import classify_market_regime


def candles(closes, last_range_factor=1):
    rows=[]
    for i,c in enumerate(closes):
        spread=last_range_factor if i == len(closes)-1 else 1
        rows.append({"time":str(i),"open":c-0.1,"high":c+spread,
                     "low":c-spread,"close":c})
    return rows


class RegimeEngineTests(unittest.TestCase):
    def test_monotonic_series_is_uptrend(self):
        result=classify_market_regime(candles([100+i for i in range(21)]))
        self.assertEqual(result["regime"],"TREND_UP")
        self.assertFalse(result["trade_decision_allowed"])

    def test_flat_close_path_is_range(self):
        result=classify_market_regime(candles([100]*21))
        self.assertEqual(result["regime"],"RANGE")

    def test_large_latest_range_is_high_volatility(self):
        result=classify_market_regime(candles([100+i*0.1 for i in range(21)],3))
        self.assertEqual(result["regime"],"HIGH_VOLATILITY")

    def test_insufficient_data_is_uncertain(self):
        self.assertEqual(classify_market_regime(candles([100]*5))["regime"],"UNCERTAIN")

    def test_bad_ohlc_and_thresholds_rejected(self):
        rows=candles([100+i for i in range(21)])
        rows[-1]["high"]=1
        with self.assertRaisesRegex(ValueError,"Invalid OHLC"):
            classify_market_regime(rows)
        with self.assertRaisesRegex(ValueError,"Efficiency thresholds"):
            classify_market_regime(candles([100+i for i in range(21)]),
                                   min_efficiency_trend=0.1,max_efficiency_range=0.2)

if __name__ == "__main__":
    unittest.main()
