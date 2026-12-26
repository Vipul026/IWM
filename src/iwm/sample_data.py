"""Deterministic synthetic dataset for exercising the full pipeline.

This is **not market data**. It exists so regime classification,
scanners, the opportunity engine, the backtester, the journal and the
terminal UI can be exercised end-to-end before a real provider
(Upstox) is configured. Every candle is labelled ``provider=
"synthetic"`` and API responses carry ``synthetic: true``; results
computed on it say nothing about real-market edge.

Same seed + same parameters => byte-identical candles.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from iwm.data.models import AggregatedCandle

SYNTHETIC_PROVIDER = "synthetic"
SAMPLE_DATA_VERSION = "synthetic-v1"
DEFAULT_SEED = 20261227
DEFAULT_DAYS = 260
IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)  # IST
# Fixed end date keeps the dataset reproducible regardless of run date.
DEFAULT_END_DATE = date(2026, 12, 24)


@dataclass(frozen=True)
class SymbolProfile:
    symbol: str
    label: str
    base_paise: int
    base_volume: int
    # (drift, volatility) per phase: first / middle / final third.
    phases: tuple[tuple[float, float], tuple[float, float], tuple[float, float]]
    regime_label: str
    # Engineered tail so the demo pipeline deterministically exercises
    # TRADE / WATCH / SKIP paths through the real engines.
    pre_final_drift: float = 0.0
    pre_final_days: int = 0
    final_return: float | None = None
    final_volume_multiple: float = 1.0
    final_breakout: bool = False


PROFILES: tuple[SymbolProfile, ...] = (
    SymbolProfile(
        symbol="NIFTY",
        label="NIFTY-like index (synthetic)",
        base_paise=2_400_000,
        base_volume=0,
        phases=((0.0008, 0.006), (0.0002, 0.009), (0.0020, 0.0045)),
        regime_label="trend_up",
    ),
    SymbolProfile(
        symbol="RELIANCE",
        label="RELIANCE-like (synthetic)",
        base_paise=250_000,
        base_volume=6_000_000,
        phases=((0.0012, 0.009), (-0.0004, 0.011), (0.0012, 0.010)),
        regime_label="trend_up_breakout",
        final_return=0.012,
        final_volume_multiple=3.2,
        final_breakout=True,
    ),
    SymbolProfile(
        symbol="TCS",
        label="TCS-like (synthetic)",
        base_paise=380_000,
        base_volume=2_500_000,
        phases=((0.0009, 0.008), (0.0003, 0.007), (0.0011, 0.008)),
        regime_label="trend_up_pullback",
        pre_final_drift=-0.006,
        pre_final_days=5,
        final_return=0.005,
        final_volume_multiple=3.4,
    ),
    SymbolProfile(
        symbol="HDFCBANK",
        label="HDFCBANK-like (synthetic)",
        base_paise=170_000,
        base_volume=4_000_000,
        phases=((0.0, 0.006), (0.0, 0.005), (0.0, 0.006)),
        regime_label="range",
    ),
    SymbolProfile(
        symbol="INFY",
        label="INFY-like (synthetic)",
        base_paise=150_000,
        base_volume=5_000_000,
        phases=((0.0006, 0.008), (-0.0012, 0.016), (-0.0016, 0.010)),
        regime_label="volatile_then_trend_down",
    ),
)


class SampleMetadata(BaseModel):
    synthetic: bool = True
    label: str = "SYNTHETIC DATA — not market data"
    version: str = SAMPLE_DATA_VERSION
    seed: int
    days: int
    interval: str = "1d"
    symbols: list[str]
    regime_labels: dict[str, str]
    start_ts: datetime
    end_ts: datetime
    candles_per_symbol: int
    probability_label: str = "uncalibrated"
    note: str = (
        "Deterministic synthetic candles for pipeline validation only. "
        "Replace with Upstox provider data once credentials/entitlements "
        "are configured; never treat synthetic results as market evidence."
    )


class SampleDataset(BaseModel):
    metadata: SampleMetadata
    candles_by_symbol: dict[str, list[AggregatedCandle]] = Field(default_factory=dict)


def _trading_days(end: date, days: int) -> list[date]:
    out: list[date] = []
    cursor = end
    while len(out) < days:
        if cursor.weekday() < 5:  # Mon-Fri; holidays intentionally ignored
            out.append(cursor)
        cursor -= timedelta(days=1)
    return list(reversed(out))


def _session_open_utc(day: date) -> datetime:
    return datetime.combine(day, SESSION_OPEN, tzinfo=IST).astimezone(UTC)


def _generate_symbol(
    profile: SymbolProfile, *, seed: int, days: list[date]
) -> list[AggregatedCandle]:
    rng = random.Random(f"{seed}:{profile.symbol}:{SAMPLE_DATA_VERSION}")
    total = len(days)
    price = float(profile.base_paise)
    candles: list[AggregatedCandle] = []
    for i, day in enumerate(days):
        phase = profile.phases[min(2, (3 * i) // total)]
        drift, volatility = phase
        if profile.regime_label == "range":
            # Mean-revert toward the base price so it stays a range.
            drift = -0.08 * math.log(price / profile.base_paise)
        daily_return = rng.gauss(drift, volatility)
        if profile.pre_final_days and total - profile.pre_final_days - 1 <= i < total - 1:
            daily_return = profile.pre_final_drift + rng.gauss(0.0, volatility * 0.4)
        open_paise = max(100, round(price))
        close = price * (1.0 + daily_return)
        if i == total - 1 and profile.final_return is not None:
            close = price * (1.0 + profile.final_return)
            if profile.final_breakout and len(candles) >= 20:
                prior_high = max(c.high_paise for c in candles[-20:])
                close = max(close, min(prior_high * 1.008, price * 1.025))
        close_paise = max(100, round(close))
        wick = abs(rng.gauss(0.0, volatility * 0.45))
        high_paise = max(open_paise, close_paise, round(max(price, close) * (1.0 + wick)))
        low_paise = min(open_paise, close_paise, round(min(price, close) * (1.0 - wick)))
        low_paise = max(50, low_paise)
        if profile.base_volume:
            volume = int(
                profile.base_volume * rng.uniform(0.7, 1.3) * (1.0 + abs(daily_return) * 25.0)
            )
            if i == total - 1:
                volume = int(profile.base_volume * profile.final_volume_multiple)
        else:
            volume = 0
        ts = _session_open_utc(day)
        candles.append(
            AggregatedCandle(
                symbol=profile.symbol,
                interval_minutes=1440,
                open_paise=open_paise,
                high_paise=high_paise,
                low_paise=low_paise,
                close_paise=close_paise,
                volume=volume,
                vwap_paise=float(round((high_paise + low_paise + close_paise) / 3)),
                tick_count=0,
                is_complete=True,
                provider=SYNTHETIC_PROVIDER,
                segment_id="synthetic",
                ts=ts,
                received_at=ts,
            )
        )
        price = float(close_paise)
    return candles


def generate_sample_dataset(
    *, seed: int = DEFAULT_SEED, days: int = DEFAULT_DAYS, end_date: date = DEFAULT_END_DATE
) -> SampleDataset:
    """Generate the full synthetic universe (index + stocks)."""
    if days < 40:
        raise ValueError("days must be >= 40 for indicators/regime to be meaningful")
    trading_days = _trading_days(end_date, days)
    candles_by_symbol = {
        profile.symbol: _generate_symbol(profile, seed=seed, days=trading_days)
        for profile in PROFILES
    }
    metadata = SampleMetadata(
        seed=seed,
        days=days,
        symbols=[p.symbol for p in PROFILES],
        regime_labels={p.symbol: p.regime_label for p in PROFILES},
        start_ts=_session_open_utc(trading_days[0]),
        end_ts=_session_open_utc(trading_days[-1]),
        candles_per_symbol=days,
    )
    return SampleDataset(metadata=metadata, candles_by_symbol=candles_by_symbol)
