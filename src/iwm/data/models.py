"""Canonical market-data models (Phase 1 spec §4).

Prices are integer paise, timestamps timezone-aware UTC. Missing values
are explicit ``None`` and are never silently treated as zero.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from iwm.domain import Paise, utcnow

SCHEMA_VERSION = "data-v1"


class Tick(BaseModel):
    symbol: str
    price_paise: Paise | None = None
    quantity: int | None = None
    bid_paise: Paise | None = None
    ask_paise: Paise | None = None
    cumulative_volume: int | None = None
    ts: datetime  # exchange timestamp, UTC
    received_at: datetime = Field(default_factory=utcnow)
    provider: str = "replay"
    provider_seq: int | None = None
    segment_id: str = "default"
    schema_version: str = SCHEMA_VERSION

    def dedupe_key(self) -> tuple[object, ...]:
        if self.provider_seq is not None:
            return (self.provider, self.symbol, self.provider_seq)
        return (
            self.provider,
            self.symbol,
            self.ts.isoformat(),
            self.price_paise,
            self.quantity,
        )


class AggregatedCandle(BaseModel):
    symbol: str
    interval_minutes: int
    open_paise: Paise
    high_paise: Paise
    low_paise: Paise
    close_paise: Paise
    volume: int = 0
    vwap_paise: float | None = None
    tick_count: int = 0
    is_complete: bool = False
    provider: str = "replay"
    segment_id: str = "default"
    schema_version: str = SCHEMA_VERSION
    ts: datetime  # bucket start, UTC
    received_at: datetime = Field(default_factory=utcnow)
