from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from iwm.api import app
from iwm.data.candles import aggregate_ticks
from iwm.data.features import atr, ema, returns_pct, rsi, sma, volume_ratio, vwap_deviation_pct
from iwm.data.models import AggregatedCandle, Tick
from iwm.data.provider import ProviderNotConfigured, Subscription, UpstoxProvider
from iwm.data.quality import check_candles, check_ticks
from iwm.data.regime import Regime, classify_regime
from iwm.data.replay import ReplayProvider, load_candles_csv, load_ticks_csv
from iwm.data.store import InMemoryStore, SQLiteStore
from iwm.domain import Decision, DecisionRecord

IST = ZoneInfo("Asia/Kolkata")


def ist(year: int, month: int, day: int, hour: int, minute: int, second: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=IST).astimezone(UTC)


def tick(price: int | None, ts: datetime, qty: int = 10, seq: int | None = None) -> Tick:
    return Tick(symbol="RELIANCE", price_paise=price, quantity=qty, ts=ts, provider_seq=seq)


def candle(close: int, ts: datetime, volume: int = 1000, spread: int = 50) -> AggregatedCandle:
    return AggregatedCandle(
        symbol="NIFTY",
        interval_minutes=5,
        open_paise=close,
        high_paise=close + spread,
        low_paise=close - spread,
        close_paise=close,
        volume=volume,
        vwap_paise=float(close),
        tick_count=10,
        is_complete=True,
        ts=ts,
    )


def test_candle_aggregation_session_boundaries_and_dedupe() -> None:
    ticks = [
        tick(10000, ist(2026, 12, 24, 9, 14, 59)),  # pre-open: excluded
        tick(10100, ist(2026, 12, 24, 9, 15, 10), qty=10, seq=1),
        tick(10300, ist(2026, 12, 24, 9, 15, 40), qty=30, seq=2),
        tick(10300, ist(2026, 12, 24, 9, 15, 40), qty=30, seq=2),  # duplicate
        tick(10200, ist(2026, 12, 24, 9, 16, 5), qty=20, seq=3),
        tick(10400, ist(2026, 12, 24, 15, 30, 0), qty=5, seq=4),  # close tick
        tick(10500, ist(2026, 12, 24, 15, 30, 1)),  # after close: excluded
        tick(None, ist(2026, 12, 24, 9, 17, 0)),  # missing: never zero
    ]
    candles = aggregate_ticks(list(reversed(ticks)), 1, now=ist(2026, 12, 24, 16, 0))
    assert len(candles) == 3
    first = candles[0]
    assert (first.open_paise, first.high_paise, first.low_paise, first.close_paise) == (
        10100,
        10300,
        10100,
        10300,
    )
    assert first.volume == 40 and first.tick_count == 2
    assert first.vwap_paise == pytest.approx((10100 * 10 + 10300 * 30) / 40)
    assert first.is_complete
    assert candles[-1].close_paise == 10400  # 15:30 tick in final bucket


def test_candle_aggregation_5m_and_daily_and_incomplete() -> None:
    ticks = [
        tick(10000, ist(2026, 12, 24, 9, 16), seq=1),
        tick(10100, ist(2026, 12, 24, 9, 19), seq=2),
        tick(10200, ist(2026, 12, 24, 9, 21), seq=3),
    ]
    five = aggregate_ticks(ticks, 5, now=ist(2026, 12, 24, 9, 22))
    assert [c.tick_count for c in five] == [2, 1]
    assert five[0].is_complete and not five[1].is_complete
    daily = aggregate_ticks(ticks, 1440, now=ist(2026, 12, 24, 16, 0))
    assert len(daily) == 1 and daily[0].close_paise == 10200 and daily[0].is_complete
    with pytest.raises(ValueError):
        aggregate_ticks(ticks, 7)


def test_quality_rejects_stale_missing_duplicate_gap() -> None:
    now = ist(2026, 12, 24, 10, 0)
    good = [tick(10000, now - timedelta(seconds=2), seq=1), tick(10050, now, seq=2)]
    assert check_ticks(good, now=now).passed

    stale = check_ticks([tick(10000, now - timedelta(minutes=5), seq=1)], now=now)
    assert not stale.passed and "stale" in stale.flags

    bad = check_ticks(
        [
            tick(None, now, seq=1),
            tick(-5, now, seq=2),
            tick(10000, now, seq=2),
            tick(10000, now - timedelta(minutes=10), seq=3),
        ],
        now=now,
    )
    assert not bad.passed
    assert {"missing_price", "invalid_price", "duplicate", "out_of_order"} <= set(bad.flags)
    assert check_ticks([], now=now).score == 0


def test_quality_candles_invalid_ohlc_and_gap() -> None:
    base = ist(2026, 12, 24, 9, 15)
    invalid = candle(10000, base)
    invalid.high_paise = 9000
    report = check_candles([invalid, candle(10100, base + timedelta(minutes=15))])
    assert not report.passed and "invalid_ohlc" in report.flags and "gap" in report.flags


def test_replay_csv_ticks_and_candles(tmp_path: Path) -> None:
    ticks_csv = tmp_path / "ticks.csv"
    ticks_csv.write_text(
        "timestamp,symbol,price,quantity,provider_seq\n"
        "2026-12-24T09:16:00,RELIANCE,101.50,10,2\n"
        "2026-12-24T09:15:00,RELIANCE,100.00,20,1\n",
        encoding="utf-8",
    )
    ticks = load_ticks_csv(ticks_csv)
    assert [t.price_paise for t in ticks] == [10000, 10150]  # sorted, rupees->paise
    provider = ReplayProvider(ticks=ticks)
    provider.subscribe(Subscription(symbols=("RELIANCE",)))
    assert len(list(provider.ticks())) == 2
    assert provider.health().configured
    assert provider.candles("RELIANCE", 1)[0].open_paise == 10000

    candles_csv = tmp_path / "candles.csv"
    candles_csv.write_text(
        "timestamp,symbol,open,high,low,close,volume,interval_minutes\n"
        "2026-12-24T09:15:00,NIFTY,26000,26050,25950,26025,1000,5\n",
        encoding="utf-8",
    )
    candles = load_candles_csv(candles_csv)
    assert candles[0].close_paise == 2602500 and candles[0].is_complete


def test_sqlite_and_memory_store_roundtrip(tmp_path: Path) -> None:
    ticks = [tick(10000, ist(2026, 12, 24, 9, 15), seq=1)]
    candles = aggregate_ticks(ticks, 1, now=ist(2026, 12, 24, 10, 0))
    decision = DecisionRecord(
        decision_id="d1", decision=Decision.SKIP, symbol="RELIANCE", strategy_id="s1"
    )
    for store in (InMemoryStore(), SQLiteStore(tmp_path / "iwm.db")):
        assert store.add_ticks(ticks) == 1
        assert store.add_ticks(ticks) == 0  # dedupe
        assert store.ticks("RELIANCE")[0].price_paise == 10000
        assert store.add_candles(candles) == 1
        assert store.candles("RELIANCE", 1)[0].provider == "replay"
        store.add_decision(decision)
        assert store.decisions("RELIANCE")[0].decision is Decision.SKIP


def test_indicators_known_values_and_insufficient_data() -> None:
    values = [float(v) for v in range(1, 31)]
    assert sma(values, 5)[4] == pytest.approx(3.0)
    assert sma(values, 5)[0] is None
    assert ema([10.0] * 10, 5)[-1] == pytest.approx(10.0)
    assert returns_pct([100.0, 110.0])[1] == pytest.approx(10.0)
    assert rsi(values, 14)[-1] == pytest.approx(100.0)  # only gains
    assert rsi([1.0, 2.0], 14) == [None, None]

    base = ist(2026, 12, 24, 9, 15)
    candles = [candle(10000 + i * 10, base + timedelta(minutes=5 * i)) for i in range(30)]
    atr_values = atr(candles, 14)
    assert atr_values[13] is None and atr_values[14] is not None and atr_values[14] > 0
    assert vwap_deviation_pct(candles)[0] == pytest.approx(0.0)
    assert volume_ratio(candles, 20)[-1] == pytest.approx(1.0)
    assert volume_ratio(candles, 20)[0] is None


def test_regime_trend_range_volatile_unknown() -> None:
    base = ist(2026, 12, 24, 9, 15)
    up = [candle(10000 + i * 50, base + timedelta(minutes=5 * i), spread=40) for i in range(40)]
    result = classify_regime(up)
    assert result.regime is Regime.TREND_UP
    assert result.probability is None and 0 < result.confidence <= 1 and result.reasons

    flat = [
        candle(10000 + (10 if i % 2 else -10), base + timedelta(minutes=5 * i), spread=30)
        for i in range(40)
    ]
    assert classify_regime(flat).regime is Regime.RANGE

    wild = [
        candle(10000 + (800 if i % 2 else -800), base + timedelta(minutes=5 * i), spread=900)
        for i in range(40)
    ]
    assert classify_regime(wild).regime is Regime.VOLATILE
    assert classify_regime(up[:5]).regime is Regime.UNKNOWN


def test_provider_not_configured_and_no_secret_leakage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UPSTOX_ACCESS_TOKEN", raising=False)
    provider = UpstoxProvider()
    assert not provider.health().configured
    with pytest.raises(ProviderNotConfigured):
        list(provider.ticks())

    monkeypatch.setenv("UPSTOX_ACCESS_TOKEN", "super-secret-value")
    health = provider.health()
    assert health.configured and "super-secret-value" not in health.model_dump_json()

    client = TestClient(app)
    response = client.get("/data/health")
    assert response.status_code == 200
    assert "super-secret-value" not in response.text
    names = {p["name"] for p in response.json()["providers"]}
    assert {"upstox", "angel_one", "fyers", "replay"} <= names
    assert os.environ["UPSTOX_ACCESS_TOKEN"] == "super-secret-value"  # env only


def test_regime_api() -> None:
    base = ist(2026, 12, 24, 9, 15)
    candles = [
        candle(10000 + i * 50, base + timedelta(minutes=5 * i), spread=40) for i in range(40)
    ]
    client = TestClient(app)
    response = client.post(
        "/data/regime", json={"candles": [c.model_dump(mode="json") for c in candles]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["regime"] == "TREND_UP" and body["probability"] is None
