"""Observability (spec §11.5): structured JSON logs with secret
redaction, in-memory metrics, and health aggregation.

Secrets must never reach logs, alerts, or API responses (§11.2).
``redact`` is applied to every log field and alert message; it scrubs
secret-looking keys, ``key=value`` assignments, bearer tokens, and
Telegram bot URLs.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

_SECRET_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|credential|chat[_-]?id)",
    re.IGNORECASE,
)
_ASSIGN = re.compile(
    r"((?:password|passwd|secret|token|api[_-]?key|authorization)\s*[:=]\s*)(\S+)",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(Bearer\s+)\S+", re.IGNORECASE)
_TELEGRAM = re.compile(r"(api\.telegram\.org/bot)[^/\s]+", re.IGNORECASE)
REDACTED = "[REDACTED]"


def redact_text(text: str) -> str:
    text = _TELEGRAM.sub(r"\1" + REDACTED, text)
    text = _BEARER.sub(r"\1" + REDACTED, text)
    return _ASSIGN.sub(r"\1" + REDACTED, text)


def redact(value: Any) -> Any:
    """Recursively redact secret-looking keys/values; returns a copy."""
    if isinstance(value, Mapping):
        return {
            str(k): REDACTED if _SECRET_KEY.search(str(k)) else redact(v) for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            payload["fields"] = redact(dict(fields))
        if record.exc_info and record.exc_info[1] is not None:
            payload["error"] = redact_text(str(record.exc_info[1]))
        return json.dumps(payload, default=str)


def get_logger(name: str = "iwm") -> logging.Logger:
    logger = logging.getLogger(name)
    if not any(isinstance(h.formatter, JsonLogFormatter) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(logger: logging.Logger, level: int, message: str, **fields: Any) -> None:
    logger.log(level, message, extra={"fields": fields})


class Metrics:
    """Thread-safe in-memory counters and observation summaries."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, float] = {}
        self._observations: dict[str, list[float]] = {}

    def increment(self, name: str, amount: float = 1.0) -> None:
        with self._lock:
            self._counters[name] = self._counters.get(name, 0.0) + amount

    def observe(self, name: str, value: float) -> None:
        with self._lock:
            self._observations.setdefault(name, []).append(value)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "counters": dict(self._counters),
                "observations": {
                    name: {
                        "count": len(values),
                        "sum": sum(values),
                        "min": min(values),
                        "max": max(values),
                        "avg": sum(values) / len(values),
                    }
                    for name, values in self._observations.items()
                    if values
                },
            }


class HealthStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    HALTED = "halted"
    DOWN = "down"


_SEVERITY = {
    HealthStatus.OK: 0,
    HealthStatus.DEGRADED: 1,
    HealthStatus.HALTED: 2,
    HealthStatus.DOWN: 3,
}


class ComponentHealth(BaseModel):
    name: str
    status: HealthStatus
    detail: str = ""


class AggregatedHealth(BaseModel):
    status: HealthStatus
    components: list[ComponentHealth] = Field(default_factory=list)
    live_enabled: bool = False
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))


def aggregate_health(components: list[ComponentHealth]) -> AggregatedHealth:
    worst = max((c.status for c in components), key=lambda s: _SEVERITY[s], default=HealthStatus.OK)
    return AggregatedHealth(status=worst, components=components)
