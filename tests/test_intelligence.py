from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from iwm.api import app
from iwm.backtest import run_backtest, walk_forward_splits
from iwm.data.models import AggregatedCandle
from iwm.data.quality import QualityReport
from iwm.data.regime import Regime, RegimeResult
from iwm.domain import Decision, Instrument
from iwm.journal import InMemoryJournal, SQLiteJournal, entry_from_decision, review_summary
from iwm.opportunity import PortfolioContext, evaluate_hit, evaluate_universe
from iwm.scanners import scan_symbol
from iwm.strategy import build_proposal, get_strategy

START = datetime(2026, 1, 1, 4, 0, tzinfo=UTC)


def series(closes, vols=None, symbol="TEST"):
    out = []
    for i, close in enumerate(closes):
        open_ = closes[i - 1] if i else close
        out.append(
            AggregatedCandle(
                symbol=symbol,
                interval_minutes=15,
                open_paise=open_,
                high_paise=max(open_, close) + 30,
                low_paise=min(open_, close) - 30,
                close_paise=close,
                volume=vols[i] if vols else 1000,
                is_complete=True,
                ts=START + timedelta(minutes=15 * i),
            )
        )
    return out


def breakout_candles():
    closes, price = [], 10000
    for i in range(40):
        price += 60 if i % 2 == 0 else -35
        closes.append(price)
    closes.append(closes[-1] + 250)
    return series(closes, [1000] * 40 + [3500])


def pullback_candles():
    closes, price = [], 10000
    for i in range(35):
        price += 90 if i % 2 == 0 else -40
        closes.append(price)
    for delta in (-70, -80, -60, -50):
        price += delta
        closes.append(price)
    price += 60
    closes.append(price)
    candles = series(closes)
    candles[-1] = candles[-1].model_copy(update={"open_paise": closes[-1] - 90})
    return candles


def test_scanners_hit_and_no_hit_reasons():
    outcomes = {o.scanner_id: o for o in scan_symbol(breakout_candles())}
    assert outcomes["momentum_breakout"].hit is not None
    assert outcomes["volume_surge"].hit is not None
    hit = outcomes["momentum_breakout"].hit
    assert hit.stop_ref_paise < hit.entry_ref_paise < hit.target_ref_paise
    assert hit.expected_r >= 1.5
    assert hit.score_components

    pullback = {o.scanner_id: o for o in scan_symbol(pullback_candles())}
    assert pullback["ema_trend_pullback"].hit is not None

    flat = series([10000] * 40)
    assert all(o.hit is None and o.reasons for o in scan_symbol(flat))
    short = scan_symbol(series([10000] * 5))
    assert all(o.hit is None and "insufficient" in o.reasons[0] for o in short)


def test_mean_reversion_hit():
    closes = [10000] * 35 + [9900, 9750, 9600, 9450, 9300]
    outcomes = {o.scanner_id: o for o in scan_symbol(series(closes))}
    assert outcomes["mean_reversion"].hit is not None


def test_opportunity_trade_watch_skip_and_gates():
    candles = breakout_candles()
    decisions = evaluate_universe(
        {"TEST": candles}, context=PortfolioContext(equity_paise=50_000_000)
    )
    assert any(d.decision is Decision.TRADE for d in decisions)
    trade = next(d for d in decisions if d.decision is Decision.TRADE)
    assert trade.probability is None and trade.probability_label == "uncalibrated"
    assert trade.record.data_snapshot_ref

    no_hit = evaluate_universe(
        {"FLAT": series([10000] * 40, symbol="FLAT")},
        context=PortfolioContext(equity_paise=50_000_000),
    )
    assert no_hit[0].decision is Decision.SKIP
    assert "doing nothing" in no_hit[0].reasons[0]

    hit = trade.hit
    assert hit is not None
    poor_quality = evaluate_hit(
        hit,
        regime=RegimeResult(regime=Regime.TREND_UP, confidence=0.9),
        quality=QualityReport(score=40, passed=False),
        context=PortfolioContext(equity_paise=50_000_000),
    )
    assert poor_quality.decision is Decision.SKIP
    unknown_regime = evaluate_hit(
        hit,
        regime=RegimeResult(regime=Regime.UNKNOWN, confidence=0.1),
        quality=QualityReport(score=100, passed=True),
        context=PortfolioContext(equity_paise=50_000_000),
    )
    assert unknown_regime.decision is Decision.WATCH
    blocked = evaluate_hit(
        hit,
        regime=RegimeResult(regime=Regime.TREND_UP, confidence=0.9),
        quality=QualityReport(score=100, passed=True),
        context=PortfolioContext(equity_paise=50_000_000, unknown_exposure=True),
    )
    assert blocked.decision is Decision.SKIP


def test_strategy_proposal_sizing_and_validation_profile():
    hit = next(o.hit for o in scan_symbol(breakout_candles()) if o.scanner_id == "volume_surge")
    assert hit is not None
    strategy = get_strategy("volume-surge-v1")
    proposal = build_proposal(
        hit,
        instrument=Instrument(symbol="TEST"),
        equity_paise=50_000_000,
        strategy=strategy,
    )
    assert proposal.quantity > 0
    assert proposal.planned_loss_paise is not None
    assert proposal.planned_loss_paise <= 375_000  # 0.75% of Rs5L
    passed, reasons = strategy.validation.assess(
        {"trades": 10, "max_drawdown_pct": 5, "expectancy_r": 0.3, "profit_factor": 1.5}, 3
    )
    assert not passed and reasons


def trending_candles(n=120):
    closes, vols, price = [], [], 10000
    for i in range(n):
        price += 60 if i % 2 == 0 else -35
        closes.append(price)
        vols.append(3500 if i % 25 == 24 else 1000)
    return series(closes, vols)


def test_backtest_metrics_and_walk_forward():
    result = run_backtest({"TEST": trending_candles()}, strategy_id="volume-surge-v1")
    assert result.metrics["trades"] >= 1
    assert result.metrics["net_pnl_paise"] > 0
    assert result.regime_breakdown
    assert result.validation["profile_passed"] is False  # too few trades: honest
    splits = walk_forward_splits(100, train=60, test=20)
    assert splits[0] == (range(0, 60), range(60, 80))
    assert all(max(train) < min(test) for train, test in splits)


def test_backtest_no_lookahead_future_mutation():
    candles = trending_candles()
    baseline = run_backtest({"TEST": candles}, strategy_id="volume-surge-v1")
    mutated = list(candles)
    for i in range(90, len(mutated)):
        c = mutated[i]
        mutated[i] = c.model_copy(
            update={
                "open_paise": c.open_paise * 2,
                "high_paise": c.high_paise * 2,
                "low_paise": c.low_paise * 2,
                "close_paise": c.close_paise * 2,
                "volume": 999999,
            }
        )
    rerun = run_backtest({"TEST": mutated}, strategy_id="volume-surge-v1")
    cutoff = candles[89].ts.isoformat()
    past = [d for d in baseline.decision_log if str(d["ts"]) <= cutoff]
    past_rerun = [d for d in rerun.decision_log if str(d["ts"]) <= cutoff]
    assert past == past_rerun
    past_trades = [t for t in baseline.trades if t.exit_ts <= candles[89].ts]
    assert past_trades == [t for t in rerun.trades if t.exit_ts <= candles[89].ts]


def test_journal_roundtrip_and_summary(tmp_path):
    decisions = evaluate_universe(
        {"TEST": breakout_candles(), "FLAT": series([10000] * 40, symbol="FLAT")},
        context=PortfolioContext(equity_paise=50_000_000),
    )
    memory = InMemoryJournal()
    sqlite = SQLiteJournal(tmp_path / "journal.db")
    for decision in decisions:
        entry = entry_from_decision(decision)
        memory.record(entry)
        sqlite.record(entry)
    assert len(sqlite.entries()) == len(memory.entries()) == len(decisions)
    summary = review_summary(memory.entries())
    assert summary["skipped_opportunities"] >= 1
    assert summary["decisions"]


def test_api_opportunities_and_backtest():
    client = TestClient(app)
    candles = [c.model_dump(mode="json") for c in breakout_candles()]
    response = client.post("/opportunities/evaluate", json={"candles_by_symbol": {"TEST": candles}})
    assert response.status_code == 200
    body = response.json()
    assert body["live_enabled"] is False
    assert any(d["decision"] == "TRADE" for d in body["decisions"])

    trend = [c.model_dump(mode="json") for c in trending_candles()]
    response = client.post(
        "/backtest/run",
        json={"candles_by_symbol": {"TEST": trend}, "strategy_id": "volume-surge-v1"},
    )
    assert response.status_code == 200
    assert response.json()["result"]["metrics"]["trades"] >= 1
    bad = client.post(
        "/backtest/run", json={"candles_by_symbol": {"TEST": trend}, "strategy_id": "nope"}
    )
    assert bad.status_code == 422
