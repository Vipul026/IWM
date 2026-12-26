"""Deterministic baseline scanners (Phase 3).

Scanners use closed candles only and never look ahead: a hit at candle
``i`` is a function of candles ``<= i``. These are research baselines,
not a proven edge; graduation requires the validation profile in
``iwm.strategy`` plus out-of-sample/paper evidence.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, Field

from iwm.data.features import atr, ema, rsi, sma, volume_ratio
from iwm.data.models import AggregatedCandle
from iwm.domain import Paise, Side

SCANNER_VERSION = "scanners-v1"


class ScannerHit(BaseModel):
    scanner_id: str
    symbol: str
    side: Side
    score: float  # 0..100 ranking input, not a probability
    score_components: dict[str, float] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    entry_ref_paise: Paise
    stop_ref_paise: Paise
    target_ref_paise: Paise
    atr_paise: float | None = None
    candle_ts: datetime
    scanner_version: str = SCANNER_VERSION

    @property
    def expected_r(self) -> float:
        risk = abs(self.entry_ref_paise - self.stop_ref_paise)
        reward = abs(self.target_ref_paise - self.entry_ref_paise)
        return reward / risk if risk > 0 else 0.0


class ScannerOutcome(BaseModel):
    scanner_id: str
    symbol: str
    hit: ScannerHit | None = None
    reasons: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ScannerConfig:
    breakout_lookback: int = 20
    min_candles: int = 30
    volume_surge_ratio: float = 2.0
    pullback_max_distance_pct: float = 1.5
    stop_atr_multiple: float = 1.5
    target_r_multiple: float = 2.0


def _closed(candles: Sequence[AggregatedCandle]) -> list[AggregatedCandle]:
    return sorted((c for c in candles if c.is_complete), key=lambda c: c.ts)


def _refs(
    side: Side, entry: Paise, atr_value: float, swing: Paise, cfg: ScannerConfig
) -> tuple[Paise, Paise]:
    atr_stop = math.ceil(cfg.stop_atr_multiple * atr_value)
    if side is Side.LONG:
        stop = min(entry - atr_stop, swing) if swing < entry else entry - atr_stop
        stop = max(1, stop)
        target = entry + math.ceil(cfg.target_r_multiple * (entry - stop))
    else:
        stop = max(entry + atr_stop, swing) if swing > entry else entry + atr_stop
        target = max(1, entry - math.ceil(cfg.target_r_multiple * (stop - entry)))
    return stop, target


def _prepare(
    scanner_id: str, candles: Sequence[AggregatedCandle], cfg: ScannerConfig
) -> tuple[list[AggregatedCandle] | None, ScannerOutcome | None]:
    closed = _closed(candles)
    symbol = closed[-1].symbol if closed else (candles[-1].symbol if candles else "UNKNOWN")
    if len(closed) < cfg.min_candles:
        return None, ScannerOutcome(
            scanner_id=scanner_id,
            symbol=symbol,
            reasons=[f"insufficient closed candles: {len(closed)} < {cfg.min_candles}"],
        )
    return closed, None


def _indicators(
    candles: list[AggregatedCandle],
) -> tuple[list[float], float | None, float | None, float | None, float | None, float | None]:
    closes = [float(c.close_paise) for c in candles]
    return (
        closes,
        ema(closes, 9)[-1],
        ema(closes, 21)[-1],
        rsi(closes, 14)[-1],
        atr(candles, 14)[-1],
        volume_ratio(candles, 20)[-1],
    )


def momentum_breakout(
    candles: Sequence[AggregatedCandle], cfg: ScannerConfig | None = None
) -> ScannerOutcome:
    cfg = cfg or ScannerConfig()
    closed, early = _prepare("momentum_breakout", candles, cfg)
    if early is not None or closed is None:
        assert early is not None
        return early
    closes, fast, slow, rsi_value, atr_value, vol_ratio = _indicators(closed)
    last = closed[-1]
    prior = closed[-cfg.breakout_lookback - 1 : -1]
    prior_high = max(c.high_paise for c in prior)
    reasons: list[str] = []
    if last.close_paise <= prior_high:
        reasons.append(f"close {last.close_paise} not above prior high {prior_high}")
    if fast is None or slow is None or fast <= slow:
        reasons.append("EMA9 not above EMA21")
    if vol_ratio is None or vol_ratio < 1.2:
        reasons.append("volume ratio below 1.2")
    if rsi_value is not None and rsi_value >= 80:
        reasons.append(f"RSI {rsi_value:.1f} overextended (>=80)")
    if atr_value is None or atr_value <= 0:
        reasons.append("ATR unavailable")
    if reasons:
        return ScannerOutcome(scanner_id="momentum_breakout", symbol=last.symbol, reasons=reasons)
    assert fast is not None and slow is not None and atr_value is not None and vol_ratio is not None
    breakout_pct = (last.close_paise / prior_high - 1.0) * 100.0
    components = {
        "breakout": min(40.0, 20.0 + breakout_pct * 10.0),
        "trend": min(30.0, 15.0 + (fast / slow - 1.0) * 1000.0),
        "volume": min(30.0, vol_ratio * 12.0),
    }
    stop, target = _refs(
        Side.LONG, last.close_paise, atr_value, min(c.low_paise for c in closed[-5:]), cfg
    )
    hit = ScannerHit(
        scanner_id="momentum_breakout",
        symbol=last.symbol,
        side=Side.LONG,
        score=min(100.0, sum(components.values())),
        score_components=components,
        reasons=[
            f"close broke {cfg.breakout_lookback}-candle high {prior_high}",
            f"EMA9 above EMA21, volume ratio {vol_ratio:.2f}",
        ],
        entry_ref_paise=last.close_paise,
        stop_ref_paise=stop,
        target_ref_paise=target,
        atr_paise=atr_value,
        candle_ts=last.ts,
    )
    return ScannerOutcome(
        scanner_id=hit.scanner_id, symbol=hit.symbol, hit=hit, reasons=hit.reasons
    )


def ema_trend_pullback(
    candles: Sequence[AggregatedCandle], cfg: ScannerConfig | None = None
) -> ScannerOutcome:
    cfg = cfg or ScannerConfig()
    closed, early = _prepare("ema_trend_pullback", candles, cfg)
    if early is not None or closed is None:
        assert early is not None
        return early
    closes, fast, slow, rsi_value, atr_value, vol_ratio = _indicators(closed)
    last = closed[-1]
    reasons: list[str] = []
    if fast is None or slow is None or fast <= slow:
        reasons.append("uptrend absent (EMA9 <= EMA21)")
    distance_pct = abs(last.close_paise / fast - 1.0) * 100.0 if fast else 999.0
    if distance_pct > cfg.pullback_max_distance_pct:
        reasons.append(f"close {distance_pct:.2f}% from EMA9, not a pullback")
    if rsi_value is None or not (40.0 <= rsi_value <= 65.0):
        reasons.append("RSI outside 40-65 pullback zone")
    if last.close_paise <= last.open_paise:
        reasons.append("no bullish bounce candle")
    if atr_value is None or atr_value <= 0:
        reasons.append("ATR unavailable")
    if reasons:
        return ScannerOutcome(scanner_id="ema_trend_pullback", symbol=last.symbol, reasons=reasons)
    assert fast is not None and slow is not None and atr_value is not None and rsi_value is not None
    components = {
        "trend": min(40.0, 20.0 + (fast / slow - 1.0) * 1000.0),
        "pullback_quality": max(0.0, 35.0 - distance_pct * 15.0),
        "rsi_zone": 25.0 - abs(rsi_value - 52.0),
    }
    stop, target = _refs(
        Side.LONG, last.close_paise, atr_value, min(c.low_paise for c in closed[-5:]), cfg
    )
    hit = ScannerHit(
        scanner_id="ema_trend_pullback",
        symbol=last.symbol,
        side=Side.LONG,
        score=min(100.0, sum(components.values())),
        score_components=components,
        reasons=[f"pullback to EMA9 in uptrend, RSI {rsi_value:.1f}, bounce candle"],
        entry_ref_paise=last.close_paise,
        stop_ref_paise=stop,
        target_ref_paise=target,
        atr_paise=atr_value,
        candle_ts=last.ts,
    )
    return ScannerOutcome(
        scanner_id=hit.scanner_id, symbol=hit.symbol, hit=hit, reasons=hit.reasons
    )


def volume_surge(
    candles: Sequence[AggregatedCandle], cfg: ScannerConfig | None = None
) -> ScannerOutcome:
    cfg = cfg or ScannerConfig()
    closed, early = _prepare("volume_surge", candles, cfg)
    if early is not None or closed is None:
        assert early is not None
        return early
    closes, fast, slow, rsi_value, atr_value, vol_ratio = _indicators(closed)
    last = closed[-1]
    reasons: list[str] = []
    if vol_ratio is None or vol_ratio < cfg.volume_surge_ratio:
        reasons.append(f"volume ratio below {cfg.volume_surge_ratio}")
    if last.close_paise == last.open_paise:
        reasons.append("no directional candle")
    if atr_value is None or atr_value <= 0:
        reasons.append("ATR unavailable")
    if reasons:
        return ScannerOutcome(scanner_id="volume_surge", symbol=last.symbol, reasons=reasons)
    assert atr_value is not None and vol_ratio is not None
    side = Side.LONG if last.close_paise > last.open_paise else Side.SHORT
    body_pct = abs(last.close_paise / last.open_paise - 1.0) * 100.0
    components = {
        "volume": min(55.0, vol_ratio * 18.0),
        "body": min(30.0, body_pct * 15.0),
        "trend_alignment": 15.0
        if fast is not None and slow is not None and (fast > slow) == (side is Side.LONG)
        else 0.0,
    }
    swing = (
        min(c.low_paise for c in closed[-5:])
        if side is Side.LONG
        else max(c.high_paise for c in closed[-5:])
    )
    stop, target = _refs(side, last.close_paise, atr_value, swing, cfg)
    hit = ScannerHit(
        scanner_id="volume_surge",
        symbol=last.symbol,
        side=side,
        score=min(100.0, sum(components.values())),
        score_components=components,
        reasons=[f"volume ratio {vol_ratio:.2f}, directional body {body_pct:.2f}%"],
        entry_ref_paise=last.close_paise,
        stop_ref_paise=stop,
        target_ref_paise=target,
        atr_paise=atr_value,
        candle_ts=last.ts,
    )
    return ScannerOutcome(
        scanner_id=hit.scanner_id, symbol=hit.symbol, hit=hit, reasons=hit.reasons
    )


def mean_reversion(
    candles: Sequence[AggregatedCandle], cfg: ScannerConfig | None = None
) -> ScannerOutcome:
    cfg = cfg or ScannerConfig()
    closed, early = _prepare("mean_reversion", candles, cfg)
    if early is not None or closed is None:
        assert early is not None
        return early
    closes, fast, slow, rsi_value, atr_value, vol_ratio = _indicators(closed)
    last = closed[-1]
    mean = sma(closes, 20)[-1]
    reasons: list[str] = []
    if mean is None or atr_value is None or atr_value <= 0 or rsi_value is None:
        reasons.append("indicators unavailable")
        return ScannerOutcome(scanner_id="mean_reversion", symbol=last.symbol, reasons=reasons)
    deviation_atr = (last.close_paise - mean) / atr_value
    if rsi_value <= 30 and deviation_atr <= -1.5:
        side = Side.LONG
    elif rsi_value >= 70 and deviation_atr >= 1.5:
        side = Side.SHORT
    else:
        reasons.append(
            f"no extreme: RSI {rsi_value:.1f}, deviation {deviation_atr:.2f} ATR from SMA20"
        )
        return ScannerOutcome(scanner_id="mean_reversion", symbol=last.symbol, reasons=reasons)
    components = {
        "rsi_extreme": min(45.0, abs(rsi_value - 50.0) * 1.5),
        "deviation": min(40.0, abs(deviation_atr) * 18.0),
        "volume": min(15.0, (vol_ratio or 0.0) * 6.0),
    }
    swing = (
        min(c.low_paise for c in closed[-5:])
        if side is Side.LONG
        else max(c.high_paise for c in closed[-5:])
    )
    stop, _ = _refs(side, last.close_paise, atr_value, swing, cfg)
    target = max(1, round(mean))  # mean reversion target is the mean itself
    if (side is Side.LONG and target <= last.close_paise) or (
        side is Side.SHORT and target >= last.close_paise
    ):
        return ScannerOutcome(
            scanner_id="mean_reversion", symbol=last.symbol, reasons=["mean target not favourable"]
        )
    hit = ScannerHit(
        scanner_id="mean_reversion",
        symbol=last.symbol,
        side=side,
        score=min(100.0, sum(components.values())),
        score_components=components,
        reasons=[f"RSI {rsi_value:.1f}, {deviation_atr:.2f} ATR from SMA20, target at mean"],
        entry_ref_paise=last.close_paise,
        stop_ref_paise=stop,
        target_ref_paise=target,
        atr_paise=atr_value,
        candle_ts=last.ts,
    )
    return ScannerOutcome(
        scanner_id=hit.scanner_id, symbol=hit.symbol, hit=hit, reasons=hit.reasons
    )


SCANNERS = {
    "momentum_breakout": momentum_breakout,
    "ema_trend_pullback": ema_trend_pullback,
    "volume_surge": volume_surge,
    "mean_reversion": mean_reversion,
}


def scan_symbol(
    candles: Sequence[AggregatedCandle],
    scanner_ids: Sequence[str] | None = None,
    cfg: ScannerConfig | None = None,
) -> list[ScannerOutcome]:
    ids = list(scanner_ids) if scanner_ids else list(SCANNERS)
    unknown = [i for i in ids if i not in SCANNERS]
    if unknown:
        raise ValueError(f"unknown scanner(s): {unknown}")
    return [SCANNERS[i](candles, cfg) for i in ids]


def scan_universe(
    candles_by_symbol: Mapping[str, Sequence[AggregatedCandle]],
    scanner_ids: Sequence[str] | None = None,
    cfg: ScannerConfig | None = None,
) -> list[ScannerOutcome]:
    outcomes: list[ScannerOutcome] = []
    for symbol in sorted(candles_by_symbol):
        outcomes.extend(scan_symbol(candles_by_symbol[symbol], scanner_ids, cfg))
    return outcomes
