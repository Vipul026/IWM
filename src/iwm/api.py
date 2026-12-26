"""FastAPI app: health, system state, paper proposal evaluation.

No live endpoint exists. Paper proposals flow risk -> Guardian -> paper.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from iwm import __version__
from iwm.alerts import AlertDispatcher, Severity
from iwm.backtest import BacktestConfig, run_backtest
from iwm.config import Settings
from iwm.data.models import AggregatedCandle
from iwm.data.provider import default_providers
from iwm.data.regime import classify_regime
from iwm.data.replay import ReplayProvider
from iwm.domain import Instrument, OrderProposal, Quote, Side, SystemState, utcnow
from iwm.failure import InvalidTransition
from iwm.observability import (
    ComponentHealth,
    HealthStatus,
    Metrics,
    aggregate_health,
    get_logger,
    log_event,
)
from iwm.opportunity import PortfolioContext, evaluate_universe
from iwm.research import run_synthetic_research
from iwm.risk import estimate_cost_per_unit_paise, size_position
from iwm.runtime import DurablePaperRuntime
from iwm.sample_data import DEFAULT_DAYS, DEFAULT_SEED, generate_sample_dataset
from iwm.session import SessionManager, SessionState

settings = Settings.from_env()
# Phase 7: durable paper state (SQLite, IWM_STATE_PATH). Restart with
# prior state enters Recovery and blocks entries until reconciliation;
# corrupt state halts fail-closed. See docs/OPERATIONS.md.
runtime = DurablePaperRuntime(settings=settings)
engine = runtime.engine
failure_machine = runtime.failure_machine
# Phase 6 operations: session gate, alerts, metrics (paper only).
session_manager = SessionManager()
alert_dispatcher = AlertDispatcher()
metrics = Metrics()
logger = get_logger("iwm.api")
app = FastAPI(title="IWM$ (paper only)", version=__version__)
# Local terminal UI only: explicit localhost origins from env, never wildcard.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__, "mode": "paper"}


@app.get("/system/state")
def system_state() -> dict[str, object]:
    return {
        "system_state": engine.guardian_state.system_state.value,
        "kill_switch_engaged": engine.guardian_state.kill_switch_engaged,
        "live_enabled": False,
        "open_positions": len(engine.positions),
        "risk_policy_version": settings.risk_policy_version,
        "failure_state": failure_machine.state.value,
        "requires_reconciliation": runtime.requires_reconciliation,
        "durable_state": runtime.portfolio()["durable_state"],
    }


@app.get("/system/session")
def system_session() -> dict[str, object]:
    return session_manager.status().model_dump(mode="json")


@app.get("/system/health")
def system_health() -> dict[str, object]:
    """Aggregated health: api/data/session/failure (no secrets)."""
    session = session_manager.status()
    providers = [provider.health() for provider in default_providers()]
    any_configured = any(p.configured for p in providers)
    failure_status = (
        HealthStatus.OK
        if failure_machine.state is SystemState.NORMAL
        else HealthStatus.DEGRADED
        if failure_machine.state is SystemState.DEGRADED
        else HealthStatus.HALTED
    )
    health = aggregate_health(
        [
            ComponentHealth(name="api", status=HealthStatus.OK, detail=f"v{__version__} paper"),
            ComponentHealth(
                name="data",
                status=HealthStatus.OK if any_configured else HealthStatus.DEGRADED,
                detail="provider configured"
                if any_configured
                else "no live provider configured; replay/synthetic only",
            ),
            ComponentHealth(
                name="session",
                status=HealthStatus.OK
                if session.state is SessionState.OPEN
                else HealthStatus.DEGRADED,
                detail=f"{session.state.value}: {session.reason}",
            ),
            ComponentHealth(
                name="paper_state",
                status=HealthStatus.HALTED
                if runtime.corrupt
                else HealthStatus.DEGRADED
                if runtime.requires_reconciliation
                else HealthStatus.OK,
                detail=runtime.corrupt_detail
                or (
                    "restored; reconciliation required before entries"
                    if runtime.requires_reconciliation
                    else "durable paper state ok"
                ),
            ),
            ComponentHealth(
                name="failure",
                status=failure_status,
                detail=failure_machine.state.value,
            ),
        ]
    )
    return {
        **health.model_dump(mode="json"),
        "session": session.model_dump(mode="json"),
        "failure_state": failure_machine.state.value,
        "requires_reconciliation": runtime.requires_reconciliation,
        "failure_audit": [record.model_dump(mode="json") for record in failure_machine.audit[-10:]],
        "kill_switch_engaged": engine.guardian_state.kill_switch_engaged,
        "durable_state": runtime.portfolio()["durable_state"],
        "alerts_external_configured": alert_dispatcher.external_configured,
        "metrics": metrics.snapshot(),
    }


@app.get("/alerts")
def alerts(limit: int = Query(default=50, ge=1, le=500)) -> dict[str, object]:
    return {
        "alerts": [a.model_dump(mode="json") for a in alert_dispatcher.recent(limit)],
        "external_configured": alert_dispatcher.external_configured,
        "live_enabled": False,
    }


class PaperProposalRequest(BaseModel):
    symbol: str
    side: Side
    entry_paise: int
    stop_loss_paise: int
    last_price_paise: int
    bid_paise: int
    ask_paise: int
    bid_qty: int = 100_000
    ask_qty: int = 100_000
    atr_paise: int | None = None
    sector: str | None = None
    strategy_id: str = "manual-paper"


@app.post("/paper/proposals")
def paper_proposal(req: PaperProposalRequest) -> dict[str, object]:
    metrics.increment("paper_proposals_total")
    session = session_manager.status()
    failure_machine.sync_guardian(engine.guardian_state)
    engine.guardian_state.session_open = session.entries_allowed
    gate_reasons: list[str] = []
    if not session.entries_allowed:
        gate_reasons.append(f"SESSION_{session.state.value}: entries allowed only while OPEN")
    if not failure_machine.entries_allowed:
        gate_reasons.append(f"FAILURE_STATE_{failure_machine.state.value}")
    if engine.guardian_state.kill_switch_engaged:
        gate_reasons.append("KILL_SWITCH_ENGAGED")
    if runtime.corrupt:
        gate_reasons.append("PAPER_STATE_CORRUPT")
    if gate_reasons:
        metrics.increment("paper_proposals_gate_rejected_total")
        log_event(logger, 30, "paper proposal gate-rejected", reasons=gate_reasons)
        if not failure_machine.entries_allowed:
            alert_dispatcher.dispatch(
                Severity.WARNING,
                "Paper proposal blocked",
                f"failure state {failure_machine.state.value}",
                source="api",
            )
        return {
            "decision": "REJECT",
            "reasons": gate_reasons,
            "quantity": 0,
            "planned_loss_paise": None,
            "fill": None,
            "session_state": session.state.value,
            "failure_state": failure_machine.state.value,
        }
    instrument = Instrument(symbol=req.symbol, sector=req.sector)
    equity = engine.equity_paise({req.symbol: req.last_price_paise}) or settings.paper_capital_paise
    cost = estimate_cost_per_unit_paise(req.entry_paise, instrument.tick_size_paise)
    sizing = size_position(
        equity_paise=equity,
        risk_pct=settings.risk_per_trade_pct,
        side=req.side,
        entry_paise=req.entry_paise,
        stop_paise=req.stop_loss_paise,
        lot_size=instrument.lot_size,
        cost_per_unit_paise=cost,
    )
    now = utcnow()
    proposal = OrderProposal(
        proposal_id=f"prop-{now.timestamp():.0f}-{req.symbol}",
        idempotency_key=f"idem-{now.timestamp():.6f}-{req.symbol}-{req.side}",
        strategy_id=req.strategy_id,
        instrument=instrument,
        side=req.side,
        entry_ref_paise=req.entry_paise,
        stop_loss_paise=req.stop_loss_paise,
        quantity=sizing.quantity,
        planned_loss_paise=sizing.planned_loss_paise,
        slippage_allowance_paise=cost,
        created_at=now,
        expires_at=now + timedelta(seconds=30),
    )
    quote = Quote(
        symbol=req.symbol,
        last_price_paise=req.last_price_paise,
        bid_paise=req.bid_paise,
        ask_paise=req.ask_paise,
        bid_qty=req.bid_qty,
        ask_qty=req.ask_qty,
        atr_paise=req.atr_paise,
        provider="paper-manual",
        provider_validated=True,
        ts=now,
    )
    decision, fill = runtime.submit(proposal, quote)
    return {
        "decision": decision.decision,
        "reasons": list(decision.reasons),
        "quantity": sizing.quantity,
        "planned_loss_paise": sizing.planned_loss_paise,
        "fill": (
            {**fill.__dict__, "side": fill.side.value, "ts": fill.ts.isoformat()} if fill else None
        ),
        "guardian_version": decision.guardian_version,
        "decision_hash": decision.decision_hash,
    }


@app.get("/paper/portfolio")
def paper_portfolio() -> dict[str, object]:
    """Durable paper portfolio: positions, orders, PnL (marks optional)."""
    return runtime.portfolio()


class PortfolioMarksRequest(BaseModel):
    marks_paise: dict[str, int] = Field(default_factory=dict, max_length=100)


@app.post("/paper/portfolio/marks")
def paper_portfolio_marks(req: PortfolioMarksRequest) -> dict[str, object]:
    """Portfolio valued at caller-supplied marks; missing mark = unknown PnL."""
    if any(mark <= 0 for mark in req.marks_paise.values()):
        raise HTTPException(status_code=422, detail="marks must be positive paise")
    return runtime.portfolio(req.marks_paise)


class ReconcileRequest(BaseModel):
    reconciled: bool
    actor: str = Field(default="operator", min_length=1, max_length=100)
    reason: str = Field(default="", max_length=500)


@app.post("/system/reconcile")
def system_reconcile(req: ReconcileRequest) -> dict[str, object]:
    """Complete Recovery → Reconciliation → Normal/Halted (operator attested)."""
    try:
        result = runtime.reconcile(reconciled=req.reconciled, actor=req.actor, reason=req.reason)
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    alert_dispatcher.dispatch(
        Severity.INFO if result["reconciled"] else Severity.WARNING,
        "Paper reconciliation " + ("passed" if result["reconciled"] else "failed"),
        str(result["detail"]),
        source="api",
    )
    return {**result, "live_enabled": False}


class KillSwitchRequest(BaseModel):
    engaged: bool
    reconciled: bool = False


@app.post("/system/kill-switch")
def system_kill_switch(req: KillSwitchRequest) -> dict[str, object]:
    """Stop only: blocks new entries; never cancels or liquidates (§7.7)."""
    if req.engaged:
        runtime.engage_kill_switch()
        alert_dispatcher.dispatch(
            Severity.WARNING, "Kill switch engaged", "new paper entries blocked", source="api"
        )
        return {"kill_switch_engaged": True, "live_enabled": False}
    if not runtime.disengage_kill_switch(reconciled=req.reconciled):
        raise HTTPException(
            status_code=409,
            detail="disengaging requires reconciled=true and NORMAL failure state",
        )
    return {"kill_switch_engaged": False, "live_enabled": False}


@app.get("/data/health")
def data_health() -> dict[str, object]:
    """Provider configured status only — credential values never exposed."""
    providers = [provider.health() for provider in default_providers()]
    providers.append(ReplayProvider().health())
    return {
        "providers": [
            {
                "name": health.name,
                "configured": health.configured,
                "connected": health.connected,
                "detail": health.detail,
            }
            for health in providers
        ],
        "live_enabled": False,
    }


class RegimeRequest(BaseModel):
    candles: list[AggregatedCandle]


@app.post("/data/regime")
def data_regime(req: RegimeRequest) -> dict[str, object]:
    result = classify_regime(req.candles)
    return {
        "regime": result.regime.value,
        "confidence": result.confidence,
        "probability": result.probability,
        "reasons": result.reasons,
        "feature_version": result.feature_version,
    }


# --- Phase 3: opportunity evaluation + backtest (research/paper only) ---


class OpportunityRequest(BaseModel):
    candles_by_symbol: dict[str, list[AggregatedCandle]] = Field(max_length=50)
    regime_candles: list[AggregatedCandle] | None = Field(default=None, max_length=5000)
    scanner_ids: list[str] | None = Field(default=None, max_length=10)
    open_positions: int = Field(default=0, ge=0, le=100)
    aggregate_risk_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    daily_loss_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    unknown_exposure: bool = False


@app.post("/opportunities/evaluate")
def opportunities_evaluate(req: OpportunityRequest) -> dict[str, object]:
    total = sum(len(v) for v in req.candles_by_symbol.values())
    if total > 20000:
        raise HTTPException(status_code=422, detail="too many candles (max 20000)")
    context = PortfolioContext(
        equity_paise=settings.paper_capital_paise,
        open_positions=req.open_positions,
        aggregate_risk_pct=req.aggregate_risk_pct,
        daily_loss_pct=req.daily_loss_pct,
        unknown_exposure=req.unknown_exposure,
    )
    try:
        decisions = evaluate_universe(
            req.candles_by_symbol,
            context=context,
            regime_candles=req.regime_candles,
            scanner_ids=req.scanner_ids,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "mode": "paper",
        "live_enabled": False,
        "decisions": [d.model_dump(mode="json") for d in decisions],
    }


class BacktestRequest(BaseModel):
    candles_by_symbol: dict[str, list[AggregatedCandle]] = Field(max_length=50)
    strategy_id: str = "momentum-breakout-v1"
    initial_capital_paise: int = Field(default=50_000_000, gt=0)
    max_open_positions: int = Field(default=5, ge=1, le=50)


@app.post("/backtest/run")
def backtest_run(req: BacktestRequest) -> dict[str, object]:
    total = sum(len(v) for v in req.candles_by_symbol.values())
    if total > 50000:
        raise HTTPException(status_code=422, detail="too many candles (max 50000)")
    try:
        result = run_backtest(
            req.candles_by_symbol,
            strategy_id=req.strategy_id,
            settings=settings,
            config=BacktestConfig(
                initial_capital_paise=req.initial_capital_paise,
                max_open_positions=req.max_open_positions,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"mode": "research", "live_enabled": False, "result": result.model_dump(mode="json")}


# --- Phase 5: synthetic research pipeline (labelled, not market data) ---


@app.get("/research/sample")
def research_sample(
    seed: int = Query(default=DEFAULT_SEED, ge=0, le=2**31 - 1),
    days: int = Query(default=DEFAULT_DAYS, ge=40, le=500),
    limit: int = Query(default=120, ge=1, le=500),
) -> dict[str, object]:
    """Deterministic synthetic candles (metadata + bounded tail per symbol)."""
    dataset = generate_sample_dataset(seed=seed, days=days)
    return {
        "synthetic": True,
        "label": dataset.metadata.label,
        "live_enabled": False,
        "metadata": dataset.metadata.model_dump(mode="json"),
        "candles_by_symbol": {
            symbol: [c.model_dump(mode="json") for c in candles[-limit:]]
            for symbol, candles in dataset.candles_by_symbol.items()
        },
    }


class ResearchRunRequest(BaseModel):
    seed: int = Field(default=DEFAULT_SEED, ge=0, le=2**31 - 1)
    days: int = Field(default=DEFAULT_DAYS, ge=40, le=500)
    strategy_id: str = "momentum-breakout-v1"


@app.post("/research/run")
def research_run(req: ResearchRunRequest) -> dict[str, object]:
    """Run regime+scanners+opportunity+backtest+journal on synthetic data."""
    try:
        return run_synthetic_research(
            seed=req.seed, days=req.days, strategy_id=req.strategy_id, settings=settings
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
