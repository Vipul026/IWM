"""Settings with safe paper-mode defaults (spec §6, ADR 0002).

Live trading has no setting to enable it here: the live adapter is
technically disabled in execution.py regardless of configuration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    paper_capital_paise: int = 50_000_000  # ₹5,00,000
    risk_per_trade_pct: float = 0.75
    daily_loss_limit_pct: float = 2.0
    weekly_loss_limit_pct: float = 5.0
    max_open_positions: int = 5
    aggregate_risk_cap_pct: float = 3.0
    sector_cluster_cap_fraction: float = 0.40  # of aggregate cap
    severe_scenario_threshold_pct: float = 6.0
    margin_utilisation_cap: float = 0.80
    risk_policy_version: str = "risk-policy-v1"
    cost_model_version: str = "cost-model-v1"
    guardian_version: str = "guardian-v1"
    environment: str = "paper"
    # Secrets/URLs come from environment only; no credential defaults.
    database_url: str = ""
    # Durable paper state SQLite file (env IWM_STATE_PATH).
    state_path: str = "data/paper-state.db"
    redis_url: str = "redis://localhost:6379/0"
    # Browser origins allowed to call the local API (comma-separated env).
    cors_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    )

    @classmethod
    def from_env(cls) -> Settings:
        def f(name: str, default: float) -> float:
            raw = os.environ.get(name)
            return float(raw) if raw else default

        def i(name: str, default: int) -> int:
            raw = os.environ.get(name)
            return int(raw) if raw else default

        base = cls()
        return cls(
            paper_capital_paise=i("IWM_PAPER_CAPITAL_PAISE", base.paper_capital_paise),
            risk_per_trade_pct=f("IWM_RISK_PER_TRADE_PCT", base.risk_per_trade_pct),
            daily_loss_limit_pct=f("IWM_DAILY_LOSS_LIMIT_PCT", base.daily_loss_limit_pct),
            weekly_loss_limit_pct=f("IWM_WEEKLY_LOSS_LIMIT_PCT", base.weekly_loss_limit_pct),
            max_open_positions=i("IWM_MAX_OPEN_POSITIONS", base.max_open_positions),
            aggregate_risk_cap_pct=f("IWM_AGGREGATE_RISK_CAP_PCT", base.aggregate_risk_cap_pct),
            sector_cluster_cap_fraction=f(
                "IWM_SECTOR_CLUSTER_CAP_FRACTION", base.sector_cluster_cap_fraction
            ),
            severe_scenario_threshold_pct=f(
                "IWM_SEVERE_SCENARIO_THRESHOLD_PCT",
                base.severe_scenario_threshold_pct,
            ),
            margin_utilisation_cap=f("IWM_MARGIN_UTILISATION_CAP", base.margin_utilisation_cap),
            environment=os.environ.get("IWM_ENV", base.environment),
            database_url=os.environ.get("DATABASE_URL", base.database_url),
            state_path=os.environ.get("IWM_STATE_PATH", "").strip() or base.state_path,
            redis_url=os.environ.get("REDIS_URL", base.redis_url),
            cors_origins=tuple(
                origin.strip()
                for origin in os.environ.get("IWM_CORS_ORIGINS", ",".join(base.cors_origins)).split(
                    ","
                )
                if origin.strip()
            ),
        )
