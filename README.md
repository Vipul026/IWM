# IWM$

Private, local-first market intelligence platform. A market intelligence
system that happens to generate trades — it knows when not to trade, and
cannot accidentally trade when it is not safe.

**Status:** Design V2 approved; Phase 1 specification merged (PR #1,
27 Dec 2026). Foundation implementation in progress on feature branches
(risk engine, Guardian, reconciliation, paper engine, API). Paper only:
no broker connection, no live trading, live adapter technically disabled.

## Development

```bash
make install   # venv + dev deps
make ci        # ruff + mypy (strict) + pytest
make dev       # API on http://127.0.0.1:8000 (/health, /system/state)
make infra     # local Postgres/TimescaleDB + Redis via Docker Compose
```

## Documents

- [Design V2 (approved, frozen)](docs/DESIGN_V2.md)
- [Phase 1 Technical Specification](docs/PHASE1_SPEC.md)
- [Contributing & engineering standards](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [ADR 0002: stack & Phase 1 defaults](docs/adr/0002-stack-and-phase1-defaults.md)

## Principles

- Private only, never public. No signals, subscriptions, or data redistribution.
- Local-first and self-hosted wherever practical.
- Capital preservation first; risk layer can veto any model or strategy.
- Paper trading isolated from live execution; live stays disabled until
  separately authorised after empirical validation.
- No guaranteed returns. AI output is probabilistic evidence, not fact.
