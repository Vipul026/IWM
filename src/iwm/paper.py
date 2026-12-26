"""Paper engine: isolated, no broker credentials, no network.

State is durable when run through iwm.runtime (Phase 7); the engine
itself stays storage-agnostic and snapshot/restore-able.

Applies only Guardian-approved proposals. Fills include slippage and
costs so paper rehearses live economics. Stop/trailing handled on mark
updates; exits are simulated, never routed anywhere.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from iwm.config import Settings
from iwm.domain import OrderProposal, Paise, Position, Quote, Side, utcnow
from iwm.guardian import Guardian, GuardianDecision, GuardianState, PortfolioState
from iwm.risk import aggregate_risk_paise, estimate_cost_per_unit_paise, update_trailing_stop


@dataclass
class PaperFill:
    proposal_id: str
    symbol: str
    side: Side
    quantity: int
    fill_price_paise: Paise
    costs_paise: Paise
    state: str = "FILLED"  # paper orders execute immediately as fills
    ts: datetime = field(default_factory=utcnow)


@dataclass
class PaperEngine:
    settings: Settings = field(default_factory=Settings)
    cash_paise: Paise = field(init=False)
    positions: dict[str, Position] = field(default_factory=dict)
    realised_pnl_paise: Paise = 0
    fills: list[PaperFill] = field(default_factory=list)
    guardian: Guardian = field(init=False)
    guardian_state: GuardianState = field(default_factory=GuardianState)

    def __post_init__(self) -> None:
        self.cash_paise = self.settings.paper_capital_paise
        self.guardian = Guardian(self.settings)

    def equity_paise(self, marks: dict[str, Paise]) -> Paise | None:
        total = self.cash_paise
        for pos in self.positions.values():
            mark = marks.get(pos.symbol)
            if mark is None:
                return None  # unverified equity is missing input, not zero
            total += pos.unrealised_pnl_paise(mark)
        return total + self.realised_pnl_paise

    def portfolio_state(self, marks: dict[str, Paise]) -> PortfolioState:
        positions = list(self.positions.values())
        agg = aggregate_risk_paise(positions, marks)
        return PortfolioState(
            equity_paise=self.equity_paise(marks),
            positions=positions,
            marks=marks,
            unknown_exposure=agg is None and bool(positions),
            reconciled=True,
            aggregate_risk_paise=agg if agg is not None else 0,
            cluster_risk_paise=0,
        )

    def submit(
        self, proposal: OrderProposal, quote: Quote
    ) -> tuple[GuardianDecision, PaperFill | None]:
        marks = {quote.symbol: quote.last_price_paise or proposal.entry_ref_paise}
        decision = self.guardian.validate(
            proposal, quote, self.portfolio_state(marks), self.guardian_state
        )
        if not decision.approved:
            return decision, None
        self.guardian.record_submission(proposal, self.guardian_state)
        assert quote.last_price_paise is not None  # Guardian approved => price present
        assert proposal.stop_loss_paise is not None
        assert proposal.planned_loss_paise is not None
        spread = quote.spread_paise or 0
        slip = spread // 2
        fill_price = (
            quote.last_price_paise + slip
            if proposal.side is Side.LONG
            else quote.last_price_paise - slip
        )
        cost_per_unit = estimate_cost_per_unit_paise(
            fill_price, proposal.instrument.tick_size_paise
        )
        costs = cost_per_unit * proposal.quantity
        pos = Position(
            position_id=f"paper-{uuid.uuid4().hex[:12]}",
            symbol=proposal.instrument.symbol,
            side=proposal.side,
            quantity=proposal.quantity,
            avg_entry_paise=fill_price,
            stop_loss_paise=proposal.stop_loss_paise,
            initial_stop_paise=proposal.stop_loss_paise,
            initial_risk_paise=proposal.planned_loss_paise,
            sector=proposal.instrument.sector,
            strategy_id=proposal.strategy_id,
            strategy_position_id=proposal.strategy_position_id,
        )
        self.positions[pos.position_id] = pos
        fill = PaperFill(
            proposal.proposal_id, pos.symbol, pos.side, pos.quantity, fill_price, costs
        )
        self.fills.append(fill)
        return decision, fill

    def on_mark(self, symbol: str, mark_paise: Paise, atr_paise: Paise | None = None) -> list[str]:
        """Update trailing stops; exit positions whose stop is hit. Returns exited ids."""
        exited: list[str] = []
        for pos in list(self.positions.values()):
            if pos.symbol != symbol:
                continue
            pos.stop_loss_paise = update_trailing_stop(
                pos, mark_paise=mark_paise, atr_paise=atr_paise
            )
            hit = (pos.side is Side.LONG and mark_paise <= pos.stop_loss_paise) or (
                pos.side is Side.SHORT and mark_paise >= pos.stop_loss_paise
            )
            if hit:
                pnl = pos.unrealised_pnl_paise(mark_paise)
                costs = estimate_cost_per_unit_paise(mark_paise, 5) * pos.quantity
                self.realised_pnl_paise += pnl - costs
                del self.positions[pos.position_id]
                exited.append(pos.position_id)
        return exited
