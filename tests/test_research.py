"""Phase 5: synthetic dataset + research pipeline wiring."""

from __future__ import annotations

from datetime import UTC
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from iwm.api import app
from iwm.research import run_synthetic_research
from iwm.sample_data import generate_sample_dataset

client = TestClient(app)


def test_sample_dataset_is_deterministic_and_labelled() -> None:
    first = generate_sample_dataset(seed=7, days=60)
    second = generate_sample_dataset(seed=7, days=60)
    other = generate_sample_dataset(seed=8, days=60)
    assert first.model_dump() == second.model_dump()
    assert first.model_dump() != other.model_dump()
    assert first.metadata.synthetic is True
    assert "not market data" in first.metadata.label
    assert first.metadata.symbols == ["NIFTY", "RELIANCE", "TCS", "HDFCBANK", "INFY"]
    for candles in first.candles_by_symbol.values():
        assert len(candles) == 60
        for candle in candles:
            assert candle.provider == "synthetic"
            assert candle.is_complete
            assert candle.low_paise <= candle.open_paise <= candle.high_paise
            assert candle.low_paise <= candle.close_paise <= candle.high_paise
            # Daily bucket starts at the 09:15 IST session open.
            ist = candle.ts.astimezone(ZoneInfo("Asia/Kolkata"))
            assert (ist.hour, ist.minute) == (9, 15)
            assert candle.ts.tzinfo is not None
            assert candle.ts.utcoffset() == UTC.utcoffset(None)


def test_sample_dataset_rejects_too_few_days() -> None:
    with pytest.raises(ValueError, match="days"):
        generate_sample_dataset(days=10)


def test_research_run_shape_and_decision_mix() -> None:
    payload = run_synthetic_research()
    assert payload["synthetic"] is True
    assert payload["live_enabled"] is False
    assert payload["probability"] is None
    assert payload["probability_label"] == "uncalibrated"
    regime = payload["regime"]
    assert isinstance(regime, dict) and regime["regime"] == "TREND_UP"
    opportunities = payload["opportunities"]
    assert isinstance(opportunities, list)
    decisions = {o["decision"] for o in opportunities}
    assert decisions == {"TRADE", "WATCH", "SKIP"}
    assert all(o["probability"] is None for o in opportunities)
    backtest = payload["backtest"]
    assert isinstance(backtest, dict)
    assert backtest["metrics"]["trades"] >= 1
    assert backtest["validation"]["profile_passed"] is False  # synthetic != evidence
    journal = payload["journal"]
    assert isinstance(journal, dict)
    assert journal["summary"]["decisions"]["TRADE"] >= 1
    assert journal["summary"]["skipped_opportunities"] >= 1
    candles = payload["candles_by_symbol"]
    assert isinstance(candles, dict)
    assert all(len(v) == 120 for v in candles.values())
    quality = payload["data_quality"]
    assert isinstance(quality, dict)
    assert all(q["score"] == 100.0 for q in quality.values())


def test_research_endpoints() -> None:
    sample = client.get("/research/sample", params={"limit": 5})
    assert sample.status_code == 200
    body = sample.json()
    assert body["synthetic"] is True
    assert all(len(v) == 5 for v in body["candles_by_symbol"].values())

    run = client.post("/research/run", json={})
    assert run.status_code == 200
    assert run.json()["synthetic"] is True
    assert run.json()["metadata"]["seed"] == 20261227

    assert client.post("/research/run", json={"days": 5}).status_code == 422
    bad = client.post("/research/run", json={"strategy_id": "nope"})
    assert bad.status_code == 422
    assert client.get("/research/sample", params={"limit": 9999}).status_code == 422
