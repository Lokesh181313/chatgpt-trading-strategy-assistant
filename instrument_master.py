"""Official Groww/FYERS instrument-master ingestion and cross-broker normalization.

Downloads only fixed public broker master URLs. No symbols are constructed for API use:
provider-native identifiers are preserved exactly as published by each master.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any


GROWW_MASTER_URL = "https://growwapi-assets.groww.in/instruments/instrument.csv"
FYERS_MASTERS = {
    "NSE_CM": "https://public.fyers.in/sym_details/NSE_CM_sym_master.json",
    "NSE_FO": "https://public.fyers.in/sym_details/NSE_FO_sym_master.json",
    "NSE_CD": "https://public.fyers.in/sym_details/NSE_CD_sym_master.json",
    "NSE_COM": "https://public.fyers.in/sym_details/NSE_COM_sym_master.json",
    "BSE_CM": "https://public.fyers.in/sym_details/BSE_CM_sym_master.json",
    "BSE_FO": "https://public.fyers.in/sym_details/BSE_FO_sym_master.json",
    "MCX_COM": "https://public.fyers.in/sym_details/MCX_COM_sym_master.json",
}


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result if result and result.lower() not in {"nan", "none", "null"} else None


def _number(value: Any, cast=float):
    text = _clean(value)
    if text is None:
        return None
    try:
        return cast(float(text)) if cast is int else cast(text)
    except (TypeError, ValueError):
        return None


def _date(value: Any) -> str | None:
    text = _clean(value)
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d").date().isoformat()
        except ValueError:
            try:
                return datetime.fromtimestamp(float(text), tz=timezone.utc).date().isoformat()
            except (ValueError, OSError):
                return None


def _instrument_type(raw_type: str | None, option_type: str | None, expiry: str | None) -> str:
    typ = (raw_type or "").upper()
    opt = (option_type or "").upper()
    if opt in {"CE", "PE"} or typ in {"CE", "PE"}:
        return "OPTION"
    if "FUT" in typ or (expiry and typ not in {"EQ", "INDEX"}):
        return "FUTURE"
    if typ in {"INDEX", "IDX"} or "INDEX" in typ:
        return "INDEX"
    if typ in {"EQ", "EQUITY", "STOCK", "BE", "BZ", "A", "B"}:
        return "EQUITY"
    return typ or "UNKNOWN"


@dataclass(frozen=True)
class Instrument:
    canonical_id: str
    exchange: str
    segment: str
    symbol: str
    display_name: str | None
    instrument_type: str
    expiry: str | None = None
    strike: float | None = None
    option_type: str | None = None
    lot_size: int | None = None
    tick_size: float | None = None
    isin: str | None = None
    underlying: str | None = None
    provider: str | None = None
    provider_token: str | None = None
    active: bool | None = None
    source_master: str | None = None

    def to_dict(self):
        return asdict(self)


def _canonical(exchange, isin, symbol, typ, underlying, expiry, strike, option_type):
    ex = (exchange or "UNKNOWN").upper()
    if typ == "EQUITY" and isin:
        return f"EQ:{ex}:ISIN:{isin.upper()}"
    if typ == "OPTION":
        return "OPT:" + ":".join(map(str, [
            ex, (underlying or symbol or "UNKNOWN").upper(), expiry or "NOEXP",
            strike if strike is not None else "NOSTRIKE", (option_type or "UNKNOWN").upper()
        ]))
    if typ == "FUTURE":
        return f"FUT:{ex}:{(underlying or symbol or 'UNKNOWN').upper()}:{expiry or 'NOEXP'}"
    if isin:
        return f"{typ}:{ex}:ISIN:{isin.upper()}"
    return f"{typ}:{ex}:{(symbol or 'UNKNOWN').upper()}"


def normalize_groww_row(row: dict, master_name="GROWW") -> Instrument | None:
    exchange = _clean(row.get("exchange"))
    symbol = _clean(row.get("groww_symbol")) or _clean(row.get("trading_symbol"))
    if not exchange or not symbol:
        return None
    raw_type = _clean(row.get("instrument_type"))
    option_type = _clean(row.get("option_type"))
    expiry = _date(row.get("expiry_date"))
    typ = _instrument_type(raw_type, option_type, expiry)
    underlying = _clean(row.get("underlying_symbol"))
    isin = _clean(row.get("isin"))
    strike = _number(row.get("strike_price"))
    segment = (_clean(row.get("segment")) or "UNKNOWN").upper()
    return Instrument(
        canonical_id=_canonical(exchange, isin, symbol, typ, underlying, expiry, strike, option_type),
        exchange=exchange.upper(), segment=segment, symbol=symbol,
        display_name=_clean(row.get("name")) or _clean(row.get("trading_symbol")),
        instrument_type=typ, expiry=expiry, strike=strike,
        option_type=option_type.upper() if option_type else None,
        lot_size=_number(row.get("lot_size"), int),
        tick_size=_number(row.get("tick_size")), isin=isin,
        underlying=underlying, provider="groww",
        provider_token=_clean(row.get("exchange_token")),
        active=not str(row.get("is_reserved", "")).strip().lower() in {"1", "true"},
        source_master=master_name,
    )


def normalize_fyers_row(symbol: str, row: dict, master_name: str) -> Instrument | None:
    exchange_name = _clean(row.get("exchangeName"))
    exchange = exchange_name or {1: "NSE", 2: "NSE", 3: "BSE", 10: "MCX"}.get(
        _number(row.get("exchange"), int), "UNKNOWN"
    )
    if exchange == "UNKNOWN":
        exchange = "NSE" if master_name.startswith("NSE") else (
            "BSE" if master_name.startswith("BSE") else "MCX"
        )
    ticker = _clean(row.get("symTicker")) or symbol
    if not ticker:
        return None
    segment = master_name.split("_", 1)[-1]
    option_type = _clean(row.get("optType"))
    expiry = _date(row.get("expiryDate"))
    raw_type = _clean(row.get("exInstType"))
    # FYERS numeric instrument-type codes are not stable across asset classes;
    # prefer explicit symbology supplied by the authoritative master.
    upper_ticker = ticker.upper()
    if option_type in {"CE", "PE"}:
        raw_type = "OPTION"
    elif upper_ticker.endswith("FUT") or (expiry and option_type not in {"CE", "PE"}):
        raw_type = "FUTURE"
    elif upper_ticker.endswith("-INDEX"):
        raw_type = "INDEX"
    elif any(upper_ticker.endswith(suffix) for suffix in ("-EQ", "-BE", "-BZ", "-A", "-B", "-T")):
        raw_type = "EQUITY"
    typ = _instrument_type(raw_type, option_type, expiry)
    underlying = _clean(row.get("underSym")) or _clean(row.get("exSymbol"))
    isin = _clean(row.get("isin"))
    strike = _number(row.get("strikePrice"))
    trade_status = _number(row.get("tradeStatus"), int)
    return Instrument(
        canonical_id=_canonical(exchange, isin, ticker, typ, underlying, expiry, strike, option_type),
        exchange=exchange.upper(), segment=segment.upper(), symbol=ticker,
        display_name=_clean(row.get("symDetails")) or _clean(row.get("symbolDesc")),
        instrument_type=typ, expiry=expiry, strike=strike,
        option_type=option_type.upper() if option_type and option_type != "XX" else None,
        lot_size=_number(row.get("minLotSize"), int),
        tick_size=_number(row.get("tickSize")), isin=isin,
        underlying=underlying, provider="fyers",
        provider_token=_clean(row.get("fyToken")) or _clean(row.get("exToken")),
        active=(trade_status == 1) if trade_status is not None else None,
        source_master=master_name,
    )


def parse_groww_csv(content: str) -> list[Instrument]:
    reader = csv.DictReader(io.StringIO(content))
    required = {"exchange", "groww_symbol", "segment"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValueError("Groww instrument CSV is missing expected header columns.")
    return [item for row in reader if (item := normalize_groww_row(row)) is not None]


def parse_fyers_json(content: str, master_name: str) -> list[Instrument]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid FYERS {master_name} JSON master.") from exc
    if not isinstance(data, dict):
        raise ValueError(f"FYERS {master_name} master must be a JSON object.")
    result = []
    for symbol, row in data.items():
        if isinstance(row, dict):
            item = normalize_fyers_row(symbol, row, master_name)
            if item:
                result.append(item)
    return result


class InstrumentMaster:
    def __init__(self, cache_dir: str | None = None, timeout: int = 30):
        self.cache_dir = Path(cache_dir or os.getenv(
            "INSTRUMENT_MASTER_CACHE_DIR", "/tmp/indian-market-instrument-master"
        ))
        self.timeout = timeout
        self._lock = RLock()
        self._records: dict[str, dict[str, Instrument]] = {}
        self._source_status: dict[str, dict] = {}
        self._load_existing_caches()

    def _load_existing_caches(self):
        """Rehydrate the last successful masters after a process restart."""
        for name in ["GROWW", *FYERS_MASTERS.keys()]:
            cached = self._load_cache(name)
            if not cached:
                continue
            content, fetched_at = cached
            try:
                records = (
                    parse_groww_csv(content) if name == "GROWW"
                    else parse_fyers_json(content, name)
                )
                if not records:
                    continue
                self._replace_source(name, records, fetched_at)
                try:
                    fetched_date = datetime.fromisoformat(fetched_at).date()
                except ValueError:
                    fetched_date = date.min
                if fetched_date != date.today():
                    self._source_status[name]["status"] = "STALE_CACHE"
            except (ValueError, TypeError, KeyError):
                self._source_status[name] = {"status": "CACHE_INVALID"}

    def _download(self, url: str) -> str:
        request = urllib.request.Request(url, headers={"User-Agent": "IndianMarketIntelligence/1.0"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return response.read().decode("utf-8-sig")

    def _save_cache(self, name: str, content: str):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.cache_dir / f"{name}.json"
        fd, temp_path = tempfile.mkstemp(dir=str(self.cache_dir), prefix=f".{name}-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"fetched_at": datetime.now(timezone.utc).isoformat(), "content": content}, handle)
            os.replace(temp_path, target)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def _load_cache(self, name: str) -> tuple[str, str] | None:
        target = self.cache_dir / f"{name}.json"
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
            return payload["content"], payload["fetched_at"]
        except (OSError, KeyError, json.JSONDecodeError, TypeError):
            return None

    def _replace_source(self, name: str, instruments: list[Instrument], fetched_at: str):
        # Keep provider-native identifiers unique within each source. Conflicts are
        # quarantined instead of silently choosing one row.
        by_symbol: dict[str, Instrument] = {}
        collisions = set()
        for item in instruments:
            key = item.symbol
            if key in by_symbol and by_symbol[key] != item:
                collisions.add(key)
            else:
                by_symbol[key] = item
        for key in collisions:
            by_symbol.pop(key, None)
        with self._lock:
            self._records[name] = by_symbol
            self._source_status[name] = {
                "status": "READY",
                "fetched_at": fetched_at,
                "instrument_count": len(by_symbol),
                "duplicate_symbol_collisions_quarantined": len(collisions),
                "source": "official_broker_master",
            }

    def refresh_groww(self):
        name = "GROWW"
        try:
            content = self._download(GROWW_MASTER_URL)
            records = parse_groww_csv(content)
            if not records:
                raise ValueError("Groww instrument master returned no valid instruments.")
            fetched = datetime.now(timezone.utc).isoformat()
            self._save_cache(name, content)
            self._replace_source(name, records, fetched)
        except Exception as exc:
            cached = self._load_cache(name)
            if cached:
                content, fetched = cached
                records = parse_groww_csv(content)
                self._replace_source(name, records, fetched)
                self._source_status[name]["status"] = "STALE_CACHE"
                self._source_status[name]["last_refresh_error"] = type(exc).__name__
            else:
                with self._lock:
                    self._source_status[name] = {"status": "ERROR", "error": type(exc).__name__}
                raise
        return self.status()

    def refresh_fyers(self, masters: list[str] | None = None):
        selected = masters or list(FYERS_MASTERS)
        unknown = set(selected) - set(FYERS_MASTERS)
        if unknown:
            raise ValueError(f"Unsupported FYERS master names: {sorted(unknown)}")
        for name in selected:
            try:
                content = self._download(FYERS_MASTERS[name])
                records = parse_fyers_json(content, name)
                if not records:
                    raise ValueError(f"FYERS {name} master returned no valid instruments.")
                fetched = datetime.now(timezone.utc).isoformat()
                self._save_cache(name, content)
                self._replace_source(name, records, fetched)
            except Exception as exc:
                cached = self._load_cache(name)
                if cached:
                    content, fetched = cached
                    records = parse_fyers_json(content, name)
                    self._replace_source(name, records, fetched)
                    self._source_status[name]["status"] = "STALE_CACHE"
                    self._source_status[name]["last_refresh_error"] = type(exc).__name__
                else:
                    with self._lock:
                        self._source_status[name] = {"status": "ERROR", "error": type(exc).__name__}
        return self.status()

    def status(self):
        with self._lock:
            return {
                "sources": {key: dict(value) for key, value in self._source_status.items()},
                "total_provider_instruments": sum(len(value) for value in self._records.values()),
                "cache_dir": str(self.cache_dir),
            }

    def search(self, query: str, provider: str | None = None, exchange: str | None = None,
               segment: str | None = None, instrument_type: str | None = None, limit: int = 50):
        if not query or len(query.strip()) < 1:
            raise ValueError("query must not be empty")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        q = query.strip().lower()
        results = []
        with self._lock:
            sources = list(self._records.items())
        for source, records in sources:
            for item in records.values():
                if provider and (item.provider or "").lower() != provider.lower():
                    continue
                if exchange and item.exchange != exchange.upper():
                    continue
                if segment and item.segment != segment.upper():
                    continue
                if instrument_type and item.instrument_type != instrument_type.upper():
                    continue
                haystack = " ".join(filter(None, [
                    item.symbol, item.display_name, item.isin, item.underlying, item.canonical_id
                ])).lower()
                if q in haystack:
                    results.append(item.to_dict())
        results.sort(key=lambda x: (x["provider"] or "", x["exchange"], x["symbol"]))
        return results[:limit]

    def list_instruments(
        self, provider: str, exchange: str = "NSE", segment: str | None = None,
        instrument_type: str = "EQUITY", query: str | None = None,
        limit: int = 50, offset: int = 0, active_only: bool = True,
    ):
        """Return a stable, paginated slice of loaded official broker instruments."""
        if provider.lower() not in {"groww", "fyers"}:
            raise ValueError("provider must be groww or fyers")
        if exchange.upper() not in {"NSE", "BSE", "MCX"}:
            raise ValueError("exchange must be NSE, BSE or MCX")
        if not 1 <= limit <= 5000 or offset < 0:
            raise ValueError("limit must be 1..5000 and offset must be non-negative")
        q = query.strip().lower() if query else None
        with self._lock:
            sources = list(self._records.values())
        matches = []
        for records in sources:
            for item in records.values():
                if (item.provider or "").lower() != provider.lower():
                    continue
                if item.exchange != exchange.upper():
                    continue
                if segment and item.segment.upper() != segment.upper():
                    continue
                if instrument_type and item.instrument_type.upper() != instrument_type.upper():
                    continue
                if active_only and item.active is False:
                    continue
                if q:
                    haystack = " ".join(filter(None, [
                        item.symbol, item.display_name, item.isin, item.underlying
                    ])).lower()
                    if q not in haystack:
                        continue
                matches.append(item.to_dict())
        matches.sort(key=lambda item: item["symbol"])
        total = len(matches)
        return {
            "provider": provider.lower(), "exchange": exchange.upper(),
            "instrument_type": instrument_type.upper(), "total": total,
            "offset": offset, "limit": limit,
            "has_more": offset + limit < total,
            "results": matches[offset:offset + limit],
        }

    def cross_broker_matches(self, canonical_id: str):
        matches = []
        with self._lock:
            for source in self._records.values():
                for item in source.values():
                    if item.canonical_id == canonical_id:
                        matches.append(item.to_dict())
        return matches


instrument_master = InstrumentMaster()
