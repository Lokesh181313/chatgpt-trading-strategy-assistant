import json
import io
import tempfile
import unittest

from instrument_master import (
    InstrumentMaster,
    iter_json_object_pairs,
    normalize_groww_row,
    normalize_fyers_row,
    parse_fyers_json,
    parse_groww_csv,
)


class InstrumentMasterTests(unittest.TestCase):
    def test_groww_equity_normalizes_by_isin(self):
        item = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "NSE-RELIANCE",
            "trading_symbol": "RELIANCE", "name": "Reliance Industries",
            "instrument_type": "EQ", "segment": "CASH",
            "isin": "INE002A01018", "exchange_token": "2885",
            "lot_size": "1", "tick_size": "0.05"
        })
        self.assertEqual(item.instrument_type, "EQUITY")
        self.assertEqual(item.canonical_id, "EQ:NSE:ISIN:INE002A01018")
        self.assertEqual(item.provider_token, "2885")

    def test_fyers_equity_matches_groww_canonical_id(self):
        item = normalize_fyers_row("NSE:RELIANCE-EQ", {
            "exchangeName": "NSE", "symTicker": "NSE:RELIANCE-EQ",
            "symDetails": "Reliance Industries", "exInstType": 0,
            "isin": "INE002A01018", "fyToken": "10100000002885",
            "minLotSize": 1, "tickSize": 0.05, "tradeStatus": 1
        }, "NSE_CM")
        groww = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "NSE-RELIANCE",
            "instrument_type": "EQ", "segment": "CASH",
            "isin": "INE002A01018", "exchange_token": "2885"
        })
        self.assertEqual(item.canonical_id, groww.canonical_id)
        self.assertTrue(item.active)

    def test_option_canonical_id_uses_contract_dimensions(self):
        groww = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "NSE-NIFTY-2027-25000-CE",
            "instrument_type": "CE", "option_type": "CE", "segment": "FNO",
            "underlying_symbol": "NIFTY", "expiry_date": "2027-01-28",
            "strike_price": "25000", "lot_size": "65"
        })
        fyers = normalize_fyers_row("NSE:NIFTY27JAN25000CE", {
            "exchangeName": "NSE", "symTicker": "NSE:NIFTY27JAN25000CE",
            "symDetails": "NIFTY", "exInstType": 2, "optType": "CE",
            "underSym": "NIFTY", "expiryDate": "2027-01-28",
            "strikePrice": 25000, "minLotSize": 65, "tickSize": 0.05
        }, "NSE_FO")
        self.assertEqual(groww.canonical_id, fyers.canonical_id)

    def test_groww_csv_requires_header_and_parses_rows(self):
        content = (
            "exchange,exchange_token,trading_symbol,groww_symbol,name,instrument_type,segment,isin,lot_size,tick_size\n"
            "NSE,2885,RELIANCE,NSE-RELIANCE,Reliance,EQ,CASH,INE002A01018,1,0.05\n"
        )
        items = parse_groww_csv(content)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].symbol, "NSE-RELIANCE")

    def test_fyers_json_parses_keyed_symbol_master(self):
        content = json.dumps({"NSE:SBIN-EQ": {
            "exchangeName": "NSE", "symTicker": "NSE:SBIN-EQ",
            "symDetails": "State Bank of India", "isin": "INE062A01020",
            "fyToken": "10100000000001", "minLotSize": 1, "tickSize": 0.05,
            "tradeStatus": 1
        }})
        self.assertEqual(parse_fyers_json(content, "NSE_CM")[0].symbol, "NSE:SBIN-EQ")

    def test_duplicate_provider_symbol_is_quarantined(self):
        master = InstrumentMaster(cache_dir=tempfile.mkdtemp())
        first = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "DUP", "instrument_type": "EQ",
            "segment": "CASH", "isin": "INE000A01000"
        })
        second = normalize_groww_row({
            "exchange": "BSE", "groww_symbol": "DUP", "instrument_type": "EQ",
            "segment": "CASH", "isin": "INE000B01000"
        })
        master._replace_source("GROWW", [first, second], "2026-12-12T00:00:00+00:00")
        self.assertEqual(master.status()["sources"]["GROWW"]["instrument_count"], 0)
        self.assertEqual(master.status()["sources"]["GROWW"]["duplicate_symbol_collisions_quarantined"], 1)

    def test_search_filters_provider_and_exchange(self):
        master = InstrumentMaster(cache_dir=tempfile.mkdtemp())
        a = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "NSE-RELIANCE",
            "name": "Reliance Industries", "instrument_type": "EQ",
            "segment": "CASH", "isin": "INE002A01018"
        })
        b = normalize_fyers_row("NSE:RELIANCE-EQ", {
            "exchangeName": "NSE", "symTicker": "NSE:RELIANCE-EQ",
            "symDetails": "Reliance Industries", "isin": "INE002A01018"
        }, "NSE_CM")
        master._replace_source("GROWW", [a], "2026-12-12T00:00:00+00:00")
        master._replace_source("NSE_CM", [b], "2026-12-12T00:00:00+00:00")
        results = master.search("Reliance", provider="fyers", exchange="NSE")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["provider"], "fyers")

    def test_search_ranks_exact_underlying_before_company_name_substring(self):
        master = InstrumentMaster(cache_dir=tempfile.mkdtemp())
        items = [
            normalize_fyers_row("NSE:RCOM-BE", {
                "exchangeName": "NSE", "symTicker": "NSE:RCOM-BE",
                "symDetails": "RELIANCE COMMUNICATIONS L", "isin": "INE330H01018"
            }, "NSE_CM"),
            normalize_fyers_row("NSE:RELIANCE-EQ", {
                "exchangeName": "NSE", "symTicker": "NSE:RELIANCE-EQ",
                "symDetails": "RELIANCE INDUSTRIES LTD", "isin": "INE002A01018"
            }, "NSE_CM"),
        ]
        master._replace_source("NSE_CM", items, "2026-12-13T00:00:00+00:00")
        results = master.search(
            "RELIANCE", provider="fyers", exchange="NSE",
            instrument_type="EQUITY", limit=1
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["symbol"], "NSE:RELIANCE-EQ")

    def test_list_instruments_filters_and_paginates_stably(self):
        master = InstrumentMaster(cache_dir=tempfile.mkdtemp())
        items = [
            normalize_groww_row({
                "exchange": "NSE", "groww_symbol": "NSE-ZEN",
                "instrument_type": "EQ", "segment": "CASH", "isin": "INE000Z01000"
            }),
            normalize_groww_row({
                "exchange": "NSE", "groww_symbol": "NSE-ALPHA",
                "instrument_type": "EQ", "segment": "CASH", "isin": "INE000A01000"
            }),
            normalize_groww_row({
                "exchange": "BSE", "groww_symbol": "BSE-BETA",
                "instrument_type": "EQ", "segment": "CASH", "isin": "INE000B01000"
            }),
        ]
        master._replace_source("GROWW", items, "2026-12-12T00:00:00+00:00")
        page = master.list_instruments("groww", exchange="NSE", limit=1, offset=0)
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["results"][0]["symbol"], "NSE-ALPHA")
        self.assertTrue(page["has_more"])
        second = master.list_instruments("groww", exchange="NSE", limit=1, offset=1)
        self.assertEqual(second["results"][0]["symbol"], "NSE-ZEN")
        self.assertFalse(second["has_more"])


    def test_streaming_json_parser_handles_small_chunks_and_nested_values(self):
        source = io.StringIO('{"NSE:ABC-EQ":{"name":"Alpha","nested":{"x":1}},"NSE:XYZ-EQ":{"name":"Beta"}}')
        pairs = list(iter_json_object_pairs(source, chunk_size=7))
        self.assertEqual([key for key, _ in pairs], ["NSE:ABC-EQ", "NSE:XYZ-EQ"])
        self.assertEqual(pairs[0][1]["nested"]["x"], 1)

    def test_fyers_sqlite_catalogue_survives_object_restart(self):
        cache_dir = tempfile.mkdtemp()
        first = InstrumentMaster(cache_dir=cache_dir)
        item = normalize_fyers_row("NSE:SBIN-EQ", {
            "exchangeName": "NSE", "symTicker": "NSE:SBIN-EQ",
            "symDetails": "State Bank of India", "isin": "INE062A01020",
            "tradeStatus": 1
        }, "NSE_CM")
        first._replace_source("NSE_CM", [item], "2026-12-13T00:00:00+00:00")
        second = InstrumentMaster(cache_dir=cache_dir)
        found = second.search("State Bank", provider="fyers")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["symbol"], "NSE:SBIN-EQ")
        self.assertEqual(second.status()["sources"]["NSE_CM"]["instrument_count"], 1)

    def test_unknown_fyers_master_rejected(self):
        master = InstrumentMaster(cache_dir=tempfile.mkdtemp())
        with self.assertRaises(ValueError):
            master.refresh_fyers(["BAD_MASTER"])


    def test_cache_is_reloaded_after_master_object_restart(self):
        cache_dir = tempfile.mkdtemp()
        first = InstrumentMaster(cache_dir=cache_dir)
        item = normalize_groww_row({
            "exchange": "NSE", "groww_symbol": "NSE-RELIANCE",
            "name": "Reliance Industries", "instrument_type": "EQ",
            "segment": "CASH", "isin": "INE002A01018"
        })
        raw_csv = (
            "exchange,exchange_token,trading_symbol,groww_symbol,name,instrument_type,segment,isin,lot_size,tick_size\n"
            "NSE,2885,RELIANCE,NSE-RELIANCE,Reliance Industries,EQ,CASH,INE002A01018,1,0.05\n"
        )
        fetched = "2026-12-12T00:00:00+00:00"
        first._save_cache("GROWW", raw_csv)
        # Keep the fixture independent from wall-clock and exercise the actual
        # cache rehydration path using the cache metadata's fetch timestamp.
        import json
        from pathlib import Path
        cache_file = Path(cache_dir) / "GROWW.json"
        payload = json.loads(cache_file.read_text())
        payload["fetched_at"] = fetched
        cache_file.write_text(json.dumps(payload))
        second = InstrumentMaster(cache_dir=cache_dir)
        self.assertEqual(len(second.search("Reliance", provider="groww")), 1)
        self.assertIn("GROWW", second.status()["sources"])


if __name__ == "__main__":
    unittest.main()
