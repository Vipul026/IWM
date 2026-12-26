# IWM$ Terminal UI

Dark institutional terminal for IWM$ (paper only). React + TypeScript + Vite.

## Prerequisites

- Node.js 20+ (developed on Node 24) and npm
- IWM$ backend running locally (optional — the UI falls back to
  clearly labelled DEMO data when the API is unreachable)

## Setup

```bash
cd frontend
cp .env.example .env   # optional; defaults to http://127.0.0.1:8000
npm install
```

`VITE_API_BASE_URL` is public build-time configuration. Never put
secrets in `VITE_*` variables — they are embedded in the browser bundle.
Broker/data credentials belong only in the backend `.env`.

## Run

Start the backend first (from the repository root):

```bash
make dev               # API on http://127.0.0.1:8000
```

Then the terminal:

```bash
cd frontend
npm run dev            # http://127.0.0.1:5173
```

The header shows PAPER MODE / LIVE DISABLED at all times. With the
backend up, regime/chart/opportunities/backtest/journal panels show
real engine output from `POST /research/run`, computed on a
deterministic synthetic dataset and badged SYNTHETIC DATA — that is
pipeline validation, not market data. DEMO appears only as the
offline fallback.

## Verify

```bash
npm run typecheck
npm run lint
npm test
npm run build
npm run preview        # serve the production build locally
```

## Panels

Market regime, operations (live session state, failure state,
reconciliation-required and kill-switch status, component health),
durable paper portfolio (live positions/orders/PnL from
`GET /paper/portfolio`; missing marks show unknown PnL, never zero),
alerts (live, secret-redacted), data health (provider status, never
secrets), synthetic price chart (candlesticks + EMA9/21, symbol
selector), opportunities (TRADE/WATCH/SKIP with score, confidence,
expected R, reasons), backtest summary, and decision journal. Ops,
portfolio, and alerts panels are live API data; only the research
panels are SYNTHETIC, and DEMO appears only when the API is offline.

## Replacing synthetic data with Upstox later

The synthetic generator (`src/iwm/sample_data.py`) is a stand-in with
the same candle contract as provider data. Once Upstox credentials
and entitlements are configured in the backend `.env`, point the
research run at provider candles and drop the SYNTHETIC badge; no
panel or engine changes should be needed.
