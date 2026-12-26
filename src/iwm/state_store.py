"""Durable paper state in local SQLite (Phase 7).

Persists paper positions, fills/orders, cash/PnL, kill-switch,
Guardian idempotency/recent-entry guards, and failure-machine state
plus its audit trail. Writes are single SQLite transactions
(``BEGIN IMMEDIATE`` … ``COMMIT``, WAL + ``synchronous=FULL``), so a
crash mid-save leaves either the old or the new snapshot, never a
half-written one.

Fail closed: a database that is not SQLite, fails ``integrity_check``,
has an unsupported/newer schema version, contains payloads that do
not validate, or whose stored SHA-256 snapshot checksum does not
match raises :class:`StateStoreCorrupt`. Callers must halt entries
and must not overwrite the suspect file (forensics / restore).

Schema versioning: ``meta.schema_version``; migrations run forward
in one transaction. Version 1 is the initial schema.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from iwm.domain import Position, Side, SystemState, utcnow
from iwm.failure import TransitionRecord

SCHEMA_VERSION = 1
DEFAULT_STATE_PATH = "data/paper-state.db"


def state_path_from_env() -> Path:
    return Path(os.environ.get("IWM_STATE_PATH", "").strip() or DEFAULT_STATE_PATH)


class StateStoreCorrupt(RuntimeError):
    """Persisted paper state cannot be trusted; entries must halt."""


class PaperFillRecord(BaseModel):
    """One executed paper order/fill (orders are fills in paper mode)."""

    proposal_id: str
    symbol: str
    side: Side
    quantity: int
    fill_price_paise: int
    costs_paise: int
    state: str = "FILLED"
    ts: datetime = Field(default_factory=utcnow)


class PaperStateSnapshot(BaseModel):
    cash_paise: int
    realised_pnl_paise: int = 0
    positions: list[Position] = Field(default_factory=list)
    fills: list[PaperFillRecord] = Field(default_factory=list)
    kill_switch_engaged: bool = False
    failure_state: SystemState = SystemState.NORMAL
    failure_critical: bool = False
    failure_audit: list[TransitionRecord] = Field(default_factory=list)
    seen_idempotency: dict[str, str] = Field(default_factory=dict)
    recent_entries: dict[str, datetime] = Field(default_factory=dict)
    updated_at: datetime = Field(default_factory=utcnow)

    def checksum(self) -> str:
        canonical = self.model_dump_json(exclude={"updated_at"})
        return hashlib.sha256(canonical.encode()).hexdigest()


_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    cash_paise INTEGER NOT NULL,
    realised_pnl_paise INTEGER NOT NULL,
    kill_switch_engaged INTEGER NOT NULL,
    failure_state TEXT NOT NULL,
    failure_critical INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS positions (
    position_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS guardian_idempotency (
    key TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS guardian_recent_entries (
    key TEXT PRIMARY KEY,
    ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS failure_audit (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL
);
"""

_TABLES = {
    "meta",
    "paper_state",
    "positions",
    "fills",
    "guardian_idempotency",
    "guardian_recent_entries",
    "failure_audit",
}


class PaperStateStore:
    """SQLite snapshot store; one writer process (local-first)."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else state_path_from_env()
        self.schema_version = SCHEMA_VERSION

    # -- connection / schema -------------------------------------------------
    def _connect(self, *, create_parent: bool = True) -> sqlite3.Connection:
        if create_parent:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(self.path), timeout=10.0, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=10000")
        except sqlite3.Error as exc:
            raise StateStoreCorrupt(f"cannot open paper state database: {exc}") from exc
        return conn

    def _inspect(self, conn: sqlite3.Connection) -> int:
        """Return stored schema version (0 = brand-new); raise if corrupt."""
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise StateStoreCorrupt(f"integrity_check failed: {integrity}")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not tables:
                return 0
            if "meta" not in tables:
                raise StateStoreCorrupt("paper state database has no meta table")
            row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if row is None:
                raise StateStoreCorrupt("paper state database has no schema_version")
            version = int(row[0])
        except StateStoreCorrupt:
            raise
        except (sqlite3.Error, ValueError) as exc:
            raise StateStoreCorrupt(f"unreadable paper state database: {exc}") from exc
        if version > SCHEMA_VERSION:
            raise StateStoreCorrupt(
                f"paper state schema v{version} is newer than supported v{SCHEMA_VERSION}"
            )
        if version >= 1 and not _TABLES.issubset(tables):
            raise StateStoreCorrupt("paper state database is missing required tables")
        return version

    def _migrate(self, conn: sqlite3.Connection, version: int) -> None:
        if version == SCHEMA_VERSION:
            return
        # v0 -> v1: initial schema. Future migrations extend here and
        # must run inside this same transaction.
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in _SCHEMA_V1.split(";"):
                if statement.strip():
                    conn.execute(statement)
            conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            conn.execute("ROLLBACK")
            raise StateStoreCorrupt(f"schema migration failed: {exc}") from exc

    # -- load / save -----------------------------------------------------------
    def load(self) -> PaperStateSnapshot | None:
        """Return the stored snapshot, or None on first-ever startup.

        Raises StateStoreCorrupt for anything untrustworthy; never
        silently resets to a fresh account.
        """
        existed = self.path.exists() and self.path.stat().st_size > 0
        conn = self._connect()
        try:
            version = self._inspect(conn)
            self._migrate(conn, version)
            self.schema_version = SCHEMA_VERSION
            row = conn.execute(
                "SELECT cash_paise, realised_pnl_paise, kill_switch_engaged,"
                " failure_state, failure_critical, updated_at"
                " FROM paper_state WHERE id=1"
            ).fetchone()
            if row is None:
                # Fresh install (or crash between schema creation and the
                # first snapshot): no state row and no checksum/rows at all.
                # Anything partially populated is corrupt, not fresh.
                counts = [
                    conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in ("positions", "fills", "failure_audit")
                ]
                has_checksum = conn.execute(
                    "SELECT 1 FROM meta WHERE key='snapshot_checksum'"
                ).fetchone()
                if existed and version >= 1 and (any(counts) or has_checksum):
                    raise StateStoreCorrupt(
                        "paper state database is partially populated (no state row)"
                    )
                return None
            checksum_row = conn.execute(
                "SELECT value FROM meta WHERE key='snapshot_checksum'"
            ).fetchone()
            if checksum_row is None:
                raise StateStoreCorrupt("paper state database has no snapshot checksum")
            try:
                snapshot = PaperStateSnapshot(
                    cash_paise=row[0],
                    realised_pnl_paise=row[1],
                    kill_switch_engaged=bool(row[2]),
                    failure_state=SystemState(row[3]),
                    failure_critical=bool(row[4]),
                    updated_at=datetime.fromisoformat(row[5]),
                    positions=[
                        Position.model_validate_json(r[0])
                        for r in conn.execute("SELECT payload FROM positions ORDER BY position_id")
                    ],
                    fills=[
                        PaperFillRecord.model_validate_json(r[0])
                        for r in conn.execute("SELECT payload FROM fills ORDER BY seq")
                    ],
                    failure_audit=[
                        TransitionRecord.model_validate_json(r[0])
                        for r in conn.execute("SELECT payload FROM failure_audit ORDER BY seq")
                    ],
                    seen_idempotency=dict(
                        conn.execute("SELECT key, fingerprint FROM guardian_idempotency")
                    ),
                    recent_entries={
                        key: datetime.fromisoformat(ts)
                        for key, ts in conn.execute("SELECT key, ts FROM guardian_recent_entries")
                    },
                )
            except (ValidationError, ValueError) as exc:
                raise StateStoreCorrupt(f"invalid persisted paper state: {exc}") from exc
            if snapshot.checksum() != checksum_row[0]:
                raise StateStoreCorrupt(
                    "paper state checksum mismatch (tampered or partially written)"
                )
            return snapshot
        except sqlite3.Error as exc:
            raise StateStoreCorrupt(f"cannot read paper state: {exc}") from exc
        finally:
            conn.close()

    def save(self, snapshot: PaperStateSnapshot) -> None:
        """Atomically replace the stored snapshot (one transaction)."""
        snapshot = snapshot.model_copy(update={"updated_at": utcnow()})
        conn = self._connect()
        try:
            version = self._inspect(conn)
            self._migrate(conn, version)
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO paper_state(id, cash_paise,"
                    " realised_pnl_paise, kill_switch_engaged, failure_state,"
                    " failure_critical, updated_at) VALUES (1, ?, ?, ?, ?, ?, ?)",
                    (
                        snapshot.cash_paise,
                        snapshot.realised_pnl_paise,
                        int(snapshot.kill_switch_engaged),
                        snapshot.failure_state.value,
                        int(snapshot.failure_critical),
                        snapshot.updated_at.isoformat(),
                    ),
                )
                conn.execute("DELETE FROM positions")
                conn.executemany(
                    "INSERT INTO positions(position_id, symbol, payload) VALUES (?, ?, ?)",
                    [(p.position_id, p.symbol, p.model_dump_json()) for p in snapshot.positions],
                )
                conn.execute("DELETE FROM fills")
                conn.executemany(
                    "INSERT INTO fills(proposal_id, symbol, payload) VALUES (?, ?, ?)",
                    [(f.proposal_id, f.symbol, f.model_dump_json()) for f in snapshot.fills],
                )
                conn.execute("DELETE FROM guardian_idempotency")
                conn.executemany(
                    "INSERT INTO guardian_idempotency(key, fingerprint) VALUES (?, ?)",
                    sorted(snapshot.seen_idempotency.items()),
                )
                conn.execute("DELETE FROM guardian_recent_entries")
                conn.executemany(
                    "INSERT INTO guardian_recent_entries(key, ts) VALUES (?, ?)",
                    [(key, ts.isoformat()) for key, ts in sorted(snapshot.recent_entries.items())],
                )
                conn.execute("DELETE FROM failure_audit")
                conn.executemany(
                    "INSERT INTO failure_audit(payload) VALUES (?)",
                    [(r.model_dump_json(),) for r in snapshot.failure_audit],
                )
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES ('snapshot_checksum', ?)",
                    (snapshot.checksum(),),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        except StateStoreCorrupt:
            raise
        except sqlite3.Error as exc:
            raise StateStoreCorrupt(f"cannot persist paper state: {exc}") from exc
        finally:
            conn.close()

    def status(self) -> dict[str, Any]:
        return {
            "durable": True,
            "state_file": self.path.name,
            "schema_version": self.schema_version,
        }


def snapshot_to_json(snapshot: PaperStateSnapshot) -> str:
    """Debug/export helper (no secrets exist in paper state)."""
    return json.dumps(snapshot.model_dump(mode="json"), indent=2, sort_keys=True)
