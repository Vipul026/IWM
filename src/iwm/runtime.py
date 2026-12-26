"""Durable paper runtime (Phase 7): engine + failure machine + store.

Startup semantics (fail-safe):
- First-ever startup (no prior snapshot): fresh paper account,
  failure state NORMAL, snapshot persisted immediately.
- Restart with prior state: positions/orders/PnL/kill-switch/failure
  state are restored, then the failure machine is forced into
  RECOVERY. New entries stay blocked until an explicit
  Recovery → Reconciliation → Normal pass. The RECOVERY state is
  persisted immediately, so crashing during recovery restarts into
  RECOVERY again, never into NORMAL.
- Corrupt/untrustworthy state: TRADING_HALTED + kill switch engaged,
  entries blocked, and the suspect database is never overwritten.

Every mutating operation (fill, mark exit/trailing update, kill
switch, failure transition, reconciliation) persists one atomic
snapshot before returning.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from iwm.config import Settings
from iwm.domain import OrderProposal, Paise, Quote, SystemState
from iwm.failure import FailureMachine, InvalidTransition
from iwm.guardian import GuardianDecision
from iwm.paper import PaperEngine, PaperFill
from iwm.state_store import (
    PaperFillRecord,
    PaperStateSnapshot,
    PaperStateStore,
    StateStoreCorrupt,
)


class DurablePaperRuntime:
    def __init__(
        self,
        settings: Settings | None = None,
        state_path: Path | str | None = None,
        store: PaperStateStore | None = None,
    ) -> None:
        self.settings = settings or Settings.from_env()
        self.store = store or PaperStateStore(state_path or self.settings.state_path)
        self.engine = PaperEngine(settings=self.settings)
        self.failure_machine = FailureMachine()
        self.restored = False
        self.corrupt = False
        self.corrupt_detail: str | None = None
        self._load()

    # -- startup ---------------------------------------------------------------
    def _load(self) -> None:
        try:
            snapshot = self.store.load()
        except StateStoreCorrupt as exc:
            self.corrupt = True
            self.corrupt_detail = str(exc)
            self.failure_machine.restore(SystemState.TRADING_HALTED, critical=True)
            self.engine.guardian_state.kill_switch_engaged = True
            self.failure_machine.sync_guardian(self.engine.guardian_state)
            return
        if snapshot is None:
            self.persist()  # first-ever startup: durable from the start
            return
        self.restored = True
        self._apply(snapshot)
        # Restart always re-verifies through reconciliation.
        self.failure_machine.enter_restart_recovery()
        self.failure_machine.sync_guardian(self.engine.guardian_state)
        self.persist()

    def _apply(self, snapshot: PaperStateSnapshot) -> None:
        engine = self.engine
        engine.cash_paise = snapshot.cash_paise
        engine.realised_pnl_paise = snapshot.realised_pnl_paise
        engine.positions = {p.position_id: p for p in snapshot.positions}
        engine.fills = [
            PaperFill(
                proposal_id=f.proposal_id,
                symbol=f.symbol,
                side=f.side,
                quantity=f.quantity,
                fill_price_paise=f.fill_price_paise,
                costs_paise=f.costs_paise,
                state=f.state,
                ts=f.ts,
            )
            for f in snapshot.fills
        ]
        engine.guardian_state.kill_switch_engaged = snapshot.kill_switch_engaged
        engine.guardian_state.seen_idempotency = dict(snapshot.seen_idempotency)
        engine.guardian_state.recent_entries = dict(snapshot.recent_entries)
        self.failure_machine.restore(
            snapshot.failure_state,
            critical=snapshot.failure_critical,
            audit=snapshot.failure_audit,
        )
        self.failure_machine.sync_guardian(engine.guardian_state)

    def snapshot(self) -> PaperStateSnapshot:
        engine = self.engine
        return PaperStateSnapshot(
            cash_paise=engine.cash_paise,
            realised_pnl_paise=engine.realised_pnl_paise,
            positions=sorted(engine.positions.values(), key=lambda p: p.position_id),
            fills=[
                PaperFillRecord(
                    proposal_id=f.proposal_id,
                    symbol=f.symbol,
                    side=f.side,
                    quantity=f.quantity,
                    fill_price_paise=f.fill_price_paise,
                    costs_paise=f.costs_paise,
                    state=f.state,
                    ts=f.ts,
                )
                for f in engine.fills
            ],
            kill_switch_engaged=engine.guardian_state.kill_switch_engaged,
            failure_state=self.failure_machine.state,
            failure_critical=self.failure_machine.critical,
            failure_audit=list(self.failure_machine.audit),
            seen_idempotency=dict(engine.guardian_state.seen_idempotency),
            recent_entries=dict(engine.guardian_state.recent_entries),
        )

    def persist(self) -> None:
        """Persist one atomic snapshot; never overwrite a corrupt DB."""
        if self.corrupt:
            return
        self.failure_machine.sync_guardian(self.engine.guardian_state)
        self.store.save(self.snapshot())

    # -- gates / reconciliation --------------------------------------------------
    @property
    def requires_reconciliation(self) -> bool:
        return self.failure_machine.state in (
            SystemState.RECOVERY,
            SystemState.RECONCILIATION,
        )

    @property
    def entries_allowed(self) -> bool:
        return (
            not self.corrupt
            and self.failure_machine.entries_allowed
            and not self.engine.guardian_state.kill_switch_engaged
        )

    def reconcile(
        self, *, reconciled: bool, actor: str = "operator", reason: str = ""
    ) -> dict[str, Any]:
        """Recovery → Reconciliation → Normal (pass) / Halted (fail).

        Internal consistency is verified too: unknown/manual-origin
        positions can never reconcile clean, whatever the caller says.
        Corrupt state can never reconcile — restore from backup.
        """
        if self.corrupt:
            raise InvalidTransition(
                "corrupt paper state cannot reconcile; restore from backup first"
            )
        machine = self.failure_machine
        if machine.state is SystemState.RECOVERY:
            machine.begin_reconciliation(reason=reason or "verifying restored paper state")
            self.persist()
        if machine.state is not SystemState.RECONCILIATION:
            raise InvalidTransition(f"reconciliation is not pending (state={machine.state.value})")
        unknown = [p.symbol for p in self.engine.positions.values() if p.origin != "platform"]
        effective = reconciled and not unknown
        detail = reason or ("reconciled" if effective else "reconciliation failed")
        if unknown:
            detail = f"unknown/manual-origin positions block reconciliation: {unknown}"
        # complete_reconciliation records actor=system; audit actor is
        # preserved via reason prefix for operator-attested passes.
        machine.complete_reconciliation(reconciled=effective, reason=f"[{actor}] {detail}")
        self.persist()
        return {
            "reconciled": effective,
            "failure_state": machine.state.value,
            "entries_allowed": self.entries_allowed,
            "detail": detail,
        }

    # -- mutations (persist before returning) ------------------------------------
    def submit(
        self, proposal: OrderProposal, quote: Quote
    ) -> tuple[GuardianDecision, PaperFill | None]:
        decision, fill = self.engine.submit(proposal, quote)
        if fill is not None:
            self.persist()
        return decision, fill

    def on_mark(self, symbol: str, mark_paise: Paise, atr_paise: Paise | None = None) -> list[str]:
        before = {pid: p.stop_loss_paise for pid, p in self.engine.positions.items()}
        exited = self.engine.on_mark(symbol, mark_paise, atr_paise=atr_paise)
        changed = bool(exited) or any(
            self.engine.positions[pid].stop_loss_paise != stop
            for pid, stop in before.items()
            if pid in self.engine.positions
        )
        if changed:
            self.persist()
        return exited

    def engage_kill_switch(self) -> None:
        self.engine.guardian_state.engage_stop()
        self.persist()

    def disengage_kill_switch(self, *, reconciled: bool) -> bool:
        """Disengaging requires reconciliation and a NORMAL failure state."""
        if self.corrupt or self.failure_machine.state is not SystemState.NORMAL:
            return False
        ok = self.engine.guardian_state.disengage_stop(reconciled=reconciled)
        if ok:
            self.persist()
        return ok

    def transition_failure(self, to_state: SystemState, *, reason: str) -> None:
        self.failure_machine.transition(to_state, reason=reason)
        self.persist()

    # -- reporting -----------------------------------------------------------------
    def portfolio(self, marks: dict[str, Paise] | None = None) -> dict[str, Any]:
        marks = marks or {}
        engine = self.engine
        positions: list[dict[str, Any]] = []
        unrealised_total: Paise | None = 0
        for pos in sorted(engine.positions.values(), key=lambda p: p.position_id):
            mark = marks.get(pos.symbol)
            unrealised = pos.unrealised_pnl_paise(mark) if mark is not None else None
            if unrealised is None:
                unrealised_total = None
            elif unrealised_total is not None:
                unrealised_total += unrealised
            positions.append(
                {
                    **pos.model_dump(mode="json"),
                    "mark_paise": mark,
                    "unrealised_pnl_paise": unrealised,
                    "risk_to_stop_paise": (
                        pos.risk_to_stop_paise(mark) if mark is not None else None
                    ),
                }
            )
        equity = engine.equity_paise(marks) if marks else None
        if not engine.positions:
            equity = engine.cash_paise + engine.realised_pnl_paise
            unrealised_total = 0
        return {
            "mode": "paper",
            "live_enabled": False,
            "cash_paise": engine.cash_paise,
            "realised_pnl_paise": engine.realised_pnl_paise,
            "unrealised_pnl_paise": unrealised_total,
            "total_pnl_paise": (
                engine.realised_pnl_paise + unrealised_total
                if unrealised_total is not None
                else None
            ),
            "equity_paise": equity,
            "open_positions": len(positions),
            "positions": positions,
            "orders": [
                PaperFillRecord(
                    proposal_id=f.proposal_id,
                    symbol=f.symbol,
                    side=f.side,
                    quantity=f.quantity,
                    fill_price_paise=f.fill_price_paise,
                    costs_paise=f.costs_paise,
                    state=f.state,
                    ts=f.ts,
                ).model_dump(mode="json")
                for f in engine.fills
            ],
            "kill_switch_engaged": engine.guardian_state.kill_switch_engaged,
            "failure_state": self.failure_machine.state.value,
            "requires_reconciliation": self.requires_reconciliation,
            "entries_allowed": self.entries_allowed,
            "durable_state": {
                **self.store.status(),
                "restored_on_startup": self.restored,
                "corrupt": self.corrupt,
                "corrupt_detail": self.corrupt_detail,
            },
        }
