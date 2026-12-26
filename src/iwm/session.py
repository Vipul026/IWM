"""Market-session state manager (spec §3 service 4, V2 Amendment 7).

Authoritative IST session state for NSE equity hours. Modules must ask
this manager instead of assuming clock times. Entries are allowed only
while OPEN; CLOSING is the square-off warning window (no new entries).

Holiday calendar is configuration, not code: ``IWM_MARKET_HOLIDAYS``
(comma-separated ISO dates) and/or ``IWM_HOLIDAY_FILE`` (one ISO date
per line, ``#`` comments allowed). Weekends are always HOLIDAY. The
calendar is a placeholder until an exchange calendar source is wired;
an unlisted special session will read as HOLIDAY/CLOSED, which fails
closed for entries.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel

IST = ZoneInfo("Asia/Kolkata")

PRE_OPEN_START = time(9, 0)
OPEN_START = time(9, 15)
CLOSING_START = time(15, 15)  # square-off warning window begins
CLOSE = time(15, 30)


class SessionState(StrEnum):
    PRE_OPEN = "PRE_OPEN"
    OPEN = "OPEN"
    CLOSING = "CLOSING"
    CLOSED = "CLOSED"
    HOLIDAY = "HOLIDAY"


class SessionStatus(BaseModel):
    state: SessionState
    as_of_ist: datetime
    entries_allowed: bool
    square_off_warning: bool
    reason: str
    next_transition_ist: datetime | None = None


def _parse_holidays(raw: str) -> set[date]:
    days: set[date] = set()
    for part in raw.replace("\n", ",").split(","):
        token = part.split("#", 1)[0].strip()
        if token:
            days.add(date.fromisoformat(token))
    return days


def holidays_from_env() -> set[date]:
    days = _parse_holidays(os.environ.get("IWM_MARKET_HOLIDAYS", ""))
    file_path = os.environ.get("IWM_HOLIDAY_FILE", "").strip()
    if file_path:
        days |= _parse_holidays(Path(file_path).read_text(encoding="utf-8"))
    return days


class SessionManager:
    """Clock-injectable session manager; ``clock`` returns aware UTC."""

    def __init__(
        self,
        holidays: Iterable[date] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.holidays = set(holidays) if holidays is not None else holidays_from_env()
        self._clock = clock or (lambda: datetime.now(UTC))

    def status(self, at: datetime | None = None) -> SessionStatus:
        now_utc = at or self._clock()
        if now_utc.tzinfo is None:
            raise ValueError("session clock must return timezone-aware datetime")
        now = now_utc.astimezone(IST)
        today, tod = now.date(), now.time()

        def at_time(t: time, day: date = today) -> datetime:
            return datetime.combine(day, t, tzinfo=IST)

        if today.weekday() >= 5 or today in self.holidays:
            reason = "weekend" if today.weekday() >= 5 else "configured market holiday"
            return SessionStatus(
                state=SessionState.HOLIDAY,
                as_of_ist=now,
                entries_allowed=False,
                square_off_warning=False,
                reason=reason,
                next_transition_ist=self._next_trading_open(today),
            )
        if tod < PRE_OPEN_START:
            state, reason, nxt = SessionState.CLOSED, "before pre-open", at_time(PRE_OPEN_START)
        elif tod < OPEN_START:
            state, reason, nxt = (
                SessionState.PRE_OPEN,
                "pre-open auction window",
                at_time(OPEN_START),
            )
        elif tod < CLOSING_START:
            state, reason, nxt = SessionState.OPEN, "regular session", at_time(CLOSING_START)
        elif tod < CLOSE:
            state, reason, nxt = (
                SessionState.CLOSING,
                "closing window: square off intraday, no new entries",
                at_time(CLOSE),
            )
        else:
            state, reason = SessionState.CLOSED, "after close"
            nxt = self._next_trading_open(today)
        return SessionStatus(
            state=state,
            as_of_ist=now,
            entries_allowed=state is SessionState.OPEN,
            square_off_warning=state is SessionState.CLOSING,
            reason=reason,
            next_transition_ist=nxt,
        )

    def entries_allowed(self, at: datetime | None = None) -> bool:
        return self.status(at).entries_allowed

    def _next_trading_open(self, from_day: date) -> datetime:
        day = from_day + timedelta(days=1)
        while day.weekday() >= 5 or day in self.holidays:
            day += timedelta(days=1)
        return datetime.combine(day, PRE_OPEN_START, tzinfo=IST)
