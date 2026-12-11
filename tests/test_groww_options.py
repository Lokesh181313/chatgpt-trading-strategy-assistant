import unittest
from groww_options import normalize_groww_option_chain

class GrowwOptionChainTests(unittest.TestCase):
    def payload(self):
        return {"underlying_ltp": 25000, "strikes": {
            "25000": {"CE": {"trading_symbol": "NIFTYTESTCE", "ltp": 120, "open_interest": 1000, "volume": 500, "greeks": {"delta": 0.5, "gamma": 0.01, "theta": -2, "vega": 3, "rho": 0.1, "iv": 15}},
                      "PE": {"trading_symbol": "NIFTYTESTPE", "ltp": 110, "open_interest": 900, "volume": 450, "greeks": {"delta": -0.5, "gamma": 0.01, "theta": -2, "vega": 3, "rho": -0.1, "iv": 16}}}
        }}

    def test_normalizes_sorted_strikes_and_both_legs(self):
        data = self.payload()
        data["strikes"]["24900"] = data["strikes"]["25000"]
        result = normalize_groww_option_chain(data, "2026-12-11T10:00:00+05:30")
        self.assertTrue(result["valid"])
        self.assertEqual([x["strike"] for x in result["strikes"]], [24900, 25000])
        self.assertTrue(result["strikes"][0]["CE"]["greeks_complete"])
        self.assertFalse(result["trade_decision_allowed"])

    def test_marks_source_freshness_unverified(self):
        result = normalize_groww_option_chain(self.payload())
        self.assertEqual(result["freshness"]["status"], "UNVERIFIED")
        self.assertIsNone(result["source_quote_timestamp"])

    def test_rejects_missing_underlying_or_strikes(self):
        result = normalize_groww_option_chain({"underlying_ltp": 0, "strikes": {}})
        codes = [item["code"] for item in result["errors"]]
        self.assertIn("INVALID_UNDERLYING_LTP", codes)
        self.assertIn("MISSING_STRIKES", codes)

    def test_flags_invalid_option_leg_and_greeks(self):
        data = self.payload()
        data["strikes"]["25000"]["CE"]["ltp"] = float("nan")
        result = normalize_groww_option_chain(data)
        self.assertFalse(result["valid"])
        self.assertIn("INVALID_OPTION_LEG", [item["code"] for item in result["errors"]])

if __name__ == "__main__":
    unittest.main()