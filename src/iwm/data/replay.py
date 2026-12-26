"""Deterministic replay provider + CSV import (no broker needed).

CSV tick columns (header required):
    timestamp,symbol,price,quantity[,bid,ask,provider_seq]
CSV candle columns (header required):
    timestamp,symbol,open,high,low,close,volume[,interval_minutes]

Prices in CSV are rupees (decimal); internally integer paise.
Timestamps are ISO-8601; naive timestamps are interpreted as IST and
converted to UTC. Replay order is timestamp order, always.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from iwm.data.candles import aggregate_ticks
from iwm.data.models import AggregatedCandle, Tick
from iwm.data.provider import ProviderHealth, Subscription
from iwm.domain import utcnow

IST = ZoneInfo("Asia/Kolkata")


def _parse_ts(raw: str) -> datetime:
    parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=IST)
    return parsed.astimezone(UTC)


def _rupees_to_paise(raw: str) -> int:
    return int((Decimal(raw.strip()) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def load_ticks_csv(path: str | Path, *, provider: str = "csv") -> list[Tick]:
    ticks: list[Tick] = []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            ticks.append(
                Tick(
                    symbol=row["symbol"].strip(),
                    price_paise=_rupees_to_paise(row["price"]) if row.get("price") else None,
                    quantity=int(row["quantity"]) if row.get("quantity") else None,
                    bid_paise=_rupees_to_paise(row["bid"]) if row.get("bid") else None,
                    ask_paise=_rupees_to_paise(row["ask"]) if row.get("ask") else None,
                    ts=_parse_ts(row["timestamp"]),
                    received_at=utcnow(),
                    provider=provider,
                    provider_seq=int(row["provider_seq"]) if row.get("provider_seq") else None,
                )
            )
    return sorted(ticks, key=lambda t: (t.ts, t.provider_seq or 0))


def load_candles_csv(path: str | Path, *, provider: str = "csv") -> list[AggregatedCandle]:
    candles: list[AggregatedCandle] = []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            candles.append(
                AggregatedCandle(
                    symbol=row["symbol"].strip(),
                    interval_minutes=int(row.get("interval_minutes") or 1),
                    open_paise=_rupees_to_paise(row["open"]),
                    high_paise=_rupees_to_paise(row["high"]),
                    low_paise=_rupees_to_paise(row["low"]),
                    close_paise=_rupees_to_paise(row["close"]),
                    volume=int(row.get("volume") or 0),
                    is_complete=True,
                    provider=provider,
                    ts=_parse_ts(row["timestamp"]),
                    received_at=utcnow(),
                )
            )
    return sorted(candles, key=lambda c: (c.symbol, c.ts))


class ReplayProvider:
    """In-memory deterministic provider for paper/backtest/replay."""

    name = "replay"

    def __init__(
        self,
        ticks: Sequence[Tick] = (),
        candles: Sequence[AggregatedCandle] = (),
    ) -> None:
        self._ticks = sorted(ticks, key=lambda t: (t.ts, t.provider_seq or 0))
        self._candles = sorted(candles, key=lambda c: (c.symbol, c.ts))
        self._subscriptions: list[Subscription] = []

    @classmethod
    def from_csv(cls, ticks_path: str | Path | None = None) -> ReplayProvider:
        return cls(ticks=load_ticks_csv(ticks_path) if ticks_path else [])

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            name=self.name,
            configured=True,
            connected=True,
            last_tick_at=self._ticks[-1].ts if self._ticks else None,
            detail=f"replay: {len(self._ticks)} ticks, {len(self._candles)} candles",
            subscriptions=list(self._subscriptions),
        )

    def subscribe(self, subscription: Subscription) -> None:
        self._subscriptions.append(subscription)

    def ticks(self) -> Iterable[Tick]:
        symbols = {s for sub in self._subscriptions for s in sub.symbols}
        return [t for t in self._ticks if not symbols or t.symbol in symbols]

    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]:
        stored = [
            c
            for c in self._candles
            if c.symbol == symbol and c.interval_minutes == interval_minutes
        ]
        if stored:
            return stored
        return [c for c in aggregate_ticks(self._ticks, interval_minutes) if c.symbol == symbol]
