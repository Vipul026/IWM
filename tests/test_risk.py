import pytest

from iwm.domain import Position, Side
from iwm.risk import (
    RiskError,
    aggregate_risk_paise,
    caps_ok,
    loss_limit_check,
    r_multiple,
    round_entry_to_tick,
    size_position,
    update_trailing_stop,
)

EQUITY = 50_000_000  # ₹5,00,000


def test_sizing_long_worked_example() -> None:
    # Spec §6.2: entry ₹1000, SL ₹980, cost ₹2 => qty 170, planned ₹3,740
    r = size_position(
        equity_paise=EQUITY,
        risk_pct=0.75,
        side=Side.LONG,
        entry_paise=100_000,
        stop_paise=98_000,
        cost_per_unit_paise=200,
    )
    assert r.quantity == 170
    assert r.planned_loss_paise == 374_000
    assert r.risk_amount_paise == 375_000


def test_sizing_short() -> None:
    r = size_position(
        equity_paise=EQUITY,
        risk_pct=0.75,
        side=Side.SHORT,
        entry_paise=100_000,
        stop_paise=102_000,
        cost_per_unit_paise=200,
    )
    assert r.quantity == 170


def test_sizing_lot_rounding_down_never_up() -> None:
    r = size_position(
        equity_paise=EQUITY,
        risk_pct=0.75,
        side=Side.LONG,
        entry_paise=100_000,
        stop_paise=98_000,
        cost_per_unit_paise=200,
        lot_size=50,
    )
    assert r.quantity == 150
    assert r.planned_loss_paise <= r.risk_amount_paise


def test_sizing_zero_qty_when_lot_too_big() -> None:
    r = size_position(
        equity_paise=EQUITY,
        risk_pct=0.75,
        side=Side.LONG,
        entry_paise=100_000,
        stop_paise=98_000,
        cost_per_unit_paise=200,
        lot_size=500,
    )
    assert r.quantity == 0


def test_sizing_rejects_wrong_side_stop() -> None:
    with pytest.raises(RiskError):
        size_position(
            equity_paise=EQUITY,
            risk_pct=0.75,
            side=Side.LONG,
            entry_paise=100_000,
            stop_paise=101_000,
        )
    with pytest.raises(RiskError):
        size_position(
            equity_paise=EQUITY,
            risk_pct=0.75,
            side=Side.SHORT,
            entry_paise=100_000,
            stop_paise=99_000,
        )


def test_tick_rounding_toward_less_risk() -> None:
    assert round_entry_to_tick(100_003, 5, Side.LONG) == 100_000
    assert round_entry_to_tick(100_003, 5, Side.SHORT) == 100_005


def _pos(side: Side = Side.LONG) -> Position:
    return Position(
        position_id="p1",
        symbol="TEST",
        side=side,
        quantity=100,
        avg_entry_paise=100_000,
        stop_loss_paise=98_000 if side is Side.LONG else 102_000,
        initial_stop_paise=98_000 if side is Side.LONG else 102_000,
        initial_risk_paise=220_000,
    )


def test_trailing_breakeven_at_1r_and_never_widens() -> None:
    pos = _pos()
    # +₹2,200 unrealised = +1R -> breakeven + costs
    new = update_trailing_stop(pos, mark_paise=102_200, cost_per_unit_paise=200)
    assert new == 100_200
    pos.stop_loss_paise = new
    # price falls back: stop must not widen
    assert update_trailing_stop(pos, mark_paise=99_000, atr_paise=1_000) == 100_200


def test_trailing_atr_long_and_short() -> None:
    pos = _pos()
    assert update_trailing_stop(pos, mark_paise=110_000, atr_paise=2_000) == 106_000
    short = _pos(Side.SHORT)
    assert update_trailing_stop(short, mark_paise=90_000, atr_paise=2_000) == 94_000


def test_loss_limits_cash_flow_adjusted() -> None:
    # Lost ₹10,000 on ₹5L baseline = 2% -> breach
    c = loss_limit_check(
        equity_paise=EQUITY - 1_000_000, baseline_paise=EQUITY, cash_flows_paise=0, limit_pct=2.0
    )
    assert c.breached
    # Deposit cannot mask loss: equity restored by deposit still breaches
    c2 = loss_limit_check(
        equity_paise=EQUITY, baseline_paise=EQUITY, cash_flows_paise=1_000_000, limit_pct=2.0
    )
    assert c2.breached


def test_aggregate_missing_mark_is_unquantifiable() -> None:
    assert aggregate_risk_paise([_pos()], {}) is None
    assert aggregate_risk_paise([_pos()], {"TEST": 100_000}) == 200_000


def test_caps() -> None:
    assert caps_ok(equity_paise=EQUITY, aggregate_paise=1_500_000, aggregate_cap_pct=3.0)
    assert not caps_ok(equity_paise=EQUITY, aggregate_paise=1_500_001, aggregate_cap_pct=3.0)
    assert not caps_ok(
        equity_paise=EQUITY, aggregate_paise=0, aggregate_cap_pct=3.0, cluster_paise=600_001
    )


def test_r_multiple() -> None:
    assert r_multiple(440_000, 220_000) == 2.0
