"""Unified Opportunity Engine (spec: TRADE / WATCH / SKIP).

Ranking score, probability, confidence, expected R and risk are kept
separate. Probability is ``None`` (uncalibrated) — no calibrated model
exists yet, and inventing one would be dishonest. No-trade is a
first-class, recorded decision.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field

from iwm.config import Settings
from iwm.data.models import AggregatedCandle
from iwm.data.quality import QualityReport, check_candles
from iwm.data.regime import Regime, RegimeResult, classify_regime
from iwm.domain import Decision, DecisionRecord, Side, utcnow
from iwm.scanners import ScannerHit, ScannerOutcome, scan_universe

OPPORTUNITY_VERSION = "opportunity-v1"
TRADE_MIN_SCORE = 70.0
WATCH_MIN_SCORE = 55.0
MIN_QUALITY_TRADE = 80.0
MIN_QUALITY_WATCH = 60.0
MIN_EXPECTED_R = 1.5


@dataclass(frozen=True)
class PortfolioContext:
    equity_paise: int
    open_positions: int = 0
    aggregate_risk_pct: float = 0.0
    daily_loss_pct: float = 0.0
    weekly_loss_pct: float = 0.0
    unknown_exposure: bool = False
    held_symbols: frozenset[str] = field(default_factory=frozenset)


class OpportunityDecision(BaseModel):
    decision: Decision
    symbol: str
    scanner_id: str | None = None
    side: Side | None = None
    ranking_score: float | None = None
    probability: float | None = None  # uncalibrated: deliberately None
    probability_label: str = "uncalibrated"
    confidence: float | None = None
    expected_r: float | None = None
    risk_summary: dict[str, object] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list)
    hit: ScannerHit | None = None
    regime: str | None = None
    quality_score: float | None = None
    record: DecisionRecord


def _inputs_hash(
    symbol: str,
    candles: Sequence[AggregatedCandle],
    regime: RegimeResult,
    quality: QualityReport,
    context: PortfolioContext,
) -> str:
    payload = {
        "symbol": symbol,
        "candles": [
            [c.ts.isoformat(), c.open_paise, c.high_paise, c.low_paise, c.close_paise, c.volume]
            for c in candles
            if c.is_complete
        ],
        "regime": regime.regime.value,
        "quality": round(quality.score, 2),
        "equity": context.equity_paise,
        "open_positions": context.open_positions,
        "version": OPPORTUNITY_VERSION,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _regime_gate(hit: ScannerHit, regime: RegimeResult) -> tuple[str, str]:
    """Return (verdict, reason): ok | watch | skip."""
    r = regime.regime
    if r is Regime.UNKNOWN:
        return "watch", "regime unknown: insufficient evidence to trade"
    if r is Regime.VOLATILE:
        return "watch", "volatile regime: stand aside unless setup is exceptional"
    if hit.scanner_id == "mean_reversion":
        if r is Regime.RANGE:
            return "ok", "range regime suits mean reversion"
        return "skip", f"{r.value} regime fights mean reversion"
    if hit.side is Side.LONG and r is Regime.TREND_DOWN:
        return "skip", "long setup against TREND_DOWN regime"
    if hit.side is Side.SHORT and r is Regime.TREND_UP:
        return "skip", "short setup against TREND_UP regime"
    return "ok", f"{r.value} regime compatible with {hit.side.value} {hit.scanner_id}"


def evaluate_hit(
    hit: ScannerHit,
    *,
    regime: RegimeResult,
    quality: QualityReport,
    context: PortfolioContext,
    settings: Settings | None = None,
    inputs_hash: str = "",
    now: datetime | None = None,
) -> OpportunityDecision:
    settings = settings or Settings()
    now = now or utcnow()
    reasons: list[str] = list(hit.reasons)
    decision = Decision.TRADE

    def downgrade(to: Decision, reason: str) -> None:
        nonlocal decision
        reasons.append(reason)
        order = {Decision.TRADE: 0, Decision.WATCH: 1, Decision.SKIP: 2}
        if order[to] > order[decision]:
            decision = to

    if hit.score < WATCH_MIN_SCORE:
        downgrade(Decision.SKIP, f"score {hit.score:.1f} below watch threshold {WATCH_MIN_SCORE}")
    elif hit.score < TRADE_MIN_SCORE:
        downgrade(Decision.WATCH, f"score {hit.score:.1f} below trade threshold {TRADE_MIN_SCORE}")
    if quality.score < MIN_QUALITY_WATCH:
        downgrade(Decision.SKIP, f"data quality {quality.score:.0f} too poor to act")
    elif quality.score < MIN_QUALITY_TRADE:
        downgrade(Decision.WATCH, f"data quality {quality.score:.0f} below trade bar")
    verdict, gate_reason = _regime_gate(hit, regime)
    reasons.append(gate_reason)
    if verdict == "skip":
        downgrade(Decision.SKIP, "regime gate: skip")
    elif verdict == "watch":
        downgrade(Decision.WATCH, "regime gate: watch")
    if hit.expected_r < MIN_EXPECTED_R:
        downgrade(
            Decision.WATCH if hit.expected_r >= 1.0 else Decision.SKIP,
            f"expected R {hit.expected_r:.2f} below {MIN_EXPECTED_R}",
        )
    if context.unknown_exposure:
        downgrade(Decision.SKIP, "unknown/unreconciled exposure blocks new trades")
    if context.open_positions >= settings.max_open_positions:
        downgrade(Decision.SKIP, f"max open positions {settings.max_open_positions} reached")
    if context.aggregate_risk_pct >= settings.aggregate_risk_cap_pct:
        downgrade(Decision.SKIP, "aggregate risk cap reached")
    if context.daily_loss_pct >= settings.daily_loss_limit_pct:
        downgrade(Decision.SKIP, "daily loss limit reached")
    if context.weekly_loss_pct >= settings.weekly_loss_limit_pct:
        downgrade(Decision.SKIP, "weekly loss limit reached")
    if hit.symbol in context.held_symbols:
        downgrade(Decision.WATCH, "already holding this symbol; no pyramiding by default")
    if decision is Decision.TRADE:
        reasons.append("all gates passed: score, quality, regime, expected R, portfolio risk")

    confidence = round(min(0.95, (hit.score / 100.0) * 0.6 + regime.confidence * 0.4), 3)
    record = DecisionRecord(
        decision_id=f"opp-{inputs_hash[:12]}-{hit.symbol}-{hit.scanner_id}",
        decision=decision,
        symbol=hit.symbol,
        strategy_id=hit.scanner_id,
        probability=None,
        confidence=confidence,
        ranking_score=hit.score,
        reasons=reasons,
        data_snapshot_ref=inputs_hash or None,
        model_version=OPPORTUNITY_VERSION,
        feature_version=regime.feature_version,
        config_version=settings.cost_model_version,
        risk_policy_version=settings.risk_policy_version,
        ts=now,
    )
    return OpportunityDecision(
        decision=decision,
        symbol=hit.symbol,
        scanner_id=hit.scanner_id,
        side=hit.side,
        ranking_score=hit.score,
        probability=None,
        confidence=confidence,
        expected_r=round(hit.expected_r, 3),
        risk_summary={
            "entry_ref_paise": hit.entry_ref_paise,
            "stop_ref_paise": hit.stop_ref_paise,
            "target_ref_paise": hit.target_ref_paise,
            "risk_per_unit_paise": abs(hit.entry_ref_paise - hit.stop_ref_paise),
            "aggregate_risk_pct": context.aggregate_risk_pct,
            "open_positions": context.open_positions,
        },
        reasons=reasons,
        hit=hit,
        regime=regime.regime.value,
        quality_score=quality.score,
        record=record,
    )


def evaluate_universe(
    candles_by_symbol: Mapping[str, Sequence[AggregatedCandle]],
    *,
    context: PortfolioContext,
    regime_candles: Sequence[AggregatedCandle] | None = None,
    scanner_ids: Sequence[str] | None = None,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> list[OpportunityDecision]:
    """Evaluate every symbol; symbols with no hit get an explicit SKIP."""
    settings = settings or Settings()
    now = now or utcnow()
    outcomes = scan_universe(candles_by_symbol, scanner_ids)
    by_symbol: dict[str, list[ScannerOutcome]] = {}
    for outcome in outcomes:
        by_symbol.setdefault(outcome.symbol, []).append(outcome)

    decisions: list[OpportunityDecision] = []
    for symbol in sorted(candles_by_symbol):
        candles = list(candles_by_symbol[symbol])
        regime = classify_regime(list(regime_candles) if regime_candles else candles)
        quality = check_candles(candles)
        digest = _inputs_hash(symbol, candles, regime, quality, context)
        hits = [o.hit for o in by_symbol.get(symbol, []) if o.hit is not None]
        if not hits:
            no_hit_reasons = [
                f"{o.scanner_id}: {'; '.join(o.reasons)}" for o in by_symbol.get(symbol, [])
            ] or ["no scanner outcomes"]
            record = DecisionRecord(
                decision_id=f"opp-{digest[:12]}-{symbol}-no-hit",
                decision=Decision.SKIP,
                symbol=symbol,
                strategy_id="opportunity-engine",
                probability=None,
                confidence=regime.confidence,
                ranking_score=None,
                reasons=["no scanner hit; doing nothing is the decision", *no_hit_reasons],
                data_snapshot_ref=digest,
                model_version=OPPORTUNITY_VERSION,
                feature_version=regime.feature_version,
                config_version=settings.cost_model_version,
                risk_policy_version=settings.risk_policy_version,
                ts=now,
            )
            decisions.append(
                OpportunityDecision(
                    decision=Decision.SKIP,
                    symbol=symbol,
                    confidence=regime.confidence,
                    reasons=record.reasons,
                    regime=regime.regime.value,
                    quality_score=quality.score,
                    record=record,
                )
            )
            continue
        for hit in hits:
            decisions.append(
                evaluate_hit(
                    hit,
                    regime=regime,
                    quality=quality,
                    context=context,
                    settings=settings,
                    inputs_hash=digest,
                    now=now,
                )
            )
    order = {Decision.TRADE: 0, Decision.WATCH: 1, Decision.SKIP: 2}
    return sorted(decisions, key=lambda d: (order[d.decision], -(d.ranking_score or 0.0), d.symbol))
