from datetime import timedelta

from iwm.domain import Instrument, OrderProposal, Quote, Side, SystemState, utcnow
from iwm.guardian import (
    Guardian,
    GuardianState,
    LiquidationNotAuthorised,
    PortfolioState,
    request_cancel,
    request_liquidation,
)

NOW = utcnow()


def proposal(**over: object) -> OrderProposal:
    base: dict[str, object] = dict(
        proposal_id="p1",
        idempotency_key="k1",
        strategy_id="s1",
        instrument=Instrument(symbol="TEST", sector="IT"),
        side=Side.LONG,
        entry_ref_paise=100_000,
        stop_loss_paise=98_000,
        quantity=100,
        planned_loss_paise=220_000,
        slippage_allowance_paise=500,
        created_at=NOW,
        expires_at=NOW + timedelta(seconds=30),
    )
    base.update(over)
    return OrderProposal(**base)  # type: ignore[arg-type]


def quote(**over: object) -> Quote:
    base: dict[str, object] = dict(
        symbol="TEST",
        last_price_paise=100_000,
        bid_paise=99_990,
        ask_paise=100_010,
        bid_qty=10_000,
        ask_qty=10_000,
        atr_paise=2_000,
        provider="paper",
        provider_validated=True,
        ts=NOW,
    )
    base.update(over)
    return Quote(**base)  # type: ignore[arg-type]


def portfolio(**over: object) -> PortfolioState:
    base: dict[str, object] = dict(
        equity_paise=50_000_000,
        aggregate_risk_paise=0,
        cluster_risk_paise=0,
    )
    base.update(over)
    return PortfolioState(**base)  # type: ignore[arg-type]


def validate(
    p: OrderProposal | None = None,
    q: Quote | None = None,
    pf: PortfolioState | None = None,
    st: GuardianState | None = None,
):  # type: ignore[no-untyped-def]
    return Guardian().validate(
        p if p is not None else proposal(),
        q if q is not None else quote(),
        pf if pf is not None else portfolio(),
        st if st is not None else GuardianState(),
        now=NOW,
    )


def test_approves_clean_proposal() -> None:
    d = validate()
    assert d.approved, d.reasons


def test_rejects_stale_feed() -> None:
    d = validate(q=quote(ts=NOW - timedelta(seconds=10)))
    assert not d.approved and "STALE_OR_UNVALIDATED_FEED" in d.reasons


def test_rejects_unvalidated_provider() -> None:
    d = validate(q=quote(provider_validated=False))
    assert not d.approved


def test_rejects_price_deviation() -> None:
    d = validate(q=quote(last_price_paise=101_000, bid_paise=100_990, ask_paise=101_010))
    assert not d.approved and "PRICE_DEVIATION_EXCEEDED" in d.reasons


def test_rejects_expired_proposal() -> None:
    d = validate(p=proposal(expires_at=NOW - timedelta(seconds=1)))
    assert not d.approved and "PROPOSAL_EXPIRED" in d.reasons


def test_rejects_duplicate_idempotency() -> None:
    st = GuardianState()
    p = proposal()
    Guardian().record_submission(p, st)
    d = Guardian().validate(p, quote(), portfolio(), st, now=NOW + timedelta(seconds=5))
    assert not d.approved and "DUPLICATE_ORDER" in d.reasons


def test_rejects_unknown_exposure() -> None:
    d = validate(pf=portfolio(unknown_exposure=True, reconciled=False))
    assert not d.approved and "UNKNOWN_EXPOSURE_UNRECONCILED" in d.reasons


def test_rejects_when_halted_or_kill_switch() -> None:
    assert not validate(st=GuardianState(system_state=SystemState.TRADING_HALTED)).approved
    assert not validate(st=GuardianState(system_state=SystemState.DEGRADED)).approved
    st = GuardianState()
    st.engage_stop()
    assert not validate(st=st).approved
    # Stop does not liquidate/cancel by itself; disengage needs reconciliation
    assert st.disengage_stop(reconciled=False) is False
    assert st.disengage_stop(reconciled=True) is True


def test_rejects_missing_inputs() -> None:
    g = Guardian()
    for args in [
        (None, quote(), portfolio(), GuardianState()),
        (proposal(), None, portfolio(), GuardianState()),
        (proposal(), quote(), None, GuardianState()),
        (proposal(), quote(), portfolio(), None),
    ]:
        d = g.validate(*args, now=NOW)  # type: ignore[arg-type]
        assert not d.approved
        assert any(r.startswith("INPUT_MISSING_OR_UNCERTAIN") for r in d.reasons)


def test_rejects_missing_price_and_stop() -> None:
    assert not validate(q=quote(last_price_paise=None)).approved
    d = validate(p=proposal(stop_loss_paise=None))
    assert not d.approved and "MISSING_OR_INVALID_STOP" in d.reasons


def test_rejects_wide_spread_and_thin_depth() -> None:
    d = validate(q=quote(bid_paise=99_000, ask_paise=101_000))
    assert not d.approved
    d2 = validate(q=quote(ask_qty=10))
    assert not d2.approved and "INSUFFICIENT_VISIBLE_DEPTH" in d2.reasons


def test_rejects_daily_breach_and_aggregate_cap() -> None:
    assert not validate(pf=portfolio(daily_breached=True)).approved
    assert not validate(pf=portfolio(aggregate_risk_paise=1_400_000)).approved


def test_cancel_is_request_not_assumed() -> None:
    assert request_cancel(["o1"]) == {"o1": "CANCEL_REQUESTED"}


def test_liquidation_requires_separate_authorisation() -> None:
    try:
        request_liquidation([], separately_authorised=False)
        raise AssertionError("should have raised")
    except LiquidationNotAuthorised:
        pass
    assert request_liquidation([], separately_authorised=True, authoriser="Ashish") == []
