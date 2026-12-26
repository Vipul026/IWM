"""Provider-agnostic market-data interface (spec §3.1, §4.5, §4.6).

Broker adapters are stubs in Phase 2: they read credentials only from
environment variables, never make network calls, and raise
``ProviderNotConfigured`` when credentials are absent. Health payloads
report configured/not-configured only — never credential values.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from iwm.data.models import AggregatedCandle, Tick


class ProviderNotConfigured(RuntimeError):
    """Raised when a provider has no credentials in the environment."""


class ProviderUnavailable(RuntimeError):
    """Raised when a configured provider cannot serve data yet."""


class Subscription(BaseModel):
    symbols: tuple[str, ...]
    mode: str = "ltp"  # ltp | quote | full


class ProviderHealth(BaseModel):
    name: str
    configured: bool
    connected: bool = False
    last_tick_at: datetime | None = None
    detail: str = ""
    subscriptions: list[Subscription] = Field(default_factory=list)


@runtime_checkable
class MarketDataProvider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def subscribe(self, subscription: Subscription) -> None: ...

    def ticks(self) -> Iterable[Tick]: ...

    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]: ...


class EnvCredentialProvider:
    """Base stub: env-only credentials, no network, fail explicit."""

    name = "base"
    credential_env_var = ""

    def __init__(self) -> None:
        self._subscriptions: list[Subscription] = []

    @property
    def configured(self) -> bool:
        return bool(os.environ.get(self.credential_env_var, "").strip())

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            name=self.name,
            configured=self.configured,
            connected=False,
            detail=(
                "adapter stub: credentials present, live feed not implemented"
                if self.configured
                else f"not configured: set {self.credential_env_var} in local .env"
            ),
            subscriptions=list(self._subscriptions),
        )

    def subscribe(self, subscription: Subscription) -> None:
        self._require_configured()
        self._subscriptions.append(subscription)

    def ticks(self) -> Iterable[Tick]:
        self._require_configured()
        raise ProviderUnavailable(f"{self.name} live feed is not implemented in Phase 2")

    def candles(self, symbol: str, interval_minutes: int) -> list[AggregatedCandle]:
        self._require_configured()
        raise ProviderUnavailable(f"{self.name} historical feed is not implemented in Phase 2")

    def _require_configured(self) -> None:
        if not self.configured:
            raise ProviderNotConfigured(
                f"{self.name} is not configured: set {self.credential_env_var} "
                "in your local .env (never commit it)"
            )


class UpstoxProvider(EnvCredentialProvider):
    """Initial primary provider (free real-time, spec §4.5). Stub only."""

    name = "upstox"
    credential_env_var = "UPSTOX_ACCESS_TOKEN"


class AngelOneProvider(EnvCredentialProvider):
    """Backup/cross-check provider (spec §4.5). Stub only."""

    name = "angel_one"
    credential_env_var = "ANGEL_ONE_ACCESS_TOKEN"


class FyersProvider(EnvCredentialProvider):
    """Historical F&O coverage provider (spec §4.5). Stub only."""

    name = "fyers"
    credential_env_var = "FYERS_ACCESS_TOKEN"


def default_providers() -> list[EnvCredentialProvider]:
    return [UpstoxProvider(), AngelOneProvider(), FyersProvider()]
