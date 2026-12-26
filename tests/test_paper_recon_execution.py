from datetime import timedelta

import pytest

from iwm.domain import Instrument, OrderProposal, OrderState, Position, Quote, Side, utcnow
from iwm.execution import LiveAdapter, LiveTradingDisabled, SupervisedAuthorisation
from iwm.paper import PaperEngine
from iwm.reconciliation import (
    Discrepancy,
    InvalidTransition,
    orders_block_new_orders,
    reconcile_positions,
    transition,
)

NOW = utcnow()


def _proposal() -> OrderProposal:
    return OrderProposal(
        proposal_id="p1",
        idempotency_key="k1",
        strategy_id="s1",
        instrument=Instrument(symbol="TEST"),
        side=Side.LONG,
        entry_ref_paise=100_000,
        stop_loss_paise=98_000,
        quantity=100,
        planned_loss_paise=220_000,
        slippage_allowance_paise=500,
        created_at=NOW,
        expires_at=NOW + timedelta(seconds=30),
    )


def _quote(price: int = 100_000) -> Quote:
    return Quote(
        symbol="TEST",
        last_price_paise=price,
        bid_paise=price - 10,
        ask_paise=price + 10,
        bid_qty=10_000,
        ask_qty=10_000,
        atr_paise=2_000,
        provider="paper",
        provider_validated=True,
        ts=utcnow(),
    )


def test_paper_fill_and_stop_exit_pnl() -> None:
    engine = PaperEngine()
    decision, fill = engine.submit(_proposal(), _quote())
    assert decision.approved and fill is not None
    assert len(engine.positions) == 1
    exited = engine.on_mark("TEST", 97_000)  # through stop
    assert len(exited) == 1
    assert engine.positions == {}
    assert engine.realised_pnl_paise < 0


def test_paper_rejected_proposal_no_position() -> None:
    engine = PaperEngine()
    stale = _quote()
    stale.ts = NOW - timedelta(minutes=5)
    decision, fill = engine.submit(_proposal(), stale)
    assert not decision.approved and fill is None
    assert engine.positions == {}


def test_paper_equity_unverified_without_mark() -> None:
    engine = PaperEngine()
    engine.submit(_proposal(), _quote())
    assert engine.equity_paise({}) is None


def _pos(symbol: str = "TEST", qty: int = 100, origin: str = "platform") -> Position:
    return Position(
        position_id=f"id-{symbol}",
        symbol=symbol,
        side=Side.LONG,
        quantity=qty,
        avg_entry_paise=100_000,
        stop_loss_paise=98_000,
        initial_stop_paise=98_000,
        initial_risk_paise=220_000,
        origin=origin,
    )


def test_reconciliation_matched() -> None:
    r = reconcile_positions([_pos()], [_pos()])
    assert r.reconciled and not r.blocks_new_orders


def test_reconciliation_unknown_broker_position_blocks() -> None:
    r = reconcile_positions([], [_pos(origin="unknown")])
    assert r.discrepancies["TEST"] is Discrepancy.BROKER_ONLY
    assert r.blocks_new_orders and r.unknown_exposure


def test_reconciliation_qty_mismatch_and_stale() -> None:
    assert reconcile_positions([_pos()], [_pos(qty=50)]).blocks_new_orders
    assert reconcile_positions([_pos()], [_pos()], broker_data_stale=True).blocks_new_orders


def test_order_state_machine() -> None:
    assert transition(OrderState.PROPOSED, OrderState.GUARDIAN_APPROVED)
    assert transition(OrderState.SUBMITTED, OrderState.UNKNOWN)
    with pytest.raises(InvalidTransition):
        transition(OrderState.FILLED, OrderState.SUBMITTED)
    assert orders_block_new_orders([OrderState.UNKNOWN])
    assert not orders_block_new_orders([OrderState.FILLED])


def test_live_adapter_always_disabled() -> None:
    adapter = LiveAdapter()
    assert adapter.enabled is False
    with pytest.raises(LiveTradingDisabled):
        adapter.submit(_proposal())
    with pytest.raises(LiveTradingDisabled):
        adapter.submit(_proposal(), SupervisedAuthorisation("Ashish", "p1"))
