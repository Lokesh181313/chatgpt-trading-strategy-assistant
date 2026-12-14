"""Coordinates broker streams and feeds normalized ticks into the shared store."""
from __future__ import annotations

from live_market import LiveMarketStore, normalize_tick
from streaming_adapters import FyersDataStream, GrowwDataStream


class LiveStreamService:
    def __init__(self, store: LiveMarketStore | None = None):
        self.store = store or LiveMarketStore()
        self._adapters = {}
        self._statuses = {
            "groww": {"status": "STOPPED"},
            "fyers": {"status": "STOPPED"},
        }

    def _status_callback(self, provider):
        def update(status, message):
            connected = status == "CONNECTED"
            if status in {"DISCONNECTED", "STOPPED", "ERROR"}:
                connected = False
            self.store.set_provider_connection(provider, connected)
            prior = self._statuses.get(provider, {})
            self._statuses[provider] = {
                **prior,
                "status": status,
                "message": message,
                "socket_connected": connected,
            }
        return update

    def _on_fyers_message(self, message):
        if isinstance(message, str):
            import json
            try:
                message = json.loads(message)
            except (TypeError, ValueError):
                return
        if not isinstance(message, dict):
            return
        symbol = message.get("symbol") or message.get("n") or message.get("name")
        if not symbol:
            return
        try:
            self.store.ingest(normalize_tick("fyers", symbol, message))
            current = self._statuses.get("fyers", {})
            self._statuses["fyers"] = {
                **current,
                "first_tick_received": True,
                "status": "FIRST_TICK_RECEIVED",
            }
        except (TypeError, ValueError):
            return

    def _on_groww_message(self, message, instruments):
        data = message.get("data", {})
        feed_type = message.get("feed_type")
        if feed_type not in {"ltp", "index_value"} or not isinstance(data, dict):
            return
        root = data.get("ltp", data) if feed_type == "ltp" else data
        token_map = {
            (item["exchange"], item["segment"], str(item["exchange_token"])):
                f'{item["exchange"]}:{item["segment"]}:{item["exchange_token"]}'
            for item in instruments
        }
        for exchange, segments in root.items():
            if not isinstance(segments, dict):
                continue
            for segment, tokens in segments.items():
                if not isinstance(tokens, dict):
                    continue
                for token, quote in tokens.items():
                    if not isinstance(quote, dict):
                        continue
                    symbol = token_map.get((exchange, segment, str(token)))
                    if not symbol:
                        continue
                    price_payload = {
                        "ltp": quote.get("ltp", quote.get("value")),
                        "tsInMillis": quote.get("tsInMillis"),
                    }
                    try:
                        self.store.ingest(normalize_tick("groww", symbol, price_payload))
                    except ValueError:
                        continue

    def start_fyers(self, symbols, mode="SymbolUpdate"):
        if "fyers" in self._adapters:
            raise RuntimeError("FYERS stream has already been started in this process.")
        adapter = FyersDataStream(
            on_message=self._on_fyers_message,
            on_status=self._status_callback("fyers"),
        )
        self._statuses["fyers"] = {
            "status": "START_REQUESTED",
            "symbols_requested": len(symbols),
            "mode": mode,
            "socket_connected": False,
            "first_tick_received": False,
        }
        try:
            adapter.start(symbols, mode=mode)
        except Exception:
            self._statuses["fyers"] = {
                "status": "ERROR",
                "socket_connected": False,
                "first_tick_received": False,
            }
            self.store.set_provider_connection("fyers", False)
            raise
        self._adapters["fyers"] = adapter

    def subscribe_fyers(self, symbols, mode="SymbolUpdate"):
        adapter = self._adapters.get("fyers")
        if adapter is None:
            raise RuntimeError("FYERS stream is not running. Start the stream before subscribing option contracts.")
        result = adapter.subscribe(symbols, mode=mode)
        current = self._statuses.get("fyers", {})
        self._statuses["fyers"] = {
            **current,
            "symbols_requested": result["symbols_total"],
            "symbols_added": result["symbols_added"],
        }
        return result

    def stop_fyers(self):
        adapter = self._adapters.get("fyers")
        if adapter is None:
            self._statuses["fyers"] = {"status": "STOPPED", "message": "No FYERS stream is running."}
            return self._statuses["fyers"]
        adapter.stop()
        self._adapters.pop("fyers", None)
        return self._statuses["fyers"]

    def start_groww(self, instruments, feed_type="ltp"):
        if "groww" in self._adapters:
            raise RuntimeError("Groww stream has already been started in this process.")
        adapter = GrowwDataStream(
            on_message=lambda msg: self._on_groww_message(msg, instruments),
            on_status=self._status_callback("groww"),
        )
        self._statuses["groww"] = {
            "status": "START_REQUESTED",
            "symbols_requested": len(instruments),
            "feed_type": feed_type,
        }
        adapter.start(instruments, feed_type=feed_type)
        self._adapters["groww"] = adapter

    def status(self):
        return {
            "providers": dict(self._statuses),
            "store": self.store.status(),
            "note": "START_REQUESTED is not confirmation of an authenticated live feed.",
        }
