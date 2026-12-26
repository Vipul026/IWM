"""Execution Risk Guardian (spec §7): independent, fail-closed veto.

Uncertainty is never approval. Any missing/uncertain input rejects.
Stop, Cancel and Liquidate are three separate actions (§7.7); the kill
switch (Stop) never cancels or liquidates by itself.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime

from iwm.config import Settings
from iwm.domain import OrderProposal, Paise, Position, Quote, Side, SystemState, utcnow


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    measured: str
    threshold: str


@dataclass(frozen=True)
class GuardianDecision:
    proposal_id: str
    approved: bool
    checks: tuple[CheckResult, ...]
    reasons: tuple[str, ...]
    validated_at: datetime
    guardian_version: str
    decision_hash: str

    @property
    def decision(self) -> str:
        return "APPROVE" if self.approved else "REJECT"


@dataclass
class PortfolioState:
    equity_paise: Paise | None
    positions: list[Position] = field(default_factory=list)
    marks: dict[str, Paise] = field(default_factory=dict)
    daily_breached: bool = False
    weekly_breached: bool = False
    unknown_exposure: bool = False
    reconciled: bool = True
    aggregate_risk_paise: Paise | None = None
    cluster_risk_paise: Paise | None = None


@dataclass
class GuardianState:
    system_state: SystemState = SystemState.NORMAL
    kill_switch_engaged: bool = False
    session_open: bool | None = True
    seen_idempotency: dict[str, str] = field(default_factory=dict)  # key -> fingerprint
    recent_entries: dict[str, datetime] = field(default_factory=dict)  # strat|symbol -> ts

    # --- Stop / Cancel / Liquidate separation (§7.7) ---
    def engage_stop(self) -> None:
        """Kill switch: block new orders only. No cancel, no liquidate."""
        self.kill_switch_engaged = True

    def disengage_stop(self, *, reconciled: bool) -> bool:
        if not reconciled:
            return False
        self.kill_switch_engaged = False
        return True


def request_cancel(order_ids: list[str]) -> dict[str, str]:
    """Cancel is a request; broker-side status must be verified per order.
    Returns CANCEL_REQUESTED, never an assumed CANCELLED."""
    return {oid: "CANCEL_REQUESTED" for oid in order_ids}


class LiquidationNotAuthorised(RuntimeError):
    pass


def request_liquidation(
    positions: list[Position], *, separately_authorised: bool, authoriser: str | None = None
) -> list[str]:
    """Liquidate only via separately authorised emergency procedure."""
    if not separately_authorised or not authoriser:
        raise LiquidationNotAuthorised("liquidation requires separate explicit authorisation")
    return [p.position_id for p in positions]


class Guardian:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()

    def validate(
        self,
        proposal: OrderProposal | None,
        quote: Quote | None,
        portfolio: PortfolioState | None,
        state: GuardianState | None,
        *,
        now: datetime | None = None,
    ) -> GuardianDecision:
        now = now or utcnow()
        checks: list[CheckResult] = []
        reasons: list[str] = []

        def check(name: str, passed: bool, measured: str, threshold: str, reason: str) -> None:
            checks.append(CheckResult(name, passed, measured, threshold))
            if not passed:
                reasons.append(reason)

        # Missing inputs: reject, never default-allow (§7.5)
        if proposal is None or quote is None or portfolio is None or state is None:
            missing = [
                n
                for n, v in [
                    ("proposal", proposal),
                    ("quote", quote),
                    ("portfolio", portfolio),
                    ("guardian_state", state),
                ]
                if v is None
            ]
            check(
                "inputs_present",
                False,
                ",".join(missing),
                "all present",
                f"INPUT_MISSING_OR_UNCERTAIN:{','.join(missing)}",
            )
            return self._decision(proposal, checks, reasons, now)

        s = self.settings
        intraday = proposal.style == "intraday"

        # 1 Session
        check(
            "session",
            state.session_open is True,
            str(state.session_open),
            "open",
            "SESSION_CLOSED_OR_UNEXPECTED",
        )
        # 11 System state / 12 kill switch
        check(
            "system_state",
            state.system_state is SystemState.NORMAL,
            state.system_state.value,
            "NORMAL",
            f"SYSTEM_STATE_{state.system_state.value}",
        )
        check(
            "kill_switch",
            not state.kill_switch_engaged,
            str(state.kill_switch_engaged),
            "not engaged",
            "KILL_SWITCH_ENGAGED",
        )
        # 2 Feed integrity
        max_age = 2.0 if intraday else 15.0
        age = quote.age_seconds(now)
        check(
            "feed_age",
            quote.provider_validated and age <= max_age,
            f"{age:.2f}s validated={quote.provider_validated}",
            f"<={max_age}s validated",
            "STALE_OR_UNVALIDATED_FEED",
        )
        # Price presence
        price = quote.last_price_paise
        check(
            "price_present",
            price is not None and price > 0,
            str(price),
            ">0",
            "INPUT_MISSING_OR_UNCERTAIN:price",
        )
        if price is not None and price > 0:
            # 3 Price deviation
            if intraday:
                bounds = [price * 0.0025]
                if quote.atr_paise:
                    bounds.append(quote.atr_paise * 0.25)
                max_dev = min(bounds)
            else:
                max_dev = price * 0.005
            deviation = abs(price - proposal.entry_ref_paise)
            check(
                "price_deviation",
                deviation <= max_dev,
                f"{deviation} paise",
                f"<={max_dev:.0f} paise",
                "PRICE_DEVIATION_EXCEEDED",
            )
            # 4 Slippage bound (half-spread estimate)
            spread = quote.spread_paise
            if spread is None or proposal.slippage_allowance_paise is None:
                check(
                    "slippage",
                    False,
                    f"spread={spread} allowance={proposal.slippage_allowance_paise}",
                    "both present",
                    "INPUT_MISSING_OR_UNCERTAIN:slippage",
                )
            else:
                est = spread // 2
                check(
                    "slippage",
                    est <= proposal.slippage_allowance_paise,
                    f"{est} paise",
                    f"<={proposal.slippage_allowance_paise} paise",
                    "SLIPPAGE_BOUND_EXCEEDED",
                )
            # 5 Liquidity: spread % and visible depth, circuit lock
            is_option = proposal.instrument.segment in {"OPT", "OPTIONS"}
            max_spread_pct = 2.0 if is_option else 0.2
            if spread is None:
                check(
                    "liquidity_spread",
                    False,
                    "missing",
                    "present",
                    "INPUT_MISSING_OR_UNCERTAIN:spread",
                )
            else:
                spread_pct = spread / price * 100
                check(
                    "liquidity_spread",
                    spread_pct <= max_spread_pct,
                    f"{spread_pct:.3f}%",
                    f"<={max_spread_pct}%",
                    "SPREAD_TOO_WIDE",
                )
            depth = quote.ask_qty if proposal.side is Side.LONG else quote.bid_qty
            check(
                "liquidity_depth",
                depth is not None and depth >= proposal.quantity,
                str(depth),
                f">={proposal.quantity}",
                "INSUFFICIENT_VISIBLE_DEPTH",
            )
            check(
                "circuit_lock",
                quote.circuit_locked_against is not proposal.side,
                str(quote.circuit_locked_against),
                "not locked against trade",
                "CIRCUIT_LOCKED",
            )
        # 6 Proposal expiry
        check(
            "proposal_expiry",
            now <= proposal.expires_at,
            now.isoformat(),
            f"<={proposal.expires_at.isoformat()}",
            "PROPOSAL_EXPIRED",
        )
        # 7 Sizing integrity: SL present, correct side, planned loss within R
        sl = proposal.stop_loss_paise
        sl_ok = (
            sl is not None
            and proposal.quantity > 0
            and (
                (proposal.side is Side.LONG and sl < proposal.entry_ref_paise)
                or (proposal.side is Side.SHORT and sl > proposal.entry_ref_paise)
            )
        )
        check("stop_loss", sl_ok, str(sl), "present, correct side", "MISSING_OR_INVALID_STOP")
        if portfolio.equity_paise is None or proposal.planned_loss_paise is None:
            check(
                "planned_loss",
                False,
                f"equity={portfolio.equity_paise} planned={proposal.planned_loss_paise}",
                "both present",
                "INPUT_MISSING_OR_UNCERTAIN:planned_loss",
            )
        else:
            r_amount = portfolio.equity_paise * s.risk_per_trade_pct / 100
            check(
                "planned_loss",
                proposal.planned_loss_paise <= r_amount,
                f"{proposal.planned_loss_paise} paise",
                f"<={r_amount:.0f} paise",
                "PLANNED_LOSS_EXCEEDS_R",
            )
        # 8 Portfolio limits
        count = len({p.strategy_position_id or p.position_id for p in portfolio.positions})
        check(
            "position_count",
            count < s.max_open_positions,
            str(count),
            f"<{s.max_open_positions}",
            "MAX_POSITIONS_REACHED",
        )
        check(
            "daily_limit",
            not portfolio.daily_breached,
            str(portfolio.daily_breached),
            "not breached",
            "DAILY_LOSS_LIMIT_BREACHED",
        )
        check(
            "weekly_limit",
            not portfolio.weekly_breached,
            str(portfolio.weekly_breached),
            "not breached",
            "WEEKLY_LOSS_LIMIT_BREACHED",
        )
        if portfolio.equity_paise is not None and proposal.planned_loss_paise is not None:
            agg = portfolio.aggregate_risk_paise
            if agg is None:
                check(
                    "aggregate_risk",
                    False,
                    "missing",
                    "present",
                    "INPUT_MISSING_OR_UNCERTAIN:aggregate_risk",
                )
            else:
                cap = portfolio.equity_paise * s.aggregate_risk_cap_pct / 100
                check(
                    "aggregate_risk",
                    agg + proposal.planned_loss_paise <= cap,
                    f"{agg + proposal.planned_loss_paise} paise",
                    f"<={cap:.0f} paise",
                    "AGGREGATE_RISK_CAP_EXCEEDED",
                )
                if portfolio.cluster_risk_paise is not None:
                    cluster_cap = cap * s.sector_cluster_cap_fraction
                    check(
                        "cluster_risk",
                        portfolio.cluster_risk_paise + proposal.planned_loss_paise <= cluster_cap,
                        f"{portfolio.cluster_risk_paise + proposal.planned_loss_paise} paise",
                        f"<={cluster_cap:.0f} paise",
                        "CLUSTER_CAP_EXCEEDED",
                    )
        # 9 Duplicate / idempotency
        seen = state.seen_idempotency.get(proposal.idempotency_key)
        dup = seen is not None and seen != proposal.payload_fingerprint()
        replay = seen is not None and seen == proposal.payload_fingerprint()
        check(
            "idempotency",
            not dup and not replay,
            "duplicate" if (dup or replay) else "unseen",
            "unseen key",
            "DUPLICATE_ORDER",
        )
        recent_key = f"{proposal.strategy_id}|{proposal.instrument.symbol}"
        last = state.recent_entries.get(recent_key)
        recent_dup = last is not None and (now - last).total_seconds() < 60
        check(
            "duplicate_window",
            not recent_dup,
            str(last),
            "no same strategy+instrument entry <60s",
            "DUPLICATE_ENTRY_WINDOW",
        )
        # 10 Reconciliation / unknown exposure
        check(
            "reconciliation",
            portfolio.reconciled and not portfolio.unknown_exposure,
            f"reconciled={portfolio.reconciled} unknown={portfolio.unknown_exposure}",
            "reconciled, no unknown",
            "UNKNOWN_EXPOSURE_UNRECONCILED",
        )
        return self._decision(proposal, checks, reasons, now)

    def _decision(
        self,
        proposal: OrderProposal | None,
        checks: list[CheckResult],
        reasons: list[str],
        now: datetime,
    ) -> GuardianDecision:
        approved = bool(checks) and all(c.passed for c in checks) and not reasons
        pid = proposal.proposal_id if proposal else "unknown"
        digest = hashlib.sha256(
            f"{pid}|{approved}|{';'.join(reasons)}|{now.isoformat()}".encode()
        ).hexdigest()
        return GuardianDecision(
            proposal_id=pid,
            approved=approved,
            checks=tuple(checks),
            reasons=tuple(reasons),
            validated_at=now,
            guardian_version=self.settings.guardian_version,
            decision_hash=digest,
        )

    def record_submission(self, proposal: OrderProposal, state: GuardianState) -> None:
        state.seen_idempotency[proposal.idempotency_key] = proposal.payload_fingerprint()
        key = f"{proposal.strategy_id}|{proposal.instrument.symbol}"
        state.recent_entries[key] = utcnow()
