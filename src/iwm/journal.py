"""Decision/trade journal: executed and skipped opportunities alike.

Learning from skipped trades is a design requirement, so SKIP/WATCH
decisions are journaled with the same care as fills.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, Field

from iwm.domain import Decision, utcnow
from iwm.opportunity import OpportunityDecision


class JournalEntry(BaseModel):
    entry_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    kind: str  # decision | trade | skipped | review
    symbol: str
    decision: Decision | None = None
    strategy_id: str | None = None
    ranking_score: float | None = None
    expected_r: float | None = None
    realised_r: float | None = None
    pnl_paise: int | None = None
    reasons: list[str] = Field(default_factory=list)
    snapshot_ref: str | None = None
    ts: datetime = Field(default_factory=utcnow)


class Journal(Protocol):
    def record(self, entry: JournalEntry) -> None: ...
    def entries(self, *, kind: str | None = None) -> list[JournalEntry]: ...


def entry_from_decision(decision: OpportunityDecision) -> JournalEntry:
    kind = "decision" if decision.decision is Decision.TRADE else "skipped"
    return JournalEntry(
        kind=kind,
        symbol=decision.symbol,
        decision=decision.decision,
        strategy_id=decision.scanner_id,
        ranking_score=decision.ranking_score,
        expected_r=decision.expected_r,
        reasons=list(decision.reasons),
        snapshot_ref=decision.record.data_snapshot_ref,
        ts=decision.record.ts,
    )


class InMemoryJournal:
    def __init__(self) -> None:
        self._entries: list[JournalEntry] = []

    def record(self, entry: JournalEntry) -> None:
        self._entries.append(entry)

    def entries(self, *, kind: str | None = None) -> list[JournalEntry]:
        return [e for e in self._entries if kind is None or e.kind == kind]


class SQLiteJournal:
    """Local SQLite journal; path from arg or IWM_JOURNAL_PATH env."""

    def __init__(self, path: str | Path | None = None) -> None:
        raw = str(path) if path else os.environ.get("IWM_JOURNAL_PATH", "data/journal.db")
        self.path = Path(raw)
        if self.path.parent != Path("."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS journal_entries ("
                "entry_id TEXT PRIMARY KEY, kind TEXT, symbol TEXT, ts TEXT, payload TEXT)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def record(self, entry: JournalEntry) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO journal_entries VALUES (?, ?, ?, ?, ?)",
                (
                    entry.entry_id,
                    entry.kind,
                    entry.symbol,
                    entry.ts.isoformat(),
                    entry.model_dump_json(),
                ),
            )

    def entries(self, *, kind: str | None = None) -> list[JournalEntry]:
        query = "SELECT payload FROM journal_entries"
        params: tuple[str, ...] = ()
        if kind is not None:
            query += " WHERE kind = ?"
            params = (kind,)
        query += " ORDER BY ts"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [JournalEntry.model_validate(json.loads(row[0])) for row in rows]


def review_summary(entries: Sequence[JournalEntry]) -> dict[str, object]:
    decisions = Counter(e.decision.value for e in entries if e.decision is not None)
    trades = [e for e in entries if e.kind == "trade" and e.realised_r is not None]
    skipped = [e for e in entries if e.kind == "skipped"]
    return {
        "entries": len(entries),
        "decisions": dict(decisions),
        "executed_trades": len(trades),
        "skipped_opportunities": len(skipped),
        "avg_realised_r": (
            round(sum(e.realised_r or 0.0 for e in trades) / len(trades), 3) if trades else None
        ),
        "total_pnl_paise": sum(e.pnl_paise or 0 for e in entries),
        "top_skip_reasons": Counter(
            reason.split(":")[0] for e in skipped for reason in e.reasons[:1]
        ).most_common(5),
    }
