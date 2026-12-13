"""Official Groww/FYERS instrument-master ingestion and cross-broker normalization.

Downloads only fixed public broker master URLs. No symbols are constructed for API use:
provider-native identifiers are preserved exactly as published by each master.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import tempfile
import sqlite3
import urllib.request
from dataclasses import asdict, dataclass
from contextlib import contextmanager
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



def iter_json_object_pairs(stream, chunk_size: int = 65536):
    """Yield key/value pairs from a top-level JSON object without loading the file."""
    decoder = json.JSONDecoder()
    buffer = ""
    position = 0
    eof = False

    def fill():
        nonlocal buffer, position, eof
        if position:
            buffer = buffer[position:]
            position = 0
        chunk = stream.read(chunk_size)
        if not chunk:
            eof = True
            return
        buffer += chunk

    def skip_space():
        nonlocal position
        while True:
            while position < len(buffer) and buffer[position].isspace():
                position += 1
            if position < len(buffer) or eof:
                return
            fill()

    def decode_value():
        nonlocal position
        while True:
            skip_space()
            try:
                value, end = decoder.raw_decode(buffer, position)
                position = end
                return value
            except json.JSONDecodeError:
                if eof:
                    raise ValueError("Malformed or truncated JSON instrument master.")
                fill()

    skip_space()
    if position >= len(buffer) or buffer[position] != "{":
        raise ValueError("FYERS instrument master must be a JSON object.")
    position += 1
    first = True
    while True:
        skip_space()
        if position < len(buffer) and buffer[position] == "}":
            position += 1
            return
        if not first:
            if position >= len(buffer) or buffer[position] != ",":
                raise ValueError("Malformed FYERS instrument master object.")
            position += 1
            skip_space()
        key = decode_value()
        if not isinstance(key, str):
            raise ValueError("FYERS instrument master keys must be strings.")
        skip_space()
        if position >= len(buffer) or buffer[position] != ":":
            raise ValueError("Malformed FYERS instrument master key/value pair.")
        position += 1
        value = decode_value()
        yield key, value
        first = False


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
    """Disk-backed instrument catalogue; FYERS JSON is parsed incrementally."""

    def __init__(self, cache_dir: str | None = None, timeout: int = 30):
        self.cache_dir = Path(cache_dir or os.getenv(
            "INSTRUMENT_MASTER_CACHE_DIR", "/tmp/indian-market-instrument-master"
        ))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self._lock = RLock()
        self._db_path = self.cache_dir / "instruments.sqlite3"
        self._postgres_enabled = bool(os.getenv("DATABASE_URL", "").strip())
        self._records: dict[str, dict[str, Instrument]] = {}
        self._source_status: dict[str, dict] = {}
        self._init_db()
        self._load_groww_cache()
        self._load_db_status()

    def _connect(self):
        connection = sqlite3.connect(str(self._db_path), timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _db(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _init_db(self):
        with self._db() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS instruments (
                    source TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (source, symbol)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS instrument_source_status (
                    source TEXT PRIMARY KEY,
                    status_json TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_instruments_source_symbol ON instruments(source, symbol)")

    def _pg_connect(self):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("PostgreSQL driver is required when DATABASE_URL is configured.") from exc
        return psycopg.connect(os.environ["DATABASE_URL"].strip(), connect_timeout=10, sslmode="require")

    def _load_db_status(self):
        if self._postgres_enabled:
            with self._pg_connect() as db:
                rows = db.execute(
                    "SELECT source, status_json FROM app_private.market_instrument_master_status"
                ).fetchall()
            for row in rows:
                value = row[1]
                self._source_status[row[0]] = value if isinstance(value, dict) else json.loads(value)
            return
        with self._db() as db:
            for row in db.execute("SELECT source, status_json FROM instrument_source_status"):
                try:
                    self._source_status[row["source"]] = json.loads(row["status_json"])
                except (TypeError, json.JSONDecodeError):
                    self._source_status[row["source"]] = {"status": "CACHE_INVALID"}

    def _set_source_status(self, name: str, status: dict):
        self._source_status[name] = status
        if self._postgres_enabled:
            with self._pg_connect() as db:
                db.execute(
                    """INSERT INTO app_private.market_instrument_master_status(source,status_json)
                       VALUES(%s,%s::jsonb) ON CONFLICT(source) DO UPDATE
                       SET status_json=EXCLUDED.status_json, updated_at=NOW()""",
                    (name, json.dumps(status, separators=(",", ":"))),
                )
            return
        with self._db() as db:
            db.execute(
                "INSERT INTO instrument_source_status(source,status_json) VALUES(?,?) "
                "ON CONFLICT(source) DO UPDATE SET status_json=excluded.status_json",
                (name, json.dumps(status, separators=(",", ":"))),
            )

    def _persist_sqlite_source_to_postgres(self, name: str):
        """Copy one completed local staging source to durable Neon storage in bounded batches."""
        if not self._postgres_enabled:
            return
        with self._pg_connect() as pg:
            pg.execute("DELETE FROM app_private.market_instrument_master_records WHERE source=%s", (name,))
            with self._db() as local:
                local_cursor = local.execute(
                    "SELECT symbol, payload FROM instruments WHERE source=? ORDER BY symbol", (name,)
                )
                while True:
                    batch = local_cursor.fetchmany(500)
                    if not batch:
                        break
                    with pg.cursor() as pg_cursor:
                        pg_cursor.executemany(
                            """INSERT INTO app_private.market_instrument_master_records(source,symbol,payload)
                               VALUES(%s,%s,%s::jsonb) ON CONFLICT(source,symbol) DO UPDATE
                               SET payload=EXCLUDED.payload, updated_at=NOW()""",
                            [(name, row["symbol"], row["payload"]) for row in batch],
                        )

    def _load_groww_cache(self):
        cached = self._load_cache("GROWW")
        if not cached:
            return
        content, fetched_at = cached
        try:
            records = parse_groww_csv(content)
            if records:
                self._replace_source("GROWW", records, fetched_at)
        except (ValueError, TypeError, KeyError):
            self._source_status["GROWW"] = {"status": "CACHE_INVALID"}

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
        if name.startswith("NSE_") or name.startswith("BSE_") or name.startswith("MCX_"):
            with self._db() as db:
                db.execute("DELETE FROM instruments WHERE source=?", (name,))
                db.executemany(
                    "INSERT OR REPLACE INTO instruments(source,symbol,payload) VALUES(?,?,?)",
                    [(name, item.symbol, json.dumps(item.to_dict(), separators=(",", ":"))) for item in by_symbol.values()],
                )
            self._persist_sqlite_source_to_postgres(name)
        else:
            self._records[name] = by_symbol
        self._set_source_status(name, {
            "status": "READY", "fetched_at": fetched_at,
            "instrument_count": len(by_symbol),
            "duplicate_symbol_collisions_quarantined": len(collisions),
            "source": "official_broker_master",
        })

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
                self._set_source_status(name, self._source_status[name])
            else:
                self._set_source_status(name, {"status": "ERROR", "error": type(exc).__name__})
                raise
        return self.status()

    def refresh_fyers(self, masters: list[str] | None = None):
        selected = masters or list(FYERS_MASTERS)
        unknown = set(selected) - set(FYERS_MASTERS)
        if unknown:
            raise ValueError(f"Unsupported FYERS master names: {sorted(unknown)}")
        for name in selected:
            try:
                request = urllib.request.Request(
                    FYERS_MASTERS[name],
                    headers={"User-Agent": "IndianMarketIntelligence/1.0"},
                )
                fetched = datetime.now(timezone.utc).isoformat()
                count = 0
                collisions = set()
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    with self._db() as db:
                        db.execute("DROP TABLE IF EXISTS temp.fyers_stage")
                        db.execute("DROP TABLE IF EXISTS temp.fyers_collisions")
                        db.execute("CREATE TEMP TABLE fyers_stage(symbol TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                        db.execute("CREATE TEMP TABLE fyers_collisions(symbol TEXT PRIMARY KEY)")
                        for symbol, row in iter_json_object_pairs(io.TextIOWrapper(response, encoding="utf-8-sig")):
                            if not isinstance(row, dict):
                                continue
                            item = normalize_fyers_row(symbol, row, name)
                            if item is None:
                                continue
                            payload = json.dumps(item.to_dict(), separators=(",", ":"))
                            already_quarantined = db.execute(
                                "SELECT 1 FROM fyers_collisions WHERE symbol=?", (item.symbol,)
                            ).fetchone()
                            if not already_quarantined:
                                inserted = db.execute(
                                    "INSERT OR IGNORE INTO fyers_stage(symbol,payload) VALUES(?,?)",
                                    (item.symbol, payload),
                                ).rowcount
                                if not inserted:
                                    prior = db.execute(
                                        "SELECT payload FROM fyers_stage WHERE symbol=?", (item.symbol,)
                                    ).fetchone()
                                    if prior and prior["payload"] != payload:
                                        db.execute("DELETE FROM fyers_stage WHERE symbol=?", (item.symbol,))
                                        db.execute(
                                            "INSERT OR IGNORE INTO fyers_collisions(symbol) VALUES(?)",
                                            (item.symbol,),
                                        )
                            count += 1
                        valid_count = db.execute("SELECT COUNT(*) FROM fyers_stage").fetchone()[0]
                        collision_count = db.execute("SELECT COUNT(*) FROM fyers_collisions").fetchone()[0]
                        if valid_count == 0:
                            raise ValueError(f"FYERS {name} master returned no valid instruments.")
                        db.execute("DELETE FROM instruments WHERE source=?", (name,))
                        db.execute(
                            "INSERT INTO instruments(source,symbol,payload) "
                            "SELECT ?,s.symbol,s.payload FROM fyers_stage s "
                            "WHERE NOT EXISTS (SELECT 1 FROM fyers_collisions c WHERE c.symbol=s.symbol)",
                            (name,),
                        )
                # Publish the completed source to Neon only after local staging succeeds.
                # The Postgres transaction replaces the source atomically for readers.
                self._persist_sqlite_source_to_postgres(name)
                self._set_source_status(name, {
                    "status": "READY", "fetched_at": fetched,
                    "instrument_count": valid_count,
                    "duplicate_symbol_collisions_quarantined": collision_count,
                    "source": "official_broker_master",
                    "ingestion": "STREAMING_JSON_TO_SQLITE",
                })
            except Exception as exc:
                logging.exception("FYERS instrument master refresh failed for %s", name)
                existing = self._source_status.get(name)
                if existing and existing.get("status") in {"READY", "STALE_CACHE"}:
                    stale = dict(existing)
                    stale["status"] = "STALE_CACHE"
                    stale["last_refresh_error"] = type(exc).__name__
                    self._set_source_status(name, stale)
                else:
                    self._set_source_status(name, {"status": "ERROR", "error": type(exc).__name__})
        return self.status()

    def _source_count(self, name: str) -> int:
        if self._postgres_enabled:
            with self._pg_connect() as db:
                row = db.execute(
                    "SELECT COUNT(*) FROM app_private.market_instrument_master_records WHERE source=%s",
                    (name,),
                ).fetchone()
            return row[0]
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM instruments WHERE source=?", (name,)).fetchone()[0]

    def status(self):
        with self._lock:
            sources = {key: dict(value) for key, value in self._source_status.items()}
        for name in FYERS_MASTERS:
            count = self._source_count(name)
            if count and name not in sources:
                sources[name] = {"status": "READY", "instrument_count": count, "source": "sqlite_cache"}
            elif name in sources:
                sources[name]["instrument_count"] = count
        return {
            "sources": sources,
            "total_provider_instruments": sum(self._source_count(name) for name in FYERS_MASTERS)
                + sum(len(value) for value in self._records.values()),
            "cache_dir": str(self.cache_dir),
            "storage": "NEON_POSTGRESQL" if self._postgres_enabled else "SQLITE_DISK_BACKED",
        }

    def _iter_instruments(self, provider: str | None = None):
        for name in FYERS_MASTERS:
            if provider and provider.lower() != "fyers":
                continue
            if self._postgres_enabled:
                with self._pg_connect() as db:
                    with db.cursor(name=f"instrument_{name.lower()}") as cursor:
                        cursor.execute(
                            "SELECT payload::text FROM app_private.market_instrument_master_records WHERE source=%s ORDER BY symbol",
                            (name,),
                        )
                        while True:
                            rows = cursor.fetchmany(250)
                            if not rows:
                                break
                            for row in rows:
                                yield Instrument(**json.loads(row[0]))
            else:
                with self._db() as db:
                    cursor = db.execute("SELECT payload FROM instruments WHERE source=?", (name,))
                    while True:
                        rows = cursor.fetchmany(250)
                        if not rows:
                            break
                        for row in rows:
                            yield Instrument(**json.loads(row["payload"]))
        if provider is None or provider.lower() == "groww":
            for records in self._records.values():
                yield from records.values()

    def search(self, query: str, provider: str | None = None, exchange: str | None = None,
               segment: str | None = None, instrument_type: str | None = None, limit: int = 50):
        if not query or len(query.strip()) < 1:
            raise ValueError("query must not be empty")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        q = query.strip().lower()
        results = []
        for item in self._iter_instruments(provider):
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
        def relevance(item):
            symbol = (item["symbol"] or "").lower()
            underlying = (item["underlying"] or "").lower()
            display_name = (item["display_name"] or "").lower()
            # Prefer exact trading-symbol/underlying matches over broad company-name
            # substring matches (e.g. RELIANCE should rank RELIANCE-EQ above RCOM).
            if symbol == q or symbol.endswith(":" + q) or underlying == q:
                score = 0
            elif symbol.split(":")[-1].startswith(q) or underlying.startswith(q):
                score = 1
            elif display_name.startswith(q):
                score = 2
            elif q in symbol or q in underlying:
                score = 3
            else:
                score = 4
            return (score, item["provider"] or "", item["exchange"], symbol)

        results.sort(key=relevance)
        return results[:limit]

    def list_instruments(
        self, provider: str, exchange: str = "NSE", segment: str | None = None,
        instrument_type: str = "EQUITY", query: str | None = None,
        limit: int = 50, offset: int = 0, active_only: bool = True,
    ):
        if provider.lower() not in {"groww", "fyers"}:
            raise ValueError("provider must be groww or fyers")
        if exchange.upper() not in {"NSE", "BSE", "MCX"}:
            raise ValueError("exchange must be NSE, BSE or MCX")
        if not 1 <= limit <= 5000 or offset < 0:
            raise ValueError("limit must be 1..5000 and offset must be non-negative")
        q = query.strip().lower() if query else None
        matches = []
        for item in self._iter_instruments(provider):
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
            "offset": offset, "limit": limit, "has_more": offset + limit < total,
            "results": matches[offset:offset + limit],
        }

    def cross_broker_matches(self, canonical_id: str):
        return [item.to_dict() for item in self._iter_instruments()
                if item.canonical_id == canonical_id]


instrument_master = InstrumentMaster()
