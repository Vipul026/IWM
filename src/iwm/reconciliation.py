"""Broker reconciliation state machine (spec §8).

Unknown/manual exposure is real exposure and blocks new orders until
resolved through an audited procedure. No transition is assumed from a
timeout; UNKNOWN is a first-class state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from iwm.domain import OrderState, Position

ALLOWED_TRANSITIONS: dict[OrderState, frozenset[OrderState]] = {
    OrderState.PROPOSED: frozenset(
        {OrderState.GUARDIAN_APPROVED, OrderState.REJECTED_BY_GUARDIAN, OrderState.EXPIRED}
    ),
    OrderState.GUARDIAN_APPROVED: frozenset(
        {OrderState.CONFIRMED, OrderState.SUBMITTED, OrderState.EXPIRED}
    ),
    OrderState.CONFIRMED: frozenset({OrderState.SUBMITTED, OrderState.EXPIRED}),
    OrderState.SUBMITTED: frozenset(
        {
            OrderState.ACKNOWLEDGED,
            OrderState.REJECTED_BY_BROKER,
            OrderState.CANCEL_REQUESTED,
            OrderState.UNKNOWN,
        }
    ),
    OrderState.ACKNOWLEDGED: frozenset(
        {
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCEL_REQUESTED,
            OrderState.UNKNOWN,
        }
    ),
    OrderState.PARTIALLY_FILLED: frozenset(
        {OrderState.FILLED, OrderState.CANCEL_REQUESTED, OrderState.UNKNOWN}
    ),
    OrderState.CANCEL_REQUESTED: frozenset(
        {OrderState.CANCELLED_VERIFIED, OrderState.FILLED, OrderState.UNKNOWN}
    ),
    OrderState.UNKNOWN: frozenset(
        {
            OrderState.ACKNOWLEDGED,
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCELLED_VERIFIED,
            OrderState.REJECTED_BY_BROKER,
        }
    ),
    OrderState.FILLED: frozenset(),
    OrderState.REJECTED_BY_GUARDIAN: frozenset(),
    OrderState.REJECTED_BY_BROKER: frozenset(),
    OrderState.CANCELLED_VERIFIED: frozenset(),
    OrderState.EXPIRED: frozenset(),
}


class InvalidTransition(RuntimeError):
    pass


def transition(current: OrderState, nxt: OrderState) -> OrderState:
    if nxt not in ALLOWED_TRANSITIONS[current]:
        raise InvalidTransition(f"{current.value} -> {nxt.value} not allowed")
    return nxt


class Discrepancy(StrEnum):
    MATCHED = "MATCHED"
    QTY_MISMATCH = "QTY_MISMATCH"
    PRICE_MISMATCH = "PRICE_MISMATCH"
    PLATFORM_ONLY = "PLATFORM_ONLY"
    BROKER_ONLY = "BROKER_ONLY"
    STALE_BROKER_DATA = "STALE_BROKER_DATA"


@dataclass
class ReconciliationResult:
    discrepancies: dict[str, Discrepancy] = field(default_factory=dict)
    unknown_exposure: bool = False

    @property
    def reconciled(self) -> bool:
        return not self.unknown_exposure and all(
            d is Discrepancy.MATCHED for d in self.discrepancies.values()
        )

    @property
    def blocks_new_orders(self) -> bool:
        return not self.reconciled


def reconcile_positions(
    platform: list[Position],
    broker: list[Position],
    *,
    tick_size_paise: int = 5,
    broker_data_stale: bool = False,
) -> ReconciliationResult:
    result = ReconciliationResult()
    if broker_data_stale:
        result.discrepancies["*"] = Discrepancy.STALE_BROKER_DATA
        result.unknown_exposure = True
        return result
    plat = {p.symbol: p for p in platform}
    brok = {p.symbol: p for p in broker}
    for symbol in sorted(set(plat) | set(brok)):
        p, b = plat.get(symbol), brok.get(symbol)
        if p is not None and b is None:
            result.discrepancies[symbol] = Discrepancy.PLATFORM_ONLY
            result.unknown_exposure = True
        elif b is not None and p is None:
            result.discrepancies[symbol] = Discrepancy.BROKER_ONLY
            result.unknown_exposure = True
        elif p is not None and b is not None:
            if p.quantity != b.quantity or p.side is not b.side:
                result.discrepancies[symbol] = Discrepancy.QTY_MISMATCH
                result.unknown_exposure = True
            elif abs(p.avg_entry_paise - b.avg_entry_paise) > tick_size_paise:
                result.discrepancies[symbol] = Discrepancy.PRICE_MISMATCH
                result.unknown_exposure = True
            else:
                result.discrepancies[symbol] = Discrepancy.MATCHED
    # Any platform position flagged unknown/manual also blocks.
    if any(p.origin != "platform" for p in platform):
        result.unknown_exposure = True
    return result


def orders_block_new_orders(states: list[OrderState]) -> bool:
    return any(s is OrderState.UNKNOWN for s in states)
