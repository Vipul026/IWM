"""FastAPI app: health, system state, paper proposal evaluation.

No live endpoint exists. Paper proposals flow risk -> Guardian -> paper.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import FastAPI
from pydantic import BaseModel

from iwm import __version__
from iwm.config import Settings
from iwm.data.models import AggregatedCandle
from iwm.data.provider import default_providers
from iwm.data.regime import classify_regime
from iwm.data.replay import ReplayProvider
from iwm.domain import Instrument, OrderProposal, Quote, Side, utcnow
from iwm.paper import PaperEngine
from iwm.risk import estimate_cost_per_unit_paise, size_position

settings = Settings.from_env()
engine = PaperEngine(settings=settings)
app = FastAPI(title="IWM$ (paper only)", version=__version__)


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
    decision, fill = engine.submit(proposal, quote)
    return {
        "decision": decision.decision,
        "reasons": list(decision.reasons),
        "quantity": sizing.quantity,
        "planned_loss_paise": sizing.planned_loss_paise,
        "fill": fill.__dict__ if fill else None,
        "guardian_version": decision.guardian_version,
        "decision_hash": decision.decision_hash,
    }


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
