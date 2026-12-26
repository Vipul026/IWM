"""Deterministic indicators (pure functions, no lookahead).

Every function uses only data up to each index. Insufficient history
returns ``None`` for that point — never zero-filled.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from iwm.data.models import AggregatedCandle


def sma(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = []
    running = 0.0
    for i, value in enumerate(values):
        running += value
        if i >= period:
            running -= values[i - period]
        out.append(running / period if i >= period - 1 else None)
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = []
    if not values:
        return out
    k = 2.0 / (period + 1)
    current = values[0]
    for i, value in enumerate(values):
        current = value if i == 0 else value * k + current * (1 - k)
        out.append(current if i >= period - 1 else None)
    return out


def returns_pct(values: Sequence[float]) -> list[float | None]:
    out: list[float | None] = []
    for i, value in enumerate(values):
        if i == 0 or values[i - 1] == 0:
            out.append(None)
        else:
            out.append((value / values[i - 1] - 1.0) * 100.0)
    return out


def rsi(closes: Sequence[float], period: int = 14) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    for i in range(period + 1, len(closes)):
        delta = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(delta, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-delta, 0.0)) / period
        out[i] = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    return out


def atr(candles: Sequence[AggregatedCandle], period: int = 14) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(candles)
    if len(candles) <= period:
        return out
    true_ranges: list[float] = []
    for i in range(1, len(candles)):
        candle, prev = candles[i], candles[i - 1]
        true_ranges.append(
            float(
                max(
                    candle.high_paise - candle.low_paise,
                    abs(candle.high_paise - prev.close_paise),
                    abs(candle.low_paise - prev.close_paise),
                )
            )
        )
    current = sum(true_ranges[:period]) / period
    out[period] = current
    for i in range(period, len(true_ranges)):
        current = (current * (period - 1) + true_ranges[i]) / period
        out[i + 1] = current
    return out


def vwap_deviation_pct(candles: Sequence[AggregatedCandle]) -> list[float | None]:
    out: list[float | None] = []
    for candle in candles:
        if candle.vwap_paise is None or candle.vwap_paise == 0:
            out.append(None)
        else:
            out.append((candle.close_paise / candle.vwap_paise - 1.0) * 100.0)
    return out


def volume_ratio(candles: Sequence[AggregatedCandle], period: int = 20) -> list[float | None]:
    volumes = [float(c.volume) for c in candles]
    averages = sma(volumes, period)
    return [
        (volume / average if average else None)
        for volume, average in zip(volumes, averages, strict=True)
    ]


def realised_volatility_pct(closes: Sequence[float], period: int = 20) -> float | None:
    """Stdev of last ``period`` log returns, in percent (not annualised)."""
    if len(closes) <= period or any(c <= 0 for c in closes):
        return None
    log_returns = [
        math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - period, len(closes))
    ]
    mean = sum(log_returns) / len(log_returns)
    variance = sum((r - mean) ** 2 for r in log_returns) / len(log_returns)
    return math.sqrt(variance) * 100.0
