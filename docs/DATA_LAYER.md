# IWM$ Data Layer (Phase 2)

Provider-agnostic market-data foundation. Paper/research only: no
broker credentials are required, no network calls are made by the
broker adapter stubs, and live trading remains disabled.

## Architecture

```text
Provider adapters (Upstox primary / Angel One backup / FYERS historical)
  └─ stubs today: env-only credentials, explicit not-configured errors
Replay provider (in-memory ticks/candles + CSV import)
  └─ deterministic, timestamp-ordered, for paper/backtest
        │
        ▼
Canonical models (integer paise, UTC, missing = None, never zero)
        ├─ Candle aggregation (1m/5m/15m/1d, IST session 09:15–15:30)
        ├─ Data quality (staleness, gaps, duplicates, invalid OHLC…)
        ├─ Features (SMA/EMA/RSI/ATR/VWAP deviation/volume ratio)
        ├─ Regime classifier (trend/range/volatile/unknown)
        └─ Store (in-memory + SQLite local persistence, lineage fields)
```

Modules live in `src/iwm/data/`: `provider.py`, `replay.py`,
`candles.py`, `quality.py`, `store.py`, `features.py`, `regime.py`,
`models.py`.

Design rules (Phase 1 spec §4):

- Prices are integer paise; timestamps are timezone-aware UTC
  (display converts to IST).
- Missing data is explicit `None` with quality flags — never
  zero-filled or silently dropped without a reason.
- Every record carries lineage: `provider`, `received_at`,
  `schema_version`, `segment_id` (failover re-baselining boundary).
- A candle never mixes providers/segments; duplicates are removed and
  out-of-order ticks are sorted before aggregation.
- Regime `confidence` (evidence quality) is separate from
  `probability` (calibrated chance) — the deterministic classifier
  reports `probability: null` rather than inventing calibration.

## Provider status

| Provider | Role | Status |
| --- | --- | --- |
| Upstox | initial primary, free real-time | stub, env `UPSTOX_ACCESS_TOKEN` |
| Angel One | backup / cross-check | stub, env `ANGEL_ONE_ACCESS_TOKEN` |
| FYERS | historical F&O coverage | stub, env `FYERS_ACCESS_TOKEN` |
| Replay/CSV | paper, backtest, tests | working |

Stubs raise `ProviderNotConfigured` when their env var is absent and
`ProviderUnavailable` when present but the live feed is not yet
implemented. Health endpoints report configured/not-configured only —
credential values are never returned or logged.

## Environment variables

Set real values in local `.env` only (see `.env.example`):

```bash
UPSTOX_ACCESS_TOKEN=
ANGEL_ONE_ACCESS_TOKEN=
FYERS_ACCESS_TOKEN=
IWM_SQLITE_PATH=data/iwm.db
```

`DATABASE_URL=sqlite:///...` is also honoured for the SQLite store.

## CSV import format

Tick CSV (header required; prices in rupees, naive timestamps = IST):

```csv
timestamp,symbol,price,quantity,provider_seq
2026-12-24T09:15:00,RELIANCE,100.00,20,1
2026-12-24T09:16:00,RELIANCE,101.50,10,2
```

Optional tick columns: `bid`, `ask`.

Candle CSV:

```csv
timestamp,symbol,open,high,low,close,volume,interval_minutes
2026-12-24T09:15:00,NIFTY,26000,26050,25950,26025,1000,5
```

## Run replay locally

```python
from iwm.data import ReplayProvider, aggregate_ticks, check_ticks

provider = ReplayProvider.from_csv("ticks.csv")
ticks = list(provider.ticks())
print(check_ticks(ticks))                 # quality score + reasons
candles = aggregate_ticks(ticks, 5)       # 5-minute IST-session candles
```

API checks:

```bash
curl http://127.0.0.1:8000/data/health     # provider configured status
# POST /data/regime with {"candles": [...]} for regime classification
```

## Limitations

- No live provider feed yet (needs Ashish's broker/data accounts and
  entitlement verification per spec §4.5).
- SQLite is the local Phase 2 store; PostgreSQL/TimescaleDB remains
  the scale-out target from the Phase 1 spec.
- Circuit-band quality check is a placeholder using a reference price
  and percentage band, not exchange circuit data.
- Option-chain snapshots, corporate actions, and instrument master
  versioning are later Phase 2 increments.
