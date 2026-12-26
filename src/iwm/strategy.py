"""Strategy definitions, validation profiles, proposal building.

A validation profile is defined BEFORE testing (spec: no moving the
goalposts after seeing results). Baseline strategies wrap scanners;
none has a proven edge until it clears its profile out-of-sample and
in paper trading.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from iwm.config import Settings
from iwm.domain import Instrument, OrderProposal, utcnow
from iwm.risk import estimate_cost_per_unit_paise, size_position
from iwm.scanners import ScannerHit


@dataclass(frozen=True)
class ValidationProfile:
    """Pre-registered graduation bar for one strategy (placeholders
    to be confirmed by Ashish before any live consideration)."""

    min_trades: int = 100
    min_regimes_covered: int = 3
    max_drawdown_pct: float = 10.0
    min_expectancy_r: float = 0.15
    min_profit_factor: float = 1.3
    requires_walk_forward: bool = True
    requires_paper_period: bool = True
    notes: str = "placeholder thresholds; confirm before graduation review"

    def assess(self, metrics: dict[str, float], regimes_covered: int) -> tuple[bool, list[str]]:
        reasons: list[str] = []
        if metrics.get("trades", 0) < self.min_trades:
            reasons.append(f"trades {metrics.get('trades', 0):.0f} < {self.min_trades}")
        if regimes_covered < self.min_regimes_covered:
            reasons.append(f"regimes {regimes_covered} < {self.min_regimes_covered}")
        if metrics.get("max_drawdown_pct", 999.0) > self.max_drawdown_pct:
            reasons.append("drawdown above profile cap")
        if metrics.get("expectancy_r", -999.0) < self.min_expectancy_r:
            reasons.append("expectancy R below profile floor")
        if metrics.get("profit_factor", 0.0) < self.min_profit_factor:
            reasons.append("profit factor below profile floor")
        return (not reasons, reasons or ["profile thresholds met (evidence still required)"])


@dataclass(frozen=True)
class StrategyDefinition:
    strategy_id: str
    scanner_id: str
    description: str
    style: str = "intraday"  # intraday | swing
    risk_pct: float | None = None  # None => settings default
    max_holding_bars: int = 30
    partial_exit_r: float = 1.0
    partial_exit_fraction: float = 0.5
    trail_atr_multiple: float = 2.0
    validation: ValidationProfile = field(default_factory=ValidationProfile)
    version: str = "strategy-v1"


BASELINE_STRATEGIES: dict[str, StrategyDefinition] = {
    s.strategy_id: s
    for s in [
        StrategyDefinition(
            "momentum-breakout-v1",
            "momentum_breakout",
            "20-candle breakout with EMA trend and volume confirmation",
        ),
        StrategyDefinition(
            "ema-pullback-v1",
            "ema_trend_pullback",
            "Pullback to EMA9 inside an EMA9>EMA21 uptrend",
            style="swing",
            max_holding_bars=60,
        ),
        StrategyDefinition(
            "volume-surge-v1",
            "volume_surge",
            "Directional volume surge (>=2x) with trend alignment bonus",
        ),
        StrategyDefinition(
            "mean-reversion-v1",
            "mean_reversion",
            "RSI extreme + ATR deviation from SMA20, target at the mean",
        ),
    ]
}


def get_strategy(strategy_id: str) -> StrategyDefinition:
    try:
        return BASELINE_STRATEGIES[strategy_id]
    except KeyError:
        raise ValueError(
            f"unknown strategy {strategy_id!r}; known: {sorted(BASELINE_STRATEGIES)}"
        ) from None


def build_proposal(
    hit: ScannerHit,
    *,
    instrument: Instrument,
    equity_paise: int,
    settings: Settings | None = None,
    strategy: StrategyDefinition | None = None,
    now: datetime | None = None,
    expiry_seconds: int = 30,
) -> OrderProposal:
    """Size a hit through the Strategy Risk Engine into a proposal.

    Quantity may be 0 when the risk budget cannot fund one lot; the
    Guardian will reject that — sizing never rounds up to force a trade.
    """
    settings = settings or Settings()
    now = now or utcnow()
    strategy_id = strategy.strategy_id if strategy else hit.scanner_id
    risk_pct = (strategy.risk_pct if strategy and strategy.risk_pct else None) or (
        settings.risk_per_trade_pct
    )
    cost = estimate_cost_per_unit_paise(hit.entry_ref_paise, instrument.tick_size_paise)
    sizing = size_position(
        equity_paise=equity_paise,
        risk_pct=risk_pct,
        side=hit.side,
        entry_paise=hit.entry_ref_paise,
        stop_paise=hit.stop_ref_paise,
        lot_size=instrument.lot_size,
        cost_per_unit_paise=cost,
    )
    fingerprint = hashlib.sha256(
        f"{strategy_id}|{hit.symbol}|{hit.candle_ts.isoformat()}|{hit.entry_ref_paise}".encode()
    ).hexdigest()[:16]
    return OrderProposal(
        proposal_id=f"prop-{fingerprint}",
        idempotency_key=f"idem-{fingerprint}",
        strategy_id=strategy_id,
        instrument=instrument,
        side=hit.side,
        entry_ref_paise=hit.entry_ref_paise,
        stop_loss_paise=hit.stop_ref_paise,
        quantity=sizing.quantity,
        planned_loss_paise=sizing.planned_loss_paise,
        slippage_allowance_paise=cost,
        style=strategy.style if strategy else "intraday",
        created_at=now,
        expires_at=now + timedelta(seconds=expiry_seconds),
    )
