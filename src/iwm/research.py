"""End-to-end research run over the synthetic dataset.

Wires the existing engines together exactly as real provider data
will be wired later: regime -> scanners -> opportunity engine ->
backtest -> journal. Input is synthetic (see ``iwm.sample_data``) and
every payload says so; probability stays uncalibrated.
"""

from __future__ import annotations

from typing import cast

from iwm.backtest import BacktestConfig, run_backtest
from iwm.config import Settings
from iwm.data.quality import check_candles
from iwm.data.regime import classify_regime
from iwm.journal import InMemoryJournal, JournalEntry, entry_from_decision, review_summary
from iwm.opportunity import PortfolioContext, evaluate_universe
from iwm.sample_data import DEFAULT_DAYS, DEFAULT_SEED, generate_sample_dataset

INDEX_SYMBOL = "NIFTY"
CHART_CANDLES = 120
RECENT_TRADES = 20
RECENT_JOURNAL = 30


def run_synthetic_research(
    *,
    seed: int = DEFAULT_SEED,
    days: int = DEFAULT_DAYS,
    strategy_id: str = "momentum-breakout-v1",
    settings: Settings | None = None,
) -> dict[str, object]:
    settings = settings or Settings()
    dataset = generate_sample_dataset(seed=seed, days=days)
    index_candles = dataset.candles_by_symbol[INDEX_SYMBOL]
    stocks = {k: v for k, v in dataset.candles_by_symbol.items() if k != INDEX_SYMBOL}
    as_of = index_candles[-1].ts

    regime = classify_regime(index_candles)
    decisions = evaluate_universe(
        stocks,
        context=PortfolioContext(equity_paise=settings.paper_capital_paise),
        regime_candles=index_candles,
        settings=settings,
        now=as_of,
    )
    backtest = run_backtest(
        stocks,
        strategy_id=strategy_id,
        settings=settings,
        config=BacktestConfig(initial_capital_paise=settings.paper_capital_paise),
    )

    journal = InMemoryJournal()
    for i, decision in enumerate(decisions):
        entry = entry_from_decision(decision)
        entry.entry_id = f"synthetic-{seed}-decision-{i}"
        journal.record(entry)
    for i, trade in enumerate(backtest.trades):
        journal.record(
            JournalEntry(
                entry_id=f"synthetic-{seed}-trade-{i}",
                kind="trade",
                symbol=trade.symbol,
                strategy_id=trade.strategy_id,
                realised_r=trade.realised_r,
                pnl_paise=trade.pnl_paise,
                reasons=[f"backtest exit: {trade.exit_reason}", f"regime {trade.regime}"],
                ts=trade.exit_ts,
            )
        )
    entries = journal.entries()
    summary = review_summary(entries)
    top_skip = cast("list[tuple[str, int]]", summary["top_skip_reasons"])
    summary["top_skip_reasons"] = [list(item) for item in top_skip]

    return {
        "synthetic": True,
        "label": dataset.metadata.label,
        "mode": "paper",
        "live_enabled": False,
        "probability": None,
        "probability_label": "uncalibrated",
        "as_of": as_of.isoformat(),
        "metadata": dataset.metadata.model_dump(mode="json"),
        "regime": {
            "regime": regime.regime.value,
            "confidence": regime.confidence,
            "probability": regime.probability,
            "reasons": regime.reasons,
            "feature_version": regime.feature_version,
            "index_symbol": INDEX_SYMBOL,
        },
        "data_quality": {
            symbol: check_candles(candles).model_dump(mode="json")
            for symbol, candles in dataset.candles_by_symbol.items()
        },
        "opportunities": [d.model_dump(mode="json") for d in decisions],
        "backtest": {
            "strategy_id": backtest.strategy_id,
            "version": backtest.version,
            "metrics": backtest.metrics,
            "regime_breakdown": backtest.regime_breakdown,
            "skipped_opportunities": backtest.skipped_opportunities,
            "skipped_reasons": backtest.skipped_reasons,
            "validation": backtest.validation,
            "recent_trades": [t.model_dump(mode="json") for t in backtest.trades[-RECENT_TRADES:]],
            "equity_curve": backtest.equity_curve,
        },
        "journal": {
            "entries": [e.model_dump(mode="json") for e in entries[-RECENT_JOURNAL:]],
            "summary": summary,
        },
        "candles_by_symbol": {
            symbol: [c.model_dump(mode="json") for c in candles[-CHART_CANDLES:]]
            for symbol, candles in dataset.candles_by_symbol.items()
        },
    }
