"""Core domain types for IWM$.

Money and prices are integer paise (₹1 = 100 paise) to avoid float error
in risk maths. All timestamps are timezone-aware UTC; display layers
convert to IST. Missing data is explicit (None), never silently zero.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

Paise = int


def inr_to_paise(inr: float) -> Paise:
    return round(inr * 100)


def paise_to_inr(paise: Paise) -> float:
    return paise / 100


def utcnow() -> datetime:
    return datetime.now(UTC)


class Side(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"


class OrderState(StrEnum):
    PROPOSED = "PROPOSED"
    GUARDIAN_APPROVED = "GUARDIAN_APPROVED"
    CONFIRMED = "CONFIRMED"
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    REJECTED_BY_GUARDIAN = "REJECTED_BY_GUARDIAN"
    REJECTED_BY_BROKER = "REJECTED_BY_BROKER"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED_VERIFIED = "CANCELLED_VERIFIED"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


class Decision(StrEnum):
    TRADE = "TRADE"
    WATCH = "WATCH"
    SKIP = "SKIP"


class SystemState(StrEnum):
    NORMAL = "NORMAL"
    DEGRADED = "DEGRADED"
    TRADING_HALTED = "TRADING_HALTED"
    RECOVERY = "RECOVERY"
    RECONCILIATION = "RECONCILIATION"


class Instrument(BaseModel):
    symbol: str
    exchange: str = "NSE"
    segment: str = "EQ"
    tick_size_paise: Paise = 5
    lot_size: int = 1
    sector: str | None = None

    @field_validator("tick_size_paise", "lot_size")
    @classmethod
    def _positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("must be positive")
        return v


class Quote(BaseModel):
    """Validated market snapshot for one instrument."""

    symbol: str
    last_price_paise: Paise | None = None
    bid_paise: Paise | None = None
    ask_paise: Paise | None = None
    bid_qty: int | None = None
    ask_qty: int | None = None
    volume: int | None = None
    atr_paise: Paise | None = None
    provider: str | None = None
    provider_validated: bool = False
    circuit_locked_against: Side | None = None
    ts: datetime = Field(default_factory=utcnow)

    @property
    def spread_paise(self) -> Paise | None:
        if self.bid_paise is None or self.ask_paise is None:
            return None
        return self.ask_paise - self.bid_paise

    def age_seconds(self, now: datetime) -> float:
        return (now - self.ts).total_seconds()


class Candle(BaseModel):
    symbol: str
    interval_minutes: int = 1
    open_paise: Paise
    high_paise: Paise
    low_paise: Paise
    close_paise: Paise
    volume: int = 0
    ts: datetime


class OrderProposal(BaseModel):
    proposal_id: str
    idempotency_key: str
    strategy_id: str
    instrument: Instrument
    side: Side
    entry_ref_paise: Paise
    stop_loss_paise: Paise | None = None
    quantity: int
    planned_loss_paise: Paise | None = None
    slippage_allowance_paise: Paise | None = None
    style: str = "intraday"  # intraday | swing
    strategy_position_id: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime

    def payload_fingerprint(self) -> str:
        return (
            f"{self.strategy_id}|{self.instrument.symbol}|{self.side}|"
            f"{self.entry_ref_paise}|{self.stop_loss_paise}|{self.quantity}"
        )


class Position(BaseModel):
    position_id: str
    symbol: str
    side: Side
    quantity: int
    avg_entry_paise: Paise
    stop_loss_paise: Paise
    initial_stop_paise: Paise
    initial_risk_paise: Paise
    sector: str | None = None
    strategy_id: str = "manual"
    strategy_position_id: str | None = None
    origin: str = "platform"  # platform | manual_detected | unknown
    opened_at: datetime = Field(default_factory=utcnow)

    def unrealised_pnl_paise(self, mark_paise: Paise) -> Paise:
        diff = mark_paise - self.avg_entry_paise
        if self.side is Side.SHORT:
            diff = -diff
        return diff * self.quantity

    def risk_to_stop_paise(self, mark_paise: Paise) -> Paise:
        """Loss if stopped out from mark, floored at 0 (never negative risk)."""
        if self.side is Side.LONG:
            per_unit = mark_paise - self.stop_loss_paise
        else:
            per_unit = self.stop_loss_paise - mark_paise
        return max(0, per_unit) * self.quantity


class DecisionRecord(BaseModel):
    decision_id: str
    decision: Decision
    symbol: str
    strategy_id: str
    probability: float | None = None
    confidence: float | None = None
    ranking_score: float | None = None
    reasons: list[str] = Field(default_factory=list)
    data_snapshot_ref: str | None = None
    model_version: str | None = None
    feature_version: str | None = None
    config_version: str | None = None
    risk_policy_version: str | None = None
    ts: datetime = Field(default_factory=utcnow)
