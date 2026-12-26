"""Strategy Risk Engine mathematics (spec §6).

Deterministic, pure functions. Rounding always toward less risk.
Planned loss is a planning estimate, never a guaranteed maximum loss:
gaps, circuits and illiquidity can exceed the stop.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from iwm.domain import Paise, Position, Side


class RiskError(ValueError):
    pass


@dataclass(frozen=True)
class SizingResult:
    quantity: int
    risk_amount_paise: Paise
    loss_per_unit_paise: Paise
    planned_loss_paise: Paise
    cost_per_unit_paise: Paise


def estimate_cost_per_unit_paise(
    price_paise: Paise, tick_size_paise: Paise, cost_rate: float = 0.001
) -> Paise:
    """Round-trip cost + slippage allowance per unit (spec §6.4 default).

    Slippage allowance: max(1 tick, 0.05% of price). Cost rate is a
    versioned-model placeholder (brokerage/STT/charges/GST combined).
    """
    slippage = max(tick_size_paise, math.ceil(price_paise * 0.0005))
    charges = math.ceil(price_paise * cost_rate)
    return slippage + charges


def size_position(
    *,
    equity_paise: Paise,
    risk_pct: float,
    side: Side,
    entry_paise: Paise,
    stop_paise: Paise,
    lot_size: int = 1,
    cost_per_unit_paise: Paise = 0,
    available_margin_paise: Paise | None = None,
    margin_per_unit_paise: Paise | None = None,
    margin_utilisation_cap: float = 0.80,
    liquidity_cap_qty: int | None = None,
) -> SizingResult:
    if equity_paise <= 0:
        raise RiskError("equity must be positive")
    if risk_pct <= 0:
        raise RiskError("risk_pct must be positive")
    if side is Side.LONG and stop_paise >= entry_paise:
        raise RiskError("long stop must be below entry")
    if side is Side.SHORT and stop_paise <= entry_paise:
        raise RiskError("short stop must be above entry")
    if lot_size <= 0:
        raise RiskError("lot_size must be positive")

    risk_amount = math.floor(equity_paise * risk_pct / 100)
    distance = abs(entry_paise - stop_paise)
    loss_per_unit = distance + max(0, cost_per_unit_paise)
    if loss_per_unit <= 0:
        raise RiskError("loss per unit must be positive")

    qty = risk_amount // loss_per_unit
    qty = (qty // lot_size) * lot_size  # round down, never up

    if available_margin_paise is not None and margin_per_unit_paise:
        margin_cap_qty = int(
            (available_margin_paise * margin_utilisation_cap) // margin_per_unit_paise
        )
        qty = min(qty, (margin_cap_qty // lot_size) * lot_size)
    if liquidity_cap_qty is not None:
        qty = min(qty, (liquidity_cap_qty // lot_size) * lot_size)

    planned = qty * loss_per_unit
    if planned > risk_amount:  # fail closed; rounding must never add risk
        raise RiskError("planned loss exceeds risk amount after rounding")
    return SizingResult(
        quantity=qty,
        risk_amount_paise=risk_amount,
        loss_per_unit_paise=loss_per_unit,
        planned_loss_paise=planned,
        cost_per_unit_paise=cost_per_unit_paise,
    )


def round_entry_to_tick(price_paise: Paise, tick_size_paise: Paise, side: Side) -> Paise:
    """Long entry rounds down, short entry rounds up (toward less risk)."""
    if side is Side.LONG:
        return (price_paise // tick_size_paise) * tick_size_paise
    return math.ceil(price_paise / tick_size_paise) * tick_size_paise


def r_multiple(net_pnl_paise: Paise, initial_risk_paise: Paise) -> float:
    if initial_risk_paise <= 0:
        raise RiskError("initial risk must be positive")
    return net_pnl_paise / initial_risk_paise


def update_trailing_stop(
    position: Position,
    *,
    mark_paise: Paise,
    atr_paise: Paise | None = None,
    trail_k: float = 2.0,
    cost_per_unit_paise: Paise = 0,
) -> Paise:
    """Return the new stop; it only ever moves in the trade's favour.

    At +1R (unrealised >= initial risk) stop moves to breakeven + costs.
    Beyond that, trail at mark -/+ k*ATR when ATR is supplied.
    The initial stop is never widened.
    """
    current = position.stop_loss_paise
    unrealised = position.unrealised_pnl_paise(mark_paise)
    candidates = [current]
    if unrealised >= position.initial_risk_paise:
        if position.side is Side.LONG:
            candidates.append(position.avg_entry_paise + cost_per_unit_paise)
        else:
            candidates.append(position.avg_entry_paise - cost_per_unit_paise)
    if atr_paise is not None and atr_paise > 0:
        offset = math.ceil(trail_k * atr_paise)
        if position.side is Side.LONG:
            candidates.append(mark_paise - offset)
        else:
            candidates.append(mark_paise + offset)
    if position.side is Side.LONG:
        return max(candidates)
    return min(candidates)


@dataclass(frozen=True)
class LimitCheck:
    breached: bool
    loss_paise: Paise
    limit_paise: Paise


def loss_limit_check(
    *, equity_paise: Paise, baseline_paise: Paise, cash_flows_paise: Paise, limit_pct: float
) -> LimitCheck:
    """Daily/weekly loss vs cash-flow-adjusted baseline (spec §6.1/§6.6)."""
    adjusted = baseline_paise + cash_flows_paise
    pnl = equity_paise - adjusted
    loss = max(0, -pnl)
    limit = math.floor(baseline_paise * limit_pct / 100)
    return LimitCheck(breached=loss >= limit and limit > 0, loss_paise=loss, limit_paise=limit)


def aggregate_risk_paise(positions: list[Position], marks: dict[str, Paise]) -> Paise | None:
    """Modelled liquidation risk to stops; None if any mark is missing
    (unquantifiable exposure must block, never default to zero)."""
    total = 0
    for pos in positions:
        mark = marks.get(pos.symbol)
        if mark is None:
            return None
        total += pos.risk_to_stop_paise(mark)
    return total


def cluster_risk_paise(
    positions: list[Position], marks: dict[str, Paise], sector: str
) -> Paise | None:
    members = [p for p in positions if p.sector == sector]
    return aggregate_risk_paise(members, marks)


def caps_ok(
    *,
    equity_paise: Paise,
    aggregate_paise: Paise,
    aggregate_cap_pct: float,
    cluster_paise: Paise | None = None,
    cluster_cap_fraction: float = 0.40,
) -> bool:
    aggregate_cap = equity_paise * aggregate_cap_pct / 100
    if aggregate_paise > aggregate_cap:
        return False
    return not (cluster_paise is not None and cluster_paise > aggregate_cap * cluster_cap_fraction)
