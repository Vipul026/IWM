# IWM$ Terminal UI

Dark institutional terminal for IWM$ (paper only). React + TypeScript + Vite.

## Prerequisites

- Node.js 20+ (developed on Node 24) and npm
- IWM$ backend running locally for live paper data (optional — the UI
  falls back to clearly labelled DEMO data when the API is unreachable)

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

The header shows PAPER MODE / LIVE DISABLED at all times. Panels that
are not yet wired to real endpoints are labelled DEMO.

## Verify

```bash
npm run typecheck
npm run lint
npm test
npm run build
npm run preview        # serve the production build locally
```

## Panels

Market regime, paper portfolio, data health (provider status, never
secrets), opportunities (TRADE/WATCH/SKIP with score, confidence,
expected R, reasons), backtest summary, and decision journal.
