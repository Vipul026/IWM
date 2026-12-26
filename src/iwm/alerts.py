"""Alerts (spec §11.4): in-platform store first, Telegram second.

Telegram is optional and env-only (``TELEGRAM_BOT_TOKEN`` /
``TELEGRAM_CHAT_ID``); unconfigured means disabled, never an error.
The sender is injectable so tests never touch the network. Secret
values are never logged, returned, or embedded in alert text —
messages pass through observability redaction.
"""

from __future__ import annotations

import json
import os
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from iwm.domain import utcnow
from iwm.observability import redact_text

Sender = Callable[[str], None]  # raises on delivery failure


class Severity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


_ORDER = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}


class Alert(BaseModel):
    alert_id: str
    severity: Severity
    title: str
    message: str
    source: str = "system"
    external_delivery: str = "not_attempted"  # sent | disabled | below_threshold | failed
    ts: datetime = Field(default_factory=utcnow)


def _telegram_sender(token: str, chat_id: str) -> Sender:
    def send(text: str) -> None:
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            response.read()

    return send


class AlertDispatcher:
    def __init__(
        self,
        sender: Sender | None = None,
        *,
        min_external_severity: Severity = Severity.WARNING,
        capacity: int = 500,
    ) -> None:
        self._alerts: list[Alert] = []
        self._capacity = capacity
        self.min_external_severity = min_external_severity
        if sender is not None:
            self._sender: Sender | None = sender
            self.external_configured = True
        else:
            token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
            self.external_configured = bool(token and chat_id)
            self._sender = _telegram_sender(token, chat_id) if self.external_configured else None

    def dispatch(
        self, severity: Severity, title: str, message: str, *, source: str = "system"
    ) -> Alert:
        alert = Alert(
            alert_id=f"alert-{uuid.uuid4().hex[:12]}",
            severity=severity,
            title=redact_text(title),
            message=redact_text(message),
            source=source,
        )
        if self._sender is None:
            alert.external_delivery = "disabled"
        elif _ORDER[severity] < _ORDER[self.min_external_severity]:
            alert.external_delivery = "below_threshold"
        else:
            try:
                self._sender(f"[IWM$ {severity.value}] {alert.title}: {alert.message}")
                alert.external_delivery = "sent"
            except Exception:  # delivery failure must not crash trading path
                alert.external_delivery = "failed"
        self._alerts.append(alert)
        del self._alerts[: max(0, len(self._alerts) - self._capacity)]
        return alert

    def recent(self, limit: int = 50) -> list[Alert]:
        return list(reversed(self._alerts[-limit:]))
