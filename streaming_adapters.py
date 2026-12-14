"""Optional SDK-backed streaming adapters; start only after user configuration."""
from __future__ import annotations

import json
import os
from threading import Thread
from typing import Callable


class StreamingConfigurationError(RuntimeError):
    pass


class FyersDataStream:
    """FYERS Data WebSocket wrapper. Callback receives provider-native messages."""

    def __init__(self, on_message: Callable[[dict], None], on_status=None):
        self.on_message = on_message
        self.on_status = on_status or (lambda *_: None)
        self._socket = None
        self._thread = None
        self._connected = False
        self._stop_requested = False
        self._symbols = set()

    def start(self, symbols: list[str], mode: str = "SymbolUpdate"):
        client_id = os.getenv("FYERS_CLIENT_ID")
        try:
            # Use the same encrypted Neon/SQLite token store as REST requests.
            # get_access_token returns the decrypted token to backend code only.
            from fyers_auth import get_access_token
            token = get_access_token()
        except Exception as exc:
            raise StreamingConfigurationError(
                "Could not load the stored FYERS access token."
            ) from exc
        if not client_id or not token:
            raise StreamingConfigurationError(
                "FYERS_CLIENT_ID and a stored FYERS access token are required."
            )
        max_symbols = int(os.getenv("FYERS_MAX_SYMBOLS", "100"))
        if max_symbols not in {100, 5000}:
            raise StreamingConfigurationError("FYERS_MAX_SYMBOLS must be 100 or 5000.")
        if not symbols or len(symbols) > max_symbols:
            raise ValueError(f"FYERS subscription must contain 1 to {max_symbols} symbols for the configured plan.")
        if mode not in {"SymbolUpdate", "DepthUpdate"}:
            raise ValueError("Unsupported FYERS stream mode.")
        try:
            from fyers_apiv3.FyersWebsocket import data_ws
        except ImportError as exc:
            raise StreamingConfigurationError(
                "Install fyers-apiv3 to enable FYERS streaming."
            ) from exc

        self._symbols = set(symbols)

        def on_connect():
            if self._stop_requested:
                return
            self._socket.subscribe(symbols=list(self._symbols), data_type=mode)
            self._connected = True
            self.on_status("CONNECTED", "FYERS data socket connected")
            self._socket.keep_running()

        def on_message(message):
            # SDK callbacks may provide decoded objects or JSON text.
            if isinstance(message, str):
                try:
                    message = json.loads(message)
                except (TypeError, ValueError):
                    return
            if isinstance(message, dict):
                self.on_message(message)

        def on_error(error):
            self.on_status("ERROR", "FYERS data socket reported an error")

        def on_close(message):
            self._connected = False
            self.on_status("DISCONNECTED", "FYERS data socket closed")

        self._socket = data_ws.FyersDataSocket(
            access_token=f"{client_id}:{token}",
            log_path="",
            litemode=False,
            write_to_file=False,
            reconnect=True,
            on_connect=on_connect,
            on_close=on_close,
            on_error=on_error,
            on_message=on_message,
            reconnect_retry=10,
        )
        self._thread = Thread(target=self._socket.connect, daemon=True)
        self._thread.start()

    def subscribe(self, symbols: list[str], mode: str = "SymbolUpdate"):
        """Add symbols to an active FYERS socket without restarting it."""
        if self._socket is None or not self._connected:
            raise RuntimeError("FYERS WebSocket is not connected; start the stream before adding symbols.")
        if mode not in {"SymbolUpdate", "DepthUpdate"}:
            raise ValueError("Unsupported FYERS stream mode.")
        values = list(dict.fromkeys(str(s).strip().upper() for s in symbols if str(s).strip()))
        if not values:
            raise ValueError("At least one valid FYERS symbol is required.")
        max_symbols = int(os.getenv("FYERS_MAX_SYMBOLS", "100"))
        if len(self._symbols.union(values)) > max_symbols:
            raise ValueError(f"FYERS subscription would exceed the configured {max_symbols}-symbol limit.")
        new_symbols = [symbol for symbol in values if symbol not in self._symbols]
        if not new_symbols:
            return {"symbols_added": 0, "symbols_total": len(self._symbols)}
        self._socket.subscribe(symbols=new_symbols, data_type=mode)
        self._symbols.update(new_symbols)
        return {"symbols_added": len(new_symbols), "symbols_total": len(self._symbols)}

    def stop(self):
        self._stop_requested = True
        socket = self._socket
        if socket is None:
            self.on_status("STOPPED", "FYERS stream was not connected")
            return
        close = getattr(socket, "close_connection", None)
        if not callable(close):
            self.on_status("STOP_UNAVAILABLE", "Installed FYERS SDK does not expose a supported close method")
            return
        try:
            close()
            self._connected = False
            self.on_status("STOPPED", "FYERS data socket close requested")
        except Exception:
            self.on_status("ERROR", "FYERS data socket could not be closed cleanly")


class GrowwDataStream:
    """Groww Feed wrapper. Instrument entries require exchange tokens from its master."""

    def __init__(self, on_message: Callable[[dict], None], on_status=None):
        self.on_message = on_message
        self.on_status = on_status or (lambda *_: None)
        self._feed = None
        self._thread = None

    def start(self, instruments: list[dict], feed_type: str = "ltp"):
        token = os.getenv("GROWW_ACCESS_TOKEN")
        if not token:
            raise StreamingConfigurationError("GROWW_ACCESS_TOKEN is required.")
        if not instruments or len(instruments) > 1000:
            raise ValueError("Groww subscription must contain 1 to 1000 instruments.")
        if feed_type not in {"ltp", "market_depth", "index_value"}:
            raise ValueError("Unsupported Groww feed type.")
        try:
            from growwapi import GrowwAPI, GrowwFeed
        except ImportError as exc:
            raise StreamingConfigurationError(
                "Install growwapi to enable Groww streaming."
            ) from exc

        api = GrowwAPI(token)
        self._feed = GrowwFeed(api)

        def on_data_received(meta):
            try:
                if feed_type == "ltp":
                    payload = self._feed.get_ltp()
                elif feed_type == "market_depth":
                    payload = self._feed.get_market_depth()
                else:
                    payload = self._feed.get_index_value()
                self.on_message({"metadata": meta, "data": payload, "feed_type": feed_type})
            except Exception:
                self.on_status("ERROR", "Groww feed callback could not read latest data")

        subscribe = {
            "ltp": self._feed.subscribe_ltp,
            "market_depth": self._feed.subscribe_market_depth,
            "index_value": self._feed.subscribe_index_value,
        }[feed_type]
        subscribe(instruments, on_data_received=on_data_received)
        self.on_status("CONNECTING", "Groww feed subscription requested")
        self._thread = Thread(target=self._feed.consume, daemon=True)
        self._thread.start()

    def stop(self):
        self.on_status("STOP_REQUESTED", "Use the matching Groww unsubscribe method before stopping the feed")
