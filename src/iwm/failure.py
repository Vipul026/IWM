"""Failure state machine (spec §10.1, V2 §20.1).

Normal → Degraded → Trading Halted → Recovery → Reconciliation → Normal.

No impaired state returns directly to Normal: recovery always passes
through Reconciliation, and Reconciliation → Normal requires an
explicit reconciled=True attestation. Escalation to Trading Halted is
allowed from any impaired state. Every transition is audited with
reason and timestamp. Fail closed: entries are allowed only in Normal
(the Guardian independently enforces the same rule).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from iwm.domain import SystemState, utcnow
from iwm.guardian import GuardianState

_ALLOWED: dict[SystemState, frozenset[SystemState]] = {
    SystemState.NORMAL: frozenset({SystemState.DEGRADED, SystemState.TRADING_HALTED}),
    SystemState.DEGRADED: frozenset({SystemState.TRADING_HALTED, SystemState.RECOVERY}),
    SystemState.TRADING_HALTED: frozenset({SystemState.RECOVERY}),
    SystemState.RECOVERY: frozenset({SystemState.RECONCILIATION, SystemState.TRADING_HALTED}),
    SystemState.RECONCILIATION: frozenset({SystemState.NORMAL, SystemState.TRADING_HALTED}),
}


class InvalidTransition(RuntimeError):
    pass


class TransitionRecord(BaseModel):
    from_state: SystemState
    to_state: SystemState
    reason: str
    actor: str
    ts: datetime = Field(default_factory=utcnow)


class FailureMachine:
    def __init__(self) -> None:
        self.state = SystemState.NORMAL
        self.critical = False  # impairment touches feed/Guardian/DB/reconciliation
        self.audit: list[TransitionRecord] = []

    @property
    def entries_allowed(self) -> bool:
        return self.state is SystemState.NORMAL

    @property
    def degraded_banner(self) -> bool:
        return self.state is SystemState.DEGRADED

    def transition(
        self,
        to_state: SystemState,
        *,
        reason: str,
        actor: str = "system",
        reconciled: bool = False,
        critical: bool = False,
    ) -> TransitionRecord:
        if to_state not in _ALLOWED[self.state]:
            raise InvalidTransition(f"{self.state.value} -> {to_state.value} is not permitted")
        if to_state is SystemState.NORMAL and not reconciled:
            raise InvalidTransition(
                "return to Normal requires reconciliation pass (reconciled=True)"
            )
        record = TransitionRecord(
            from_state=self.state, to_state=to_state, reason=reason, actor=actor
        )
        self.state = to_state
        self.critical = critical if to_state is SystemState.DEGRADED else self.critical
        if to_state is SystemState.NORMAL:
            self.critical = False
        self.audit.append(record)
        return record

    # --- named triggers (spec §10.1/§10.2) ---
    def report_provider_down(self, *, critical: bool, reason: str = "provider down") -> None:
        """Backup provider validated = Degraded; feed integrity loss = Halted."""
        if self.state is SystemState.NORMAL:
            if critical:
                self.transition(SystemState.TRADING_HALTED, reason=reason)
            else:
                self.transition(SystemState.DEGRADED, reason=reason, critical=False)
        elif self.state is SystemState.DEGRADED and critical:
            self.transition(SystemState.TRADING_HALTED, reason=reason)

    def report_stale_feed(self, reason: str = "stale feed") -> None:
        if self.state in (SystemState.NORMAL, SystemState.DEGRADED):
            self.transition(SystemState.TRADING_HALTED, reason=reason)

    def report_unknown_exposure(self, reason: str = "unknown exposure") -> None:
        if self.state in (SystemState.NORMAL, SystemState.DEGRADED):
            self.transition(SystemState.TRADING_HALTED, reason=reason)

    def begin_recovery(self, reason: str = "components restarting") -> None:
        self.transition(SystemState.RECOVERY, reason=reason)

    def begin_reconciliation(self, reason: str = "verifying state") -> None:
        self.transition(SystemState.RECONCILIATION, reason=reason)

    def complete_reconciliation(self, *, reconciled: bool, reason: str = "") -> None:
        if reconciled:
            self.transition(SystemState.NORMAL, reason=reason or "reconciled", reconciled=True)
        else:
            self.transition(SystemState.TRADING_HALTED, reason=reason or "reconciliation failed")

    def restore(
        self,
        state: SystemState,
        *,
        critical: bool = False,
        audit: list[TransitionRecord] | None = None,
    ) -> None:
        """Restore persisted state verbatim (durable restart path)."""
        self.state = state
        self.critical = critical
        self.audit = list(audit or [])

    def enter_restart_recovery(self, reason: str = "process restart") -> TransitionRecord:
        """Any restart with prior state enters Recovery (fail-safe).

        Bypasses the normal transition table deliberately: even a
        previously-Normal system must re-verify persisted positions
        through Reconciliation before new entries are allowed.
        """
        record = TransitionRecord(
            from_state=self.state,
            to_state=SystemState.RECOVERY,
            reason=f"restart: {reason}; reconciliation required before entries",
            actor="system",
        )
        self.state = SystemState.RECOVERY
        self.audit.append(record)
        return record

    def sync_guardian(self, guardian_state: GuardianState) -> None:
        """Mirror failure state into Guardian flags (halt blocks proposals)."""
        guardian_state.system_state = self.state
