"""Event-driven backtester over replay candles.

No-lookahead contract: a signal computed at candle ``i`` close can
only fill at candle ``i+1`` open or later, indicators use candles
``<= i``, and mutating future candles cannot change past decisions
(covered by tests). Costs/slippage use the same versioned cost model
as paper trading. Backtest results are research evidence, not proof
of edge — see strategy validation profiles.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field

from iwm.config import Settings
from iwm.data.features import atr
from iwm.data.models import AggregatedCandle
from iwm.data.quality import check_candles
from iwm.data.regime import classify_regime
from iwm.domain import Decision, Paise, Side
from iwm.opportunity import PortfolioContext, evaluate_hit
from iwm.risk import estimate_cost_per_unit_paise, size_position
from iwm.scanners import SCANNERS, ScannerConfig, ScannerHit
from iwm.strategy import StrategyDefinition, get_strategy

BACKTEST_VERSION = "backtest-v1"


@dataclass(frozen=True)
class BacktestConfig:
    initial_capital_paise: Paise = 50_000_000
    max_open_positions: int = 5
    tick_size_paise: Paise = 5
    lot_size: int = 1
    scanner: ScannerConfig = field(default_factory=ScannerConfig)


class BacktestTrade(BaseModel):
    symbol: str
    side: Side
    strategy_id: str
    entry_ts: datetime
    exit_ts: datetime
    entry_paise: Paise
    exit_paise: Paise
    quantity: int
    pnl_paise: Paise
    realised_r: float
    exit_reason: str
    regime: str


class BacktestResult(BaseModel):
    strategy_id: str
    version: str = BACKTEST_VERSION
    trades: list[BacktestTrade] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    regime_breakdown: dict[str, dict[str, float]] = Field(default_factory=dict)
    skipped_opportunities: int = 0
    skipped_reasons: dict[str, int] = Field(default_factory=dict)
    decision_log: list[dict[str, object]] = Field(default_factory=list)
    equity_curve: list[tuple[str, int]] = Field(default_factory=list)
    validation: dict[str, object] = Field(default_factory=dict)


def walk_forward_splits(
    n: int, *, train: int, test: int, step: int | None = None
) -> list[tuple[range, range]]:
    """Expanding/rolling walk-forward (train, test) index ranges."""
    if train <= 0 or test <= 0:
        raise ValueError("train/test must be positive")
    step = step or test
    splits: list[tuple[range, range]] = []
    start = 0
    while start + train + test <= n:
        splits.append((range(start, start + train), range(start + train, start + train + test)))
        start += step
    return splits


@dataclass
class _OpenPosition:
    hit: ScannerHit
    strategy_id: str
    entry_ts: datetime
    entry_paise: Paise
    stop_paise: Paise
    initial_stop_paise: Paise
    target_paise: Paise
    quantity: int
    initial_quantity: int
    initial_risk_paise: Paise
    cost_per_unit_paise: Paise
    regime: str
    bars_held: int = 0
    partial_done: bool = False
    realised_pnl_paise: Paise = 0


def _direction(side: Side) -> int:
    return 1 if side is Side.LONG else -1


def run_backtest(
    candles_by_symbol: Mapping[str, Sequence[AggregatedCandle]],
    *,
    strategy_id: str = "momentum-breakout-v1",
    settings: Settings | None = None,
    config: BacktestConfig | None = None,
) -> BacktestResult:
    settings = settings or Settings()
    config = config or BacktestConfig(initial_capital_paise=settings.paper_capital_paise)
    strategy: StrategyDefinition = get_strategy(strategy_id)
    scanner = SCANNERS[strategy.scanner_id]

    events: list[AggregatedCandle] = []
    for candles in candles_by_symbol.values():
        events.extend(c for c in candles if c.is_complete)
    events.sort(key=lambda c: (c.ts, c.symbol))

    history: dict[str, list[AggregatedCandle]] = {}
    marks: dict[str, Paise] = {}
    positions: dict[str, _OpenPosition] = {}
    pending: dict[str, tuple[ScannerHit, str]] = {}
    trades: list[BacktestTrade] = []
    decision_log: list[dict[str, object]] = []
    skipped_reasons: dict[str, int] = {}
    realised_total = 0
    equity_curve: list[tuple[str, int]] = []
    last_date: str | None = None

    def equity() -> int:
        unrealised = sum(
            _direction(p.hit.side)
            * (marks.get(p.hit.symbol, p.entry_paise) - p.entry_paise)
            * p.quantity
            for p in positions.values()
        )
        return config.initial_capital_paise + realised_total + unrealised

    def close_position(
        pos: _OpenPosition, candle: AggregatedCandle, exit_price: Paise, reason: str, qty: int
    ) -> None:
        nonlocal realised_total
        exit_cost = estimate_cost_per_unit_paise(exit_price, config.tick_size_paise)
        pnl = (
            _direction(pos.hit.side) * (exit_price - pos.entry_paise) * qty
            - (pos.cost_per_unit_paise + exit_cost) * qty
        )
        realised_total += pnl
        pos.realised_pnl_paise += pnl
        pos.quantity -= qty
        trades.append(
            BacktestTrade(
                symbol=pos.hit.symbol,
                side=pos.hit.side,
                strategy_id=pos.strategy_id,
                entry_ts=pos.entry_ts,
                exit_ts=candle.ts,
                entry_paise=pos.entry_paise,
                exit_paise=exit_price,
                quantity=qty,
                pnl_paise=pnl,
                realised_r=round(pnl / pos.initial_risk_paise, 4)
                if pos.initial_risk_paise > 0
                else 0.0,
                exit_reason=reason,
                regime=pos.regime,
            )
        )

    for candle in events:
        symbol = candle.symbol
        marks[symbol] = candle.close_paise
        date_key = candle.ts.date().isoformat()
        if last_date is not None and date_key != last_date:
            equity_curve.append((last_date, equity()))
        last_date = date_key

        # 1) Fill pending signal at this candle's open (signal was prior close).
        if symbol in pending and symbol not in positions:
            hit, regime_name = pending.pop(symbol)
            slip = estimate_cost_per_unit_paise(candle.open_paise, config.tick_size_paise)
            entry = candle.open_paise + _direction(hit.side) * (slip // 2)
            cost = estimate_cost_per_unit_paise(entry, config.tick_size_paise)
            try:
                sizing = size_position(
                    equity_paise=max(1, equity()),
                    risk_pct=strategy.risk_pct or settings.risk_per_trade_pct,
                    side=hit.side,
                    entry_paise=entry,
                    stop_paise=hit.stop_ref_paise,
                    lot_size=config.lot_size,
                    cost_per_unit_paise=cost,
                )
            except ValueError:
                sizing = None
            if sizing is not None and sizing.quantity > 0:
                positions[symbol] = _OpenPosition(
                    hit=hit,
                    strategy_id=strategy.strategy_id,
                    entry_ts=candle.ts,
                    entry_paise=entry,
                    stop_paise=hit.stop_ref_paise,
                    initial_stop_paise=hit.stop_ref_paise,
                    target_paise=hit.target_ref_paise,
                    quantity=sizing.quantity,
                    initial_quantity=sizing.quantity,
                    initial_risk_paise=sizing.planned_loss_paise,
                    cost_per_unit_paise=cost,
                    regime=regime_name,
                )
            else:
                skipped_reasons["sizing_zero"] = skipped_reasons.get("sizing_zero", 0) + 1
        elif symbol in pending:
            pending.pop(symbol)
            skipped_reasons["already_held"] = skipped_reasons.get("already_held", 0) + 1

        history.setdefault(symbol, []).append(candle)

        # 2) Manage open position on this candle (stop checked before target).
        pos = positions.get(symbol)
        if pos is not None and candle.ts > pos.entry_ts:
            pos.bars_held += 1
            direction = _direction(pos.hit.side)
            favourable = candle.high_paise if direction > 0 else candle.low_paise
            adverse = candle.low_paise if direction > 0 else candle.high_paise
            risk_per_unit = abs(pos.entry_paise - pos.initial_stop_paise)
            stop_hit = adverse <= pos.stop_paise if direction > 0 else adverse >= pos.stop_paise
            target_hit = (
                favourable >= pos.target_paise if direction > 0 else favourable <= pos.target_paise
            )
            if stop_hit:
                close_position(pos, candle, pos.stop_paise, "stop_loss", pos.quantity)
                del positions[symbol]
                pos = None
            else:
                if (
                    not pos.partial_done
                    and risk_per_unit > 0
                    and direction * (favourable - pos.entry_paise)
                    >= strategy.partial_exit_r * risk_per_unit
                    and pos.quantity > 1
                ):
                    partial_qty = max(1, math.floor(pos.quantity * strategy.partial_exit_fraction))
                    partial_price = pos.entry_paise + direction * math.ceil(
                        strategy.partial_exit_r * risk_per_unit
                    )
                    close_position(pos, candle, partial_price, "partial_1r", partial_qty)
                    pos.partial_done = True
                    pos.stop_paise = (
                        max(pos.stop_paise, pos.entry_paise)
                        if direction > 0
                        else min(pos.stop_paise, pos.entry_paise)
                    )
                if pos.quantity > 0 and target_hit:
                    close_position(pos, candle, pos.target_paise, "target", pos.quantity)
                    del positions[symbol]
                    pos = None
                elif pos.quantity > 0 and pos.bars_held >= strategy.max_holding_bars:
                    close_position(pos, candle, candle.close_paise, "time_exit", pos.quantity)
                    del positions[symbol]
                    pos = None
                elif pos.quantity > 0:
                    atr_value = atr(history[symbol], 14)[-1]
                    if atr_value:
                        trail = math.ceil(strategy.trail_atr_multiple * atr_value)
                        candidate = candle.close_paise - direction * trail
                        pos.stop_paise = (
                            max(pos.stop_paise, candidate)
                            if direction > 0
                            else min(pos.stop_paise, candidate)
                        )

        # 3) Signal at this candle's close for a future fill.
        outcome = scanner(history[symbol], config.scanner)
        if outcome.hit is not None:
            hit = outcome.hit
            regime = classify_regime(history[symbol])
            quality = check_candles(history[symbol])
            context = PortfolioContext(
                equity_paise=max(1, equity()),
                open_positions=len(positions),
                held_symbols=frozenset(positions),
            )
            decision = evaluate_hit(
                hit, regime=regime, quality=quality, context=context, settings=settings
            )
            decision_log.append(
                {
                    "ts": candle.ts.isoformat(),
                    "symbol": symbol,
                    "decision": decision.decision.value,
                    "score": hit.score,
                    "scanner_id": hit.scanner_id,
                }
            )
            if decision.decision is Decision.TRADE and len(positions) < config.max_open_positions:
                pending.setdefault(symbol, (hit, regime.regime.value))
            else:
                key = (
                    "max_positions"
                    if decision.decision is Decision.TRADE
                    else decision.decision.value.lower()
                )
                skipped_reasons[key] = skipped_reasons.get(key, 0) + 1

    # Force-close anything left at last marks.
    if events:
        last = events[-1]
        for pos in list(positions.values()):
            close_position(
                pos, last, marks.get(pos.hit.symbol, pos.entry_paise), "end_of_data", pos.quantity
            )
        positions.clear()
        if last_date is not None:
            equity_curve.append((last_date, equity()))

    metrics = _metrics(trades, equity_curve, config.initial_capital_paise)
    breakdown: dict[str, dict[str, float]] = {}
    for trade in trades:
        bucket = breakdown.setdefault(
            trade.regime, {"trades": 0.0, "pnl_paise": 0.0, "expectancy_r": 0.0}
        )
        bucket["trades"] += 1
        bucket["pnl_paise"] += trade.pnl_paise
        bucket["expectancy_r"] += trade.realised_r
    for bucket in breakdown.values():
        if bucket["trades"]:
            bucket["expectancy_r"] = round(bucket["expectancy_r"] / bucket["trades"], 4)
    passed, validation_reasons = strategy.validation.assess(metrics, len(breakdown))
    return BacktestResult(
        strategy_id=strategy.strategy_id,
        trades=trades,
        metrics=metrics,
        regime_breakdown=breakdown,
        skipped_opportunities=sum(skipped_reasons.values()),
        skipped_reasons=skipped_reasons,
        decision_log=decision_log,
        equity_curve=equity_curve,
        validation={"profile_passed": passed, "reasons": validation_reasons},
    )


def _metrics(
    trades: list[BacktestTrade], equity_curve: list[tuple[str, int]], initial_capital: int
) -> dict[str, float]:
    if not trades:
        return {
            "trades": 0.0,
            "win_rate": 0.0,
            "expectancy_r": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_daily": 0.0,
            "net_pnl_paise": 0.0,
            "return_pct": 0.0,
        }
    wins = [t for t in trades if t.pnl_paise > 0]
    gross_profit = sum(t.pnl_paise for t in wins)
    gross_loss = abs(sum(t.pnl_paise for t in trades if t.pnl_paise < 0))
    net = sum(t.pnl_paise for t in trades)
    peak = float(initial_capital)
    max_dd = 0.0
    for _, value in equity_curve:
        peak = max(peak, float(value))
        if peak > 0:
            max_dd = max(max_dd, (peak - value) / peak * 100.0)
    daily_returns: list[float] = []
    for i in range(1, len(equity_curve)):
        prev = equity_curve[i - 1][1]
        if prev > 0:
            daily_returns.append(equity_curve[i][1] / prev - 1.0)
    sharpe = 0.0
    if len(daily_returns) >= 2:
        stdev = statistics.pstdev(daily_returns)
        if stdev > 0:
            sharpe = statistics.mean(daily_returns) / stdev * math.sqrt(252)
    return {
        "trades": float(len(trades)),
        "win_rate": round(len(wins) / len(trades), 4),
        "expectancy_r": round(sum(t.realised_r for t in trades) / len(trades), 4),
        "profit_factor": round(gross_profit / gross_loss, 4)
        if gross_loss
        else (999.0 if gross_profit > 0 else 0.0),
        "max_drawdown_pct": round(max_dd, 4),
        "sharpe_daily": round(sharpe, 4),
        "net_pnl_paise": float(net),
        "return_pct": round(net / initial_capital * 100.0, 4) if initial_capital else 0.0,
    }
