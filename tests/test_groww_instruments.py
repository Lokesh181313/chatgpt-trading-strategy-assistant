import unittest

from groww_instruments import parse_groww_instrument_csv


CSV_HEADER = (
    "exchange,exchange_token,trading_symbol,groww_symbol,name,instrument_type,"
    "segment,series,isin,underlying_symbol,underlying_exchange_token,expiry_date,"
    "strike_price,lot_size,tick_size,freeze_quantity,is_reserved,buy_allowed,sell_allowed\n"
)


class GrowwInstrumentParserTests(unittest.TestCase):
    def test_parses_supported_index_option_and_future_rows(self):
        csv_text = CSV_HEADER + (
            "NSE,123,NIFTY27JAN25000CE,NSE-NIFTY-28Jan27-25000-CE,,CE,FNO,,,,"
            "NIFTY,26000,2027-01-28,25000,65,0.05,1800,0,1,1\n"
            "BSE,456,SENSEX27JAN80000FUT,BSE-SENSEX-28Jan27-FUT,,FUT,FNO,,,,"
            "SENSEX,999,2027-01-28,,20,0.05,1000,0,1,1\n"
            "NSE,789,RELIANCE, NSE-RELIANCE,,EQ,CASH,,,,,,,,1,0.05,1000,0,1,1\n"
        )
        result = parse_groww_instrument_csv(csv_text, "2026-12-11T10:00:00+05:30")
        self.assertTrue(result["valid"])
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["instruments"][0]["underlying"], "NIFTY")
        self.assertEqual(result["instruments"][0]["option_type"], "CE")
        self.assertEqual(result["instruments"][0]["lot_size"], 65)
        self.assertEqual(result["instruments"][1]["product"], "FUT")
        self.assertEqual(result["instruments"][1]["exchange"], "BSE")

    def test_rejects_missing_required_columns(self):
        result = parse_groww_instrument_csv("exchange,trading_symbol\nNSE,NIFTY", "2026-12-11T10:00:00+05:30")
        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"][0]["code"], "MISSING_COLUMNS")

    def test_rejects_invalid_metadata_row_without_inventing_values(self):
        csv_text = CSV_HEADER + (
            "NSE,123,NIFTY27JAN25000CE,NSE-NIFTY-28Jan27-25000-CE,,CE,FNO,,,,"
            "NIFTY,26000,not-a-date,25000,0,0,1800,0,1,1\n"
        )
        result = parse_groww_instrument_csv(csv_text, "2026-12-11T10:00:00+05:30")
        self.assertFalse(result["valid"])
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["errors"][0]["code"], "INVALID_INSTRUMENT_ROW")

    def test_invalid_reference_timestamp_is_rejected(self):
        result = parse_groww_instrument_csv(CSV_HEADER, "not-a-time")
        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"][0]["code"], "INVALID_AS_OF")


if __name__ == "__main__":
    unittest.main()
