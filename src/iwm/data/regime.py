"""Deterministic market-regime classifier (spec §3.1 module 5).

Confidence (how clean the evidence is) is reported separately from
probability (calibrated chance of an outcome). This classifier makes
no calibrated probability claim, so ``probability`` stays ``None``.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, Field

from iwm.data.features import atr, ema, realised_volatility_pct
from iwm.data.models import AggregatedCandle

MIN_CANDLES = 30
VOLATILE_ATR_PCT = 1.5
TREND_EFFICIENCY = 0.35


class Regime(StrEnum):
    TREND_UP = "TREND_UP"
    TREND_DOWN = "TREND_DOWN"
    RANGE = "RANGE"
    VOLATILE = "VOLATILE"
    UNKNOWN = "UNKNOWN"


class RegimeResult(BaseModel):
    regime: Regime
    confidence: float  # 0..1, evidence quality — not a probability
    probability: float | None = None  # uncalibrated: deliberately None
    reasons: list[str] = Field(default_factory=list)
    feature_version: str = "regime-v1"


def classify_regime(candles: Sequence[AggregatedCandle]) -> RegimeResult:
    if len(candles) < MIN_CANDLES:
        return RegimeResult(
            regime=Regime.UNKNOWN,
            confidence=0.1,
            reasons=[f"insufficient candles: {len(candles)} < {MIN_CANDLES}"],
        )
    closes = [float(c.close_paise) for c in candles]
    fast = ema(closes, 9)[-1]
    slow = ema(closes, 21)[-1]
    atr_value = atr(candles, 14)[-1]
    volatility = realised_volatility_pct(closes, 20)
    if fast is None or slow is None or atr_value is None or closes[-1] <= 0:
        return RegimeResult(
            regime=Regime.UNKNOWN, confidence=0.1, reasons=["indicators unavailable"]
        )

    atr_pct = atr_value / closes[-1] * 100.0
    window = closes[-20:]
    path = sum(abs(window[i] - window[i - 1]) for i in range(1, len(window)))
    efficiency = abs(window[-1] - window[0]) / path if path > 0 else 0.0
    reasons = [
        f"EMA9 {fast:.0f} vs EMA21 {slow:.0f} paise",
        f"ATR {atr_pct:.2f}% of price",
        f"trend efficiency {efficiency:.2f}",
    ]
    if volatility is not None:
        reasons.append(f"realised volatility {volatility:.2f}% per candle")

    if atr_pct >= VOLATILE_ATR_PCT:
        confidence = min(0.95, 0.55 + (atr_pct - VOLATILE_ATR_PCT) / VOLATILE_ATR_PCT * 0.4)
        return RegimeResult(regime=Regime.VOLATILE, confidence=confidence, reasons=reasons)
    if efficiency >= TREND_EFFICIENCY and fast != slow:
        regime = Regime.TREND_UP if fast > slow else Regime.TREND_DOWN
        confidence = min(0.95, 0.5 + efficiency * 0.5)
        return RegimeResult(regime=regime, confidence=confidence, reasons=reasons)
    confidence = min(0.9, 0.55 + (TREND_EFFICIENCY - efficiency) * 0.8)
    return RegimeResult(regime=Regime.RANGE, confidence=confidence, reasons=reasons)
