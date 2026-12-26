"""Tick-to-candle aggregation, IST session aware (spec §4.2).

NSE equity session 09:15–15:30 Asia/Kolkata. Ticks outside the session
are excluded; duplicates are removed; out-of-order ticks are sorted by
exchange timestamp (then provider sequence) before aggregation, so the
result is deterministic regardless of arrival order. Missing prices are
skipped, never treated as zero.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from iwm.data.models import AggregatedCandle, Tick

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)
SUPPORTED_INTERVALS = (1, 5, 15, 1440)  # 1440 = daily


def _bucket_start_ist(ts_ist: datetime, interval_minutes: int) -> datetime | None:
    if ts_ist.time() < SESSION_OPEN or ts_ist.time() > SESSION_CLOSE:
        return None
    open_dt = ts_ist.replace(
        hour=SESSION_OPEN.hour, minute=SESSION_OPEN.minute, second=0, microsecond=0
    )
    if interval_minutes >= 1440:
        return open_dt
    elapsed = int((ts_ist - open_dt).total_seconds() // 60)
    # A tick exactly at 15:30 belongs to the final bucket, not a new one.
    session_minutes = int(
        (
            datetime.combine(ts_ist.date(), SESSION_CLOSE)
            - datetime.combine(ts_ist.date(), SESSION_OPEN)
        ).total_seconds()
        // 60
    )
    elapsed = min(elapsed, session_minutes - 1)
    bucket_offset = (elapsed // interval_minutes) * interval_minutes
    return open_dt + timedelta(minutes=bucket_offset)


def aggregate_ticks(
    ticks: Iterable[Tick],
    interval_minutes: int = 1,
    *,
    now: datetime | None = None,
) -> list[AggregatedCandle]:
    if interval_minutes not in SUPPORTED_INTERVALS:
        raise ValueError(f"unsupported interval {interval_minutes}; use {SUPPORTED_INTERVALS}")

    seen: set[tuple[object, ...]] = set()
    usable: list[Tick] = []
    for tick in ticks:
        if tick.price_paise is None or tick.price_paise <= 0:
            continue  # missing/invalid price: excluded, never zero-filled
        key = tick.dedupe_key()
        if key in seen:
            continue
        seen.add(key)
        usable.append(tick)
    usable.sort(key=lambda t: (t.ts, t.provider_seq if t.provider_seq is not None else 0))

    buckets: dict[tuple[str, datetime, str, str], list[Tick]] = {}
    for tick in usable:
        bucket_ist = _bucket_start_ist(tick.ts.astimezone(IST), interval_minutes)
        if bucket_ist is None:
            continue
        key = (tick.symbol, bucket_ist, tick.provider, tick.segment_id)
        buckets.setdefault(key, []).append(tick)

    reference_now = now or (max((t.ts for t in usable), default=None))
    candles: list[AggregatedCandle] = []
    for (symbol, bucket_ist, provider, segment_id), members in sorted(
        buckets.items(), key=lambda item: (item[0][0], item[0][1])
    ):
        prices = [t.price_paise for t in members if t.price_paise is not None]
        quantities = [t.quantity or 0 for t in members]
        volume = sum(quantities)
        vwap: float | None = None
        if volume > 0:
            vwap = (
                sum(
                    (t.price_paise or 0) * (t.quantity or 0)
                    for t in members
                    if t.price_paise is not None
                )
                / volume
            )
        bucket_start_utc = bucket_ist.astimezone(UTC)
        if interval_minutes >= 1440:
            bucket_end_utc = bucket_ist.replace(
                hour=SESSION_CLOSE.hour, minute=SESSION_CLOSE.minute
            ).astimezone(UTC)
        else:
            bucket_end_utc = bucket_start_utc + timedelta(minutes=interval_minutes)
        candles.append(
            AggregatedCandle(
                symbol=symbol,
                interval_minutes=interval_minutes,
                open_paise=prices[0],
                high_paise=max(prices),
                low_paise=min(prices),
                close_paise=prices[-1],
                volume=volume,
                vwap_paise=vwap,
                tick_count=len(members),
                is_complete=bool(reference_now and bucket_end_utc <= reference_now),
                provider=provider,
                segment_id=segment_id,
                ts=bucket_start_utc,
                received_at=max(t.received_at for t in members),
            )
        )
    return candles
