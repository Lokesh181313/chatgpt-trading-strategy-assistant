import unittest
from unittest.mock import patch

from live_market import LiveMarketStore
from streaming_service import LiveStreamService


class FakeFyersAdapter:
    def __init__(self, on_message, on_status=None):
        self.on_message = on_message
        self.on_status = on_status

    def start(self, symbols, mode="SymbolUpdate"):
        self.on_status("CONNECTED", "fake test connection")
        self.on_message({"symbol": symbols[0], "lp": 101.5})

class FakeGrowwAdapter:
    def __init__(self, on_message, on_status=None):
        self.on_message = on_message
        self.on_status = on_status

    def start(self, instruments, feed_type="ltp"):
        self.on_status("CONNECTED", "fake test connection")
        item = instruments[0]
        self.on_message({
            "feed_type": "ltp",
            "data": {"ltp": {item["exchange"]: {
                item["segment"]: {str(item["exchange_token"]): {
                    "ltp": 88.2, "tsInMillis": 1797062400000
                }}
            }}}
        })


class LiveStreamServiceTests(unittest.TestCase):
    @patch("streaming_service.FyersDataStream", FakeFyersAdapter)
    def test_fyers_messages_enter_shared_tick_store(self):
        store = LiveMarketStore()
        service = LiveStreamService(store)
        service.start_fyers(["NSE:SBIN-EQ"])
        self.assertEqual(store.latest("NSE:SBIN-EQ")["ltp"], 101.5)

    @patch("streaming_service.GrowwDataStream", FakeGrowwAdapter)
    def test_groww_feed_tokens_map_to_common_symbol(self):
        store = LiveMarketStore()
        service = LiveStreamService(store)
        service.start_groww([{
            "exchange": "NSE", "segment": "CASH", "exchange_token": "2885"
        }])
        self.assertEqual(store.latest("NSE:CASH:2885")["ltp"], 88.2)

    @patch("streaming_service.FyersDataStream", FakeFyersAdapter)
    def test_fyers_adds_symbols_to_existing_stream(self):
        service = LiveStreamService()
        service.start_fyers(["NSE:RELIANCE-EQ"])
        added = []
        service._adapters["fyers"].subscribe = lambda symbols, mode="SymbolUpdate": added.extend(symbols) or {"symbols_added": len(symbols), "symbols_total": 3}
        result = service.subscribe_fyers(["NSE:NIFTY2631526000CE", "NSE:NIFTY2631526000PE"])
        self.assertEqual(added, ["NSE:NIFTY2631526000CE", "NSE:NIFTY2631526000PE"])
        self.assertEqual(result["symbols_added"], 2)

    def test_fyers_json_string_message_is_normalized_and_marks_first_tick(self):
        service = LiveStreamService()
        service._on_fyers_message('{"symbol":"NSE:RELIANCE-EQ","ltp":1284.7}')
        latest = service.store.latest("NSE:RELIANCE-EQ")
        self.assertEqual(latest["ltp"], 1284.7)
        self.assertTrue(service.status()["store"]["first_tick_received"])

    def test_connected_socket_is_distinct_from_first_tick(self):
        service = LiveStreamService()
        service._status_callback("fyers")("CONNECTED", "socket connected")
        status = service.status()
        self.assertTrue(status["store"]["connected"])
        self.assertFalse(status["store"]["first_tick_received"])
        self.assertTrue(status["providers"]["fyers"]["socket_connected"])

    @patch("streaming_service.FyersDataStream", FakeFyersAdapter)
    def test_duplicate_provider_stream_start_is_rejected(self):
        service = LiveStreamService()
        service.start_fyers(["NSE:SBIN-EQ"])
        with self.assertRaisesRegex(RuntimeError, "already been started"):
            service.start_fyers(["NSE:SBIN-EQ"])


if __name__ == "__main__":
    unittest.main()
