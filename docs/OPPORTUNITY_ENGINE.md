# Opportunity Engine & Intelligence Layer (Phase 3)

Paper/research only. Live execution remains disabled; nothing here can
place a real order.

## Flow

```text
closed candles -> scanners -> hits -> Opportunity Engine
  (regime + data quality + portfolio risk gates)
  -> TRADE / WATCH / SKIP decision records
  -> strategy proposal builder (risk sizing) -> Guardian -> paper
  -> journal (executed AND skipped opportunities)
```

## Scanners (`src/iwm/scanners.py`)

Deterministic baselines over closed candles only (no lookahead):

| Scanner | Idea |
| --- | --- |
| `momentum_breakout` | 20-candle high break, EMA9>EMA21, volume, RSI not overextended |
| `ema_trend_pullback` | pullback to EMA9 in uptrend, RSI 40-65, bounce candle |
| `volume_surge` | >=2x volume with directional body |
| `mean_reversion` | RSI extreme + ATR deviation from SMA20, target at mean |

Each hit carries score components, reasons, entry/stop/target
references (ATR/swing based, 2R target except mean reversion).
Insufficient data returns an explicit no-hit outcome with reasons.

## Opportunity Engine (`src/iwm/opportunity.py`)

Combines hits with market regime, candle data-quality score, and
portfolio context (open positions, aggregate risk, daily/weekly loss,
unknown exposure). Output is TRADE / WATCH / SKIP per hit, plus an
explicit SKIP for symbols with no hit — doing nothing is recorded,
not silent.

Kept separate, per design: ranking score, **probability (`None`,
uncalibrated — no calibrated model exists yet)**, confidence,
expected R, and risk summary. Every decision carries a reproducible
record: versions plus a SHA-256 hash of its exact inputs.

Gates: score thresholds, quality bar, regime compatibility
(mean reversion only in RANGE, no longs into TREND_DOWN, volatile /
unknown regime caps at WATCH), expected R >= 1.5, portfolio caps,
unknown exposure blocks outright.

## Strategies (`src/iwm/strategy.py`)

Baseline strategies wrap scanners and carry a pre-registered
validation profile (min trades/regimes, drawdown cap, expectancy and
profit-factor floors — placeholder thresholds to confirm before any
graduation review). `build_proposal` sizes hits through the Strategy
Risk Engine into Guardian-ready `OrderProposal`s; quantity can be 0
and sizing never rounds up to force a trade.

## Backtester (`src/iwm/backtest.py`)

Event-driven over replay candles. Signal at candle close fills at the
next candle open; stop checked before target intrabar; partial exit
at +1R, breakeven move, ATR trailing, time exit, end-of-data close.
Costs/slippage use the paper cost model. Metrics: trades, win rate,
expectancy R, profit factor, max drawdown, daily Sharpe, regime
breakdown, skipped-opportunity counts/reasons, decision log, equity
curve, and validation-profile assessment. `walk_forward_splits`
provides train/test ranges. A test proves mutating future candles
cannot change past decisions or trades.

## Journal (`src/iwm/journal.py`)

In-memory and SQLite journals record decisions, trades, and skipped
opportunities with reasons and snapshot refs; `review_summary`
aggregates executed vs skipped for review.

## API

- `POST /opportunities/evaluate` — candles by symbol in, ranked
  TRADE/WATCH/SKIP decisions out (bounded payloads).
- `POST /backtest/run` — candles + strategy id in, metrics/trades out.

Both are research/paper surfaces; there is no live endpoint.

## Limitations (honest)

- Probability is uncalibrated (`None`); scores are rankings, not odds.
- Baseline strategies are unproven — backtest metrics on synthetic or
  limited data are not evidence of edge. Graduation needs the
  validation profile met out-of-sample plus a paper period.
- No live feed, options/Greeks, sector rotation, or ML models yet;
  regime comes from the supplied/index candles.
- Backtest fills are modelled (next-open + slippage/costs), not
  exchange-realistic queue/liquidity simulation.
