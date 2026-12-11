import unittest
from groww_instruments import select_groww_contract

HEADER = ("exchange,exchange_token,trading_symbol,groww_symbol,name,instrument_type,segment,series,isin,underlying_symbol,underlying_exchange_token,expiry_date,strike_price,lot_size,tick_size,freeze_quantity,is_reserved,buy_allowed,sell_allowed\\n")
CSV = HEADER + (
    "NSE,123,NIFTY27JAN25000CE,NSE-NIFTY-28Jan27-25000-CE,,CE,FNO,,,NIFTY,26000,2027-01-28,25000,65,0.05,1800,0,1,1\\n"
    "NSE,124,NIFTY27JAN25000PE,NSE-NIFTY-28Jan27-25000-PE,,PE,FNO,,,NIFTY,26000,2027-01-28,25000,65,0.05,1800,0,1,1\\n"
    "NSE,125,NIFTY27JANFUT,NSE-NIFTY-28Jan27-FUT,,FUT,FNO,,,NIFTY,26000,2027-01-28,,65,0.05,1800,0,1,1\\n"
    "BSE,456,SENSEX27JAN80000CE,BSE-SENSEX-28Jan27-80000-CE,,CE,FNO,,,SENSEX,999,2027-01-28,80000,20,0.05,1000,0,1,1\\n"
)
AS_OF = "2026-12-11T10:00:00+05:30"

class GrowwContractSelectionTests(unittest.TestCase):
    def test_selects_exact_call_contract_and_provider_lot_tick(self):
        result = select_groww_contract(CSV, AS_OF, "NIFTY", "OPT", "2027-01-28", 25000, "CE")
        self.assertTrue(result["valid"])
        self.assertEqual(result["contract"]["trading_symbol"], "NIFTY27JAN25000CE")
        self.assertEqual(result["contract"]["lot_size"], 65)
        self.assertEqual(result["contract"]["tick_size"], 0.05)
        self.assertFalse(result["trade_decision_allowed"])

    def test_selects_future_without_strike(self):
        result = select_groww_contract(CSV, AS_OF, "NIFTY", "FUT", "2027-01-28")
        self.assertTrue(result["valid"])
        self.assertEqual(result["contract"]["product"], "FUT")

    def test_selects_sensex_using_bse_master_row(self):
        result = select_groww_contract(CSV, AS_OF, "SENSEX", "OPT", "2027-01-28", 80000, "CE")
        self.assertTrue(result["valid"])
        self.assertEqual(result["contract"]["exchange"], "BSE")

    def test_rejects_expired_contract_and_unknown_contract(self):
        expired = select_groww_contract(CSV, AS_OF, "NIFTY", "OPT", "2026-11-27", 25000, "CE")
        self.assertIn("EXPIRED_CONTRACT", [e["code"] for e in expired["errors"]])
        missing = select_groww_contract(CSV, AS_OF, "NIFTY", "OPT", "2027-01-28", 25100, "CE")
        self.assertIn("CONTRACT_NOT_FOUND", [e["code"] for e in missing["errors"]])

    def test_rejects_invalid_type_and_strike(self):
        bad = select_groww_contract(CSV, AS_OF, "NIFTY", "OPT", "2027-01-28", -1, "XX")
        codes = [e["code"] for e in bad["errors"]]
        self.assertIn("INVALID_OPTION_TYPE", codes)
        self.assertIn("INVALID_STRIKE", codes)

    def test_blocks_when_buy_permission_is_false(self):
        csv_text = CSV.replace(",0,1,1\\n", ",0,0,1\\n", 1)
        result = select_groww_contract(csv_text, AS_OF, "NIFTY", "OPT", "2027-01-28", 25000, "CE")
        self.assertIn("BUY_NOT_ALLOWED", [e["code"] for e in result["errors"]])

if __name__ == "__main__":
    unittest.main()