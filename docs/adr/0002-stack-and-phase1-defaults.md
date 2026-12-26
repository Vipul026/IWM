# ADR 0002: Stack and Phase 1 defaults adopted

- Status: Accepted (reversible paper-mode defaults)
- Date: 2026-12-27

## Context

Ashish approved the Phase 1 specification (PR #1, merged) and said to do
what Muse thinks best for this private project, on feature branches,
without repeatedly asking permission. This ADR records the spec's
RECOMMENDATION/OPEN items adopted as defaults so implementation can
start. Adopting a default is not live-trading authorisation.

## Decision

- **Stack:** Python 3.12 + FastAPI backend; React + TypeScript + Vite
  frontend (later phase); PostgreSQL 16 + TimescaleDB; Redis Streams;
  TradingView Lightweight Charts + Apache ECharts; Docker Compose local.
- **Universe default:** NIFTY 500 + F&O underlyings + major indices.
- **Severe-scenario threshold:** 6% of equity (spec §6.7).
- **Guardian numeric defaults:** spec §7.2 values (feed age 2s intraday /
  15s swing; price deviation min(0.25%, 0.25×ATR) intraday, 0.5% swing;
  spread ≤0.2% equity / 2% option premium; proposal expiry 30s intraday /
  5min swing; duplicate window 60s; approval validity 5s; timeout 2s).
- **Breach behaviour:** spec §6.6 stricter reading — daily/weekly breach
  blocks new entries, pending entries cancelled, positions managed only
  toward exit, alert raised, nothing auto-liquidates. Weekly breach also
  blocks new trades for the rest of the week pending review.
- **Multi-leg counting:** one strategy position toward max-5; every leg
  counts in risk/margin/Greeks (spec §6.9).
- **Alerts:** in-platform first, Telegram second (not yet configured).
- **UI accent:** Matrix-green, restrained, dark institutional terminal.

## Still unknown / not decided

- Ashish's actual hardware profile (benchmarks pending).
- Upstox / Angel One / FYERS account status (no broker connection made).
- Live capital, graduating strategies, autonomous execution: not
  authorised; live adapter remains technically disabled.

## Consequences

Defaults are configuration, not constants, and reversible via a new ADR.
Paper trading rehearses the full risk/Guardian path. Empirical/paper
validation remains required before any real capital.
