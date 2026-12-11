import unittest
from groww_options import normalize_groww_option_chain, reconcile_option_chain_with_instrument_master, reconcile_option_chain_with_instruments
from groww_instruments import parse_groww_instrument_csv

CSV = (
 "exchange,exchange_token,trading_symbol,groww_symbol,name,instrument_type,segment,series,isin,underlying_symbol,underlying_exchange_token,expiry_date,strike_price,lot_size,tick_size,freeze_quantity,is_reserved,buy_allowed,sell_allowed\n"
 "NSE,123,NIFTY27JAN25000CE,NSE-NIFTY-28Jan27-25000-CE,,CE,FNO,,,NIFTY,26000,2027-01-28,25000,65,0.05,1800,0,1,1\n"
 "NSE,124,NIFTY27JAN25000PE,NSE-NIFTY-28Jan27-25000-PE,,PE,FNO,,,NIFTY,26000,2027-01-28,25000,65,0.05,1800,0,1,1\n"
)

def chain(symbol_ce="NIFTY27JAN25000CE", symbol_pe="NIFTY27JAN25000PE"):
    return normalize_groww_option_chain({"underlying_ltp": 25000, "strikes": {"25000": {
        "CE": {"trading_symbol": symbol_ce, "ltp": 120, "open_interest": 1000, "volume": 500, "greeks": {"delta": 0.5, "gamma": 0.01, "theta": -2, "vega": 3, "rho": 0.1, "iv": 15}},
        "PE": {"trading_symbol": symbol_pe, "ltp": 110, "open_interest": 900, "volume": 450, "greeks": {"delta": -0.5, "gamma": 0.01, "theta": -2, "vega": 3, "rho": -0.1, "iv": 16}},
    }}})

class GrowwOptionReconciliationTests(unittest.TestCase):
    def test_matches_chain_legs_to_exact_master_rows(self):
        result = reconcile_option_chain_with_instrument_master(chain(), CSV, "2026-12-11T10:00:00+05:30", "NIFTY", "2027-01-28")
        self.assertTrue(result["valid"])
        self.assertEqual(result["matched_count"], 2)
        self.assertEqual(result["matched_contracts"][0]["lot_size"], 65)
        self.assertFalse(result["trade_decision_allowed"])

    def test_blocks_symbol_mismatch(self):
        result = reconcile_option_chain_with_instrument_master(chain(symbol_ce="WRONG"), CSV, "2026-12-11T10:00:00+05:30", "NIFTY", "2027-01-28")
        self.assertFalse(result["valid"])
        self.assertIn("CHAIN_MASTER_MISMATCH", [e["code"] for e in result["errors"]])

    def test_blocks_invalid_or_wrong_underlying_and_expiry(self):
        result = reconcile_option_chain_with_instrument_master(chain(), CSV, "2026-12-11T10:00:00+05:30", "BANKNIFTY", "2027-01-28")
        self.assertFalse(result["valid"])
        self.assertEqual(result["matched_count"], 0)

    def test_reconciles_against_already_parsed_master_rows(self):
        parsed = parse_groww_instrument_csv(CSV, "2026-12-11T10:00:00+05:30")
        result = reconcile_option_chain_with_instruments(
            chain(), parsed["instruments"], "NIFTY", "2027-01-28"
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["matched_count"], 2)
        self.assertFalse(result["trade_decision_allowed"])
        self.assertEqual(result["freshness"], "UNVERIFIED")

    def test_preserves_unverified_quote_freshness(self):
        result = reconcile_option_chain_with_instrument_master(chain(), CSV, "2026-12-11T10:00:00+05:30", "NIFTY", "2027-01-28")
        self.assertEqual(result["freshness"], "UNVERIFIED")

if __name__ == "__main__":
    unittest.main()