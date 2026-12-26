"""Data-quality checks (spec §4, §10 F-04/F-08).

Missing data is flagged, never treated as zero. A report carries a
0–100 score plus explicit reasons/flags so questionable data is never
served unflagged to intelligence modules.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from pydantic import BaseModel, Field

from iwm.data.models import AggregatedCandle, Tick
from iwm.domain import utcnow


class QualityReport(BaseModel):
    score: float  # 0..100
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    checked: int = 0


def _report(checked: int, deductions: list[tuple[str, str, float]]) -> QualityReport:
    score = max(0.0, 100.0 - sum(d for _, _, d in deductions))
    return QualityReport(
        score=score,
        passed=score >= 80.0 and checked > 0,
        reasons=[r for r, _, _ in deductions],
        flags=sorted({f for _, f, _ in deductions}),
        checked=checked,
    )


def check_ticks(
    ticks: Sequence[Tick],
    *,
    now: datetime | None = None,
    max_age_seconds: float = 5.0,
    max_gap_seconds: float = 60.0,
    reference_price_paise: int | None = None,
    circuit_band_pct: float = 20.0,
) -> QualityReport:
    deductions: list[tuple[str, str, float]] = []
    if not ticks:
        return QualityReport(
            score=0.0, passed=False, reasons=["no ticks"], flags=["empty"], checked=0
        )
    reference_now = now or utcnow()

    seen: set[tuple[object, ...]] = set()
    previous_ts: datetime | None = None
    for tick in ticks:
        if tick.price_paise is None:
            deductions.append((f"{tick.symbol}: missing price", "missing_price", 25.0))
        elif tick.price_paise <= 0:
            deductions.append((f"{tick.symbol}: non-positive price", "invalid_price", 25.0))
        elif reference_price_paise:
            deviation_pct = abs(tick.price_paise - reference_price_paise) / reference_price_paise
            if deviation_pct * 100 > circuit_band_pct:
                deductions.append(
                    (
                        f"{tick.symbol}: price outside circuit band placeholder "
                        f"({deviation_pct * 100:.1f}% from reference)",
                        "circuit_band",
                        20.0,
                    )
                )
        if tick.quantity is not None and tick.quantity < 0:
            deductions.append((f"{tick.symbol}: negative quantity", "invalid_volume", 15.0))
        if tick.cumulative_volume is not None and tick.cumulative_volume < 0:
            deductions.append(
                (f"{tick.symbol}: negative cumulative volume", "invalid_volume", 15.0)
            )
        key = tick.dedupe_key()
        if key in seen:
            deductions.append((f"{tick.symbol}: duplicate tick", "duplicate", 10.0))
        seen.add(key)
        if previous_ts is not None:
            if tick.ts < previous_ts:
                deductions.append((f"{tick.symbol}: out-of-order tick", "out_of_order", 10.0))
            elif (tick.ts - previous_ts).total_seconds() > max_gap_seconds:
                deductions.append(
                    (
                        f"{tick.symbol}: gap {(tick.ts - previous_ts).total_seconds():.0f}s "
                        f"> {max_gap_seconds:.0f}s",
                        "gap",
                        15.0,
                    )
                )
        previous_ts = max(previous_ts, tick.ts) if previous_ts else tick.ts

    latest = max(t.ts for t in ticks)
    age = (reference_now - latest).total_seconds()
    if age > max_age_seconds:
        deductions.append((f"stale feed: latest tick {age:.1f}s old", "stale", 40.0))
    return _report(len(ticks), deductions)


def check_candles(
    candles: Sequence[AggregatedCandle],
    *,
    now: datetime | None = None,
    max_age: timedelta | None = None,
) -> QualityReport:
    deductions: list[tuple[str, str, float]] = []
    if not candles:
        return QualityReport(
            score=0.0, passed=False, reasons=["no candles"], flags=["empty"], checked=0
        )
    previous: AggregatedCandle | None = None
    for candle in candles:
        prices = (candle.open_paise, candle.high_paise, candle.low_paise, candle.close_paise)
        if any(p <= 0 for p in prices):
            deductions.append((f"{candle.symbol}: non-positive OHLC price", "invalid_price", 25.0))
        if candle.high_paise < max(candle.open_paise, candle.close_paise, candle.low_paise):
            deductions.append((f"{candle.symbol}: high below open/close/low", "invalid_ohlc", 25.0))
        if candle.low_paise > min(candle.open_paise, candle.close_paise, candle.high_paise):
            deductions.append((f"{candle.symbol}: low above open/close/high", "invalid_ohlc", 25.0))
        if candle.volume < 0:
            deductions.append((f"{candle.symbol}: negative volume", "invalid_volume", 15.0))
        if previous is not None and candle.symbol == previous.symbol:
            if candle.ts <= previous.ts:
                deductions.append(
                    (f"{candle.symbol}: duplicate/out-of-order candle", "out_of_order", 10.0)
                )
            else:
                expected = previous.ts + timedelta(minutes=previous.interval_minutes)
                if previous.interval_minutes < 1440 and candle.ts > expected:
                    deductions.append((f"{candle.symbol}: missing candle bucket(s)", "gap", 15.0))
        previous = candle
    if max_age is not None:
        reference_now = now or utcnow()
        latest = max(c.ts for c in candles)
        if reference_now - latest > max_age:
            deductions.append(("stale candles", "stale", 40.0))
    return _report(len(candles), deductions)
