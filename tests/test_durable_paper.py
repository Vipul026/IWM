"""Phase 7 durable paper state: restart recovery, reconciliation gate,
corruption fail-closed, atomic snapshot, API portfolio/ops endpoints."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import iwm.api as api
from iwm.config import Settings
from iwm.domain import Instrument, OrderProposal, Position, Quote, Side, SystemState, utcnow
from iwm.failure import InvalidTransition
from iwm.runtime import DurablePaperRuntime
from iwm.session import SessionManager
from iwm.state_store import PaperStateSnapshot, PaperStateStore, StateStoreCorrupt

MON_1000_IST = datetime(2026, 12, 28, 4, 30, tzinfo=UTC)


def _proposal(symbol: str = "TEST", key: str = "k1") -> OrderProposal:
    now = utcnow()
    return OrderProposal(
        proposal_id=f"p-{key}",
        idempotency_key=key,
        strategy_id="s1",
        instrument=Instrument(symbol=symbol),
        side=Side.LONG,
        entry_ref_paise=100_000,
        stop_loss_paise=98_000,
        quantity=100,
        planned_loss_paise=220_000,
        slippage_allowance_paise=500,
        created_at=now,
        expires_at=now + timedelta(seconds=30),
    )


def _quote(symbol: str = "TEST") -> Quote:
    return Quote(
        symbol=symbol,
        last_price_paise=100_000,
        bid_paise=99_990,
        ask_paise=100_010,
        bid_qty=10_000,
        ask_qty=10_000,
        atr_paise=2_000,
        provider="paper",
        provider_validated=True,
        ts=utcnow(),
    )


def _runtime(tmp_path: Path) -> DurablePaperRuntime:
    return DurablePaperRuntime(settings=Settings(), state_path=tmp_path / "state.db")


def test_fresh_start_normal_then_restart_recovers_and_gates(tmp_path: Path) -> None:
    first = _runtime(tmp_path)
    assert not first.restored and not first.corrupt
    assert first.failure_machine.state is SystemState.NORMAL
    assert first.entries_allowed

    decision, fill = first.submit(_proposal(), _quote())
    assert decision.approved and fill is not None
    first.engage_kill_switch()
    assert (tmp_path / "state.db").exists()

    # Restart: everything restored, but RECOVERY blocks entries.
    second = _runtime(tmp_path)
    assert second.restored and not second.corrupt
    assert second.failure_machine.state is SystemState.RECOVERY
    assert second.requires_reconciliation and not second.entries_allowed
    portfolio = second.portfolio({"TEST": 101_000})
    assert portfolio["open_positions"] == 1
    assert portfolio["positions"][0]["symbol"] == "TEST"
    assert portfolio["unrealised_pnl_paise"] == 99_000
    assert len(portfolio["orders"]) == 1
    assert portfolio["kill_switch_engaged"] is True
    assert portfolio["durable_state"]["schema_version"] == 1

    # Guardian independently blocks while in RECOVERY.
    decision, fill = second.submit(_proposal(key="k2"), _quote())
    assert not decision.approved and fill is None

    # Reconciliation pass -> NORMAL, but kill switch still blocks.
    result = second.reconcile(reconciled=True, actor="test", reason="verified")
    assert result["reconciled"] is True
    assert second.failure_machine.state is SystemState.NORMAL
    assert not second.entries_allowed  # kill switch
    assert second.disengage_kill_switch(reconciled=False) is False
    assert second.disengage_kill_switch(reconciled=True) is True
    assert second.entries_allowed

    # Third restart: kill-switch-off persisted, recovery required again.
    third = _runtime(tmp_path)
    assert third.failure_machine.state is SystemState.RECOVERY
    assert third.engine.guardian_state.kill_switch_engaged is False
    assert len(third.engine.positions) == 1
    audit_states = [r.to_state for r in third.failure_machine.audit]
    assert SystemState.RECOVERY in audit_states
    assert SystemState.NORMAL in audit_states


def test_failed_reconciliation_halts_and_unknown_origin_never_passes(
    tmp_path: Path,
) -> None:
    first = _runtime(tmp_path)
    first.submit(_proposal(), _quote())
    second = _runtime(tmp_path)
    result = second.reconcile(reconciled=False, reason="mismatch")
    assert result["reconciled"] is False
    assert second.failure_machine.state is SystemState.TRADING_HALTED
    assert not second.entries_allowed
    with pytest.raises(InvalidTransition):
        second.reconcile(reconciled=True)  # not pending anymore

    # Unknown-origin position: caller attestation cannot override.
    store = PaperStateStore(tmp_path / "unknown.db")
    store.save(
        PaperStateSnapshot(
            cash_paise=50_000_000,
            positions=[
                Position(
                    position_id="x1",
                    symbol="MYSTERY",
                    side=Side.LONG,
                    quantity=10,
                    avg_entry_paise=100_000,
                    stop_loss_paise=98_000,
                    initial_stop_paise=98_000,
                    initial_risk_paise=20_000,
                    origin="unknown",
                )
            ],
        )
    )
    runtime = DurablePaperRuntime(settings=Settings(), store=store)
    assert runtime.failure_machine.state is SystemState.RECOVERY
    result = runtime.reconcile(reconciled=True, actor="test")
    assert result["reconciled"] is False
    assert runtime.failure_machine.state is SystemState.TRADING_HALTED


def test_mark_exit_pnl_persists_across_restart(tmp_path: Path) -> None:
    first = _runtime(tmp_path)
    first.submit(_proposal(), _quote())
    exited = first.on_mark("TEST", 97_000)  # through stop
    assert len(exited) == 1 and first.engine.realised_pnl_paise < 0
    realised = first.engine.realised_pnl_paise

    second = _runtime(tmp_path)
    assert second.engine.positions == {}
    assert second.engine.realised_pnl_paise == realised
    assert second.portfolio()["total_pnl_paise"] == realised


def test_corrupt_state_fails_closed_and_is_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "state.db"
    path.write_bytes(b"this is not sqlite at all")
    before = path.read_bytes()
    runtime = DurablePaperRuntime(settings=Settings(), state_path=path)
    assert runtime.corrupt and runtime.corrupt_detail
    assert runtime.failure_machine.state is SystemState.TRADING_HALTED
    assert runtime.engine.guardian_state.kill_switch_engaged is True
    assert not runtime.entries_allowed
    assert runtime.portfolio()["durable_state"]["corrupt"] is True
    with pytest.raises(InvalidTransition, match="corrupt"):
        runtime.reconcile(reconciled=True)
    runtime.persist()  # must be a no-op on corrupt state
    runtime.engage_kill_switch()
    assert path.read_bytes() == before


def test_tampered_row_and_newer_schema_fail_closed(tmp_path: Path) -> None:
    first = _runtime(tmp_path)
    first.submit(_proposal(), _quote())
    conn = sqlite3.connect(str(tmp_path / "state.db"))
    conn.execute("UPDATE paper_state SET realised_pnl_paise = 999999999 WHERE id=1")
    conn.commit()
    conn.close()
    with pytest.raises(StateStoreCorrupt, match="checksum"):
        PaperStateStore(tmp_path / "state.db").load()
    assert _runtime(tmp_path).corrupt

    newer = tmp_path / "newer.db"
    PaperStateStore(newer).save(PaperStateSnapshot(cash_paise=1))
    conn = sqlite3.connect(str(newer))
    conn.execute("UPDATE meta SET value='99' WHERE key='schema_version'")
    conn.commit()
    conn.close()
    with pytest.raises(StateStoreCorrupt, match="newer"):
        PaperStateStore(newer).load()


def test_failed_save_is_atomic_old_snapshot_intact(tmp_path: Path) -> None:
    store = PaperStateStore(tmp_path / "state.db")
    good = PaperStateSnapshot(cash_paise=123)
    store.save(good)
    duplicate = Position(
        position_id="dup",
        symbol="TEST",
        side=Side.LONG,
        quantity=1,
        avg_entry_paise=100,
        stop_loss_paise=90,
        initial_stop_paise=90,
        initial_risk_paise=10,
    )
    bad = PaperStateSnapshot(cash_paise=456, positions=[duplicate, duplicate])
    with pytest.raises(StateStoreCorrupt):
        store.save(bad)
    loaded = store.load()
    assert loaded is not None and loaded.cash_paise == 123 and loaded.positions == []


def test_state_path_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("IWM_STATE_PATH", str(tmp_path / "custom.db"))
    assert Settings.from_env().state_path == str(tmp_path / "custom.db")
    monkeypatch.delenv("IWM_STATE_PATH")
    assert Settings.from_env().state_path == "data/paper-state.db"


def test_api_portfolio_reconcile_and_kill_switch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Seed a prior session, then "restart" into RECOVERY.
    seeded = _runtime(tmp_path)
    seeded.submit(_proposal(), _quote())
    restarted = _runtime(tmp_path)
    monkeypatch.setattr(api, "runtime", restarted)
    monkeypatch.setattr(api, "engine", restarted.engine)
    monkeypatch.setattr(api, "failure_machine", restarted.failure_machine)
    monkeypatch.setattr(
        api,
        "session_manager",
        SessionManager(holidays=set(), clock=lambda: MON_1000_IST),
    )
    client = TestClient(api.app)

    portfolio = client.get("/paper/portfolio").json()
    assert portfolio["open_positions"] == 1
    assert portfolio["requires_reconciliation"] is True
    assert portfolio["unrealised_pnl_paise"] is None  # no mark = unknown, not zero
    marked = client.post("/paper/portfolio/marks", json={"marks_paise": {"TEST": 102_000}}).json()
    assert marked["unrealised_pnl_paise"] == 199_000
    assert marked["equity_paise"] is not None

    proposal = {
        "symbol": "TEST",  # same symbol: mark known for existing position
        "side": "LONG",
        "entry_paise": 100_000,
        "stop_loss_paise": 98_000,
        "last_price_paise": 100_000,
        "bid_paise": 99_990,
        "ask_paise": 100_010,
        "atr_paise": 2_000,
    }
    rejected = client.post("/paper/proposals", json=proposal).json()
    assert rejected["decision"] == "REJECT"
    assert any("FAILURE_STATE_RECOVERY" in r for r in rejected["reasons"])

    health = client.get("/system/health").json()
    assert health["requires_reconciliation"] is True
    assert health["durable_state"]["corrupt"] is False

    reconciled = client.post("/system/reconcile", json={"reconciled": True, "actor": "test"}).json()
    assert reconciled["reconciled"] is True
    assert reconciled["failure_state"] == "NORMAL"
    # Reconciling again is a conflict, not a silent no-op.
    assert client.post("/system/reconcile", json={"reconciled": True}).status_code == 409

    approved = client.post("/paper/proposals", json=proposal).json()
    assert approved["decision"] == "APPROVE", approved
    assert client.get("/paper/portfolio").json()["open_positions"] == 2

    engaged = client.post("/system/kill-switch", json={"engaged": True}).json()
    assert engaged["kill_switch_engaged"] is True
    blocked = client.post("/paper/proposals", json={**proposal, "symbol": "TESTAPI3"}).json()
    assert blocked["decision"] == "REJECT"
    assert "KILL_SWITCH_ENGAGED" in blocked["reasons"]
    assert (
        client.post("/system/kill-switch", json={"engaged": False, "reconciled": False}).status_code
        == 409
    )
    released = client.post(
        "/system/kill-switch", json={"engaged": False, "reconciled": True}
    ).json()
    assert released["kill_switch_engaged"] is False
