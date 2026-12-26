"""Local data store: interfaces, in-memory, and SQLite (stdlib only).

Lineage fields (provider, received_at, schema_version) are stored with
every record (spec §4.3). SQLite is the local-first Phase 2 store;
PostgreSQL/TimescaleDB remains the Phase 1 target for scale-out.
Path comes from ``IWM_SQLITE_PATH`` or a ``sqlite:///`` DATABASE_URL —
never hardcoded credentials.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol

from iwm.data.models import AggregatedCandle, Tick
from iwm.domain import DecisionRecord


class DataStore(Protocol):
    def add_ticks(self, ticks: Sequence[Tick]) -> int: ...
    def ticks(self, symbol: str) -> list[Tick]: ...
    def add_candles(self, candles: Sequence[AggregatedCandle]) -> int: ...
    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]: ...
    def add_decision(self, decision: DecisionRecord) -> None: ...
    def decisions(self, symbol: str | None = None) -> list[DecisionRecord]: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._ticks: list[Tick] = []
        self._candles: list[AggregatedCandle] = []
        self._decisions: list[DecisionRecord] = []

    def add_ticks(self, ticks: Sequence[Tick]) -> int:
        seen = {t.dedupe_key() for t in self._ticks}
        added = [t for t in ticks if t.dedupe_key() not in seen]
        self._ticks.extend(added)
        return len(added)

    def ticks(self, symbol: str) -> list[Tick]:
        return sorted((t for t in self._ticks if t.symbol == symbol), key=lambda t: t.ts)

    def add_candles(self, candles: Sequence[AggregatedCandle]) -> int:
        keys = {(c.symbol, c.interval_minutes, c.ts, c.provider) for c in self._candles}
        added = [c for c in candles if (c.symbol, c.interval_minutes, c.ts, c.provider) not in keys]
        self._candles.extend(added)
        return len(added)

    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]:
        return sorted(
            (
                c
                for c in self._candles
                if c.symbol == symbol and c.interval_minutes == interval_minutes
            ),
            key=lambda c: c.ts,
        )

    def add_decision(self, decision: DecisionRecord) -> None:
        self._decisions.append(decision)

    def decisions(self, symbol: str | None = None) -> list[DecisionRecord]:
        return [d for d in self._decisions if symbol is None or d.symbol == symbol]


def sqlite_path_from_env() -> Path:
    explicit = os.environ.get("IWM_SQLITE_PATH", "").strip()
    if explicit:
        return Path(explicit)
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url.startswith("sqlite:///"):
        return Path(database_url.removeprefix("sqlite:///"))
    return Path("data/iwm.db")


_SCHEMA = """
CREATE TABLE IF NOT EXISTS ticks (
    symbol TEXT NOT NULL, price_paise INTEGER, quantity INTEGER,
    bid_paise INTEGER, ask_paise INTEGER, cumulative_volume INTEGER,
    ts TEXT NOT NULL, received_at TEXT NOT NULL, provider TEXT NOT NULL,
    provider_seq INTEGER, segment_id TEXT NOT NULL, schema_version TEXT NOT NULL,
    UNIQUE(provider, symbol, ts, provider_seq, price_paise, quantity)
);
CREATE TABLE IF NOT EXISTS candles (
    symbol TEXT NOT NULL, interval_minutes INTEGER NOT NULL,
    open_paise INTEGER NOT NULL, high_paise INTEGER NOT NULL,
    low_paise INTEGER NOT NULL, close_paise INTEGER NOT NULL,
    volume INTEGER NOT NULL, vwap_paise REAL, tick_count INTEGER NOT NULL,
    is_complete INTEGER NOT NULL, provider TEXT NOT NULL,
    segment_id TEXT NOT NULL, schema_version TEXT NOT NULL,
    ts TEXT NOT NULL, received_at TEXT NOT NULL,
    UNIQUE(symbol, interval_minutes, ts, provider, segment_id)
);
CREATE TABLE IF NOT EXISTS decisions (
    decision_id TEXT PRIMARY KEY, symbol TEXT NOT NULL,
    ts TEXT NOT NULL, payload TEXT NOT NULL
);
"""


class SQLiteStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else sqlite_path_from_env()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def add_ticks(self, ticks: Sequence[Tick]) -> int:
        added = 0
        for tick in ticks:
            cursor = self._conn.execute(
                "INSERT OR IGNORE INTO ticks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    tick.symbol,
                    tick.price_paise,
                    tick.quantity,
                    tick.bid_paise,
                    tick.ask_paise,
                    tick.cumulative_volume,
                    tick.ts.isoformat(),
                    tick.received_at.isoformat(),
                    tick.provider,
                    tick.provider_seq,
                    tick.segment_id,
                    tick.schema_version,
                ),
            )
            added += cursor.rowcount
        self._conn.commit()
        return added

    def ticks(self, symbol: str) -> list[Tick]:
        rows = self._conn.execute(
            "SELECT * FROM ticks WHERE symbol=? ORDER BY ts", (symbol,)
        ).fetchall()
        return [
            Tick(
                symbol=row["symbol"],
                price_paise=row["price_paise"],
                quantity=row["quantity"],
                bid_paise=row["bid_paise"],
                ask_paise=row["ask_paise"],
                cumulative_volume=row["cumulative_volume"],
                ts=datetime.fromisoformat(row["ts"]),
                received_at=datetime.fromisoformat(row["received_at"]),
                provider=row["provider"],
                provider_seq=row["provider_seq"],
                segment_id=row["segment_id"],
                schema_version=row["schema_version"],
            )
            for row in rows
        ]

    def add_candles(self, candles: Sequence[AggregatedCandle]) -> int:
        added = 0
        for candle in candles:
            cursor = self._conn.execute(
                "INSERT OR IGNORE INTO candles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    candle.symbol,
                    candle.interval_minutes,
                    candle.open_paise,
                    candle.high_paise,
                    candle.low_paise,
                    candle.close_paise,
                    candle.volume,
                    candle.vwap_paise,
                    candle.tick_count,
                    int(candle.is_complete),
                    candle.provider,
                    candle.segment_id,
                    candle.schema_version,
                    candle.ts.isoformat(),
                    candle.received_at.isoformat(),
                ),
            )
            added += cursor.rowcount
        self._conn.commit()
        return added

    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]:
        rows = self._conn.execute(
            "SELECT * FROM candles WHERE symbol=? AND interval_minutes=? ORDER BY ts",
            (symbol, interval_minutes),
        ).fetchall()
        return [
            AggregatedCandle(
                symbol=row["symbol"],
                interval_minutes=row["interval_minutes"],
                open_paise=row["open_paise"],
                high_paise=row["high_paise"],
                low_paise=row["low_paise"],
                close_paise=row["close_paise"],
                volume=row["volume"],
                vwap_paise=row["vwap_paise"],
                tick_count=row["tick_count"],
                is_complete=bool(row["is_complete"]),
                provider=row["provider"],
                segment_id=row["segment_id"],
                schema_version=row["schema_version"],
                ts=datetime.fromisoformat(row["ts"]),
                received_at=datetime.fromisoformat(row["received_at"]),
            )
            for row in rows
        ]

    def add_decision(self, decision: DecisionRecord) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO decisions VALUES (?,?,?,?)",
            (
                decision.decision_id,
                decision.symbol,
                decision.ts.isoformat(),
                json.dumps(decision.model_dump(mode="json")),
            ),
        )
        self._conn.commit()

    def decisions(self, symbol: str | None = None) -> list[DecisionRecord]:
        if symbol is None:
            rows = self._conn.execute("SELECT payload FROM decisions ORDER BY ts").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT payload FROM decisions WHERE symbol=? ORDER BY ts", (symbol,)
            ).fetchall()
        return [DecisionRecord.model_validate(json.loads(row["payload"])) for row in rows]
