# IWM$ — Design V2

Platform name: **IWM$** (named by Ashish, 26 December 2026; formerly
referred to as NSE NeuroTrader during design).

Date: 26 December 2026
Owner: Ashish Bhardwaj
Status: **Architecture frozen; final corrections incorporated
26 December 2026. Ready for Ashish's design approval, then Phase 1
technical specification. Design approval is not permission to start
live trading or build everything at once, and no coding is authorised
by this document. The platform earns any quality rating through
implementation evidence and testing, not this document.**
Supersedes: Design V1 (26 December 2026). Section 2 records which V1
directions were carried forward in substance and which contradictions
were resolved; it does not claim V1's exact historical wording or every
decision was preserved verbatim.

## 1. Purpose

IWM$ is a private, personal, AI-powered Indian market
intelligence and trading platform owned and controlled by Ashish.

It is **not a stock prediction bot**. It is a market intelligence system
that happens to generate trades. Its advantage must come from:

1. Identifying market regimes and knowing which strategies suit them.
2. Finding opportunities across sectors, not only familiar names.
3. Distinguishing genuine momentum from noise.
4. Quantifying risk before every trade.
5. Recognising when doing nothing is the best decision.
6. Learning from every executed and skipped opportunity.

The goal is not the biggest platform possible. The goal is a dependable,
intelligent, private system that makes better-informed decisions while
protecting capital.

## 2. V1 review: preserved, corrected, resolved

### Preserved from V1

- Private-only product; no public SaaS, subscriptions or data redistribution.
- All trade types designed together: equity intraday/swing/positional/
  investing, indices, futures, options, ETFs; MCX/currency architecturally
  ready for later.
- Upstox as initial primary data provider, Angel One backup, FYERS where
  its historical F&O coverage helps.
- Strict initial stop-loss, strategy-tested trailing stop-loss, position
  sizing from risk, daily/weekly limits, kill switch.
- Paper trading and empirical validation before real capital.
- Institutional dark terminal UI; Command Centre answering what is
  happening, where opportunities are, and what the risk is.

### Contradictions and gaps in V1, resolved in V2

1. **Approval status:** V1 said both "approved" and "build on go-ahead",
   while defaults were still proposed. V2 status is unambiguous: draft for
   review; nothing is built until Ashish approves V2 and a phase.
2. **Premature stack:** V1 fixed Python/FastAPI/Next.js/Postgres/Redis/cloud.
   V2 is local-first and technology-agnostic; stack selection is a later,
   evidence-based decision (Section 5).
3. **Cloud vs private:** V1 assumed a small cloud VM. V2 defaults to local
   machine/private server, with migration of selected services possible.
4. **Hardcoded regulation:** V1 stated static IP, daily 2FA and order-rate
   limits as fixed rules. V2 treats these as requirements to verify with
   the broker/exchange at execution time (Section 13).
5. **Single risk engine:** V1 merged strategy risk and execution safety.
   V2 separates Strategy Risk Engine and Independent Execution Risk
   Guardian (Section 10).
6. **Score conflation:** V1 ranked by a single expectancy score. V2 keeps
   ranking score, probability and risk metrics separate and explained.
7. **Free-data assumptions:** V1 implied broad free history. V2 designs
   around actual provider entitlements recorded in a registry (Section 6).
8. **Missing layers:** regime/sector/opportunity/portfolio intelligence,
   event/news verification, data lineage, model accountability and
   reconciliation were thin in V1; they are first-class in V2.

## 3. Core philosophy (confirmed)

- Strictly private and personal. No public signup, subscriptions,
  commercial SaaS features or public data redistribution.
- Functions: market intelligence, research, analysis, opportunity
  discovery, risk management, paper trading, and eventually supervised
  execution only.
- Priorities in order: capital preservation, disciplined decisions,
  measurable performance, realistic returns.
- Never promise guaranteed returns. AI output is probabilistic evidence,
  never fact. Deterministic calculations and statistics are the foundation;
  AI interprets and explains, it does not replace reliable calculation.
- Optimise risk-adjusted expectancy after brokerage, taxes, slippage,
  spreads and all other trading costs — not headline accuracy.
- No-trade is a first-class decision with the same logging and review as
  a taken trade.
- This is a personal research and decision-support system, not financial
  advice to anyone.

## 4. Decision taxonomy

### Confirmed decisions

- Private, personal, local-first, self-hosted wherever practical.
- Market-intelligence framing (Section 1); phased development.
- Provider-agnostic data layer; Upstox initial primary, Angel One backup,
  FYERS considered for historical F&O.
- Two-layer risk architecture; initial SL never widened; kill switch.
- Paper trading and validation gates before live execution; Ashish's
  explicit approval required for any live order capability.
- Initial risk settings retained from V1 (Section 10.3) as starting
  parameters for paper trading, subject to empirical review.

### Proposed decisions (need Ashish's approval)

- Breach behaviour details (Section 10.3). The 3% aggregate open-risk
  cap and 40% sector/correlation limit are specified precisely in
  Section 10.3 per Amendment 2.
- Alert channel order: in-platform first, Telegram second.
- Universe defaults: NIFTY 500 scanning, F&O stocks, major indices.
- UI accent: restrained Matrix-green with conventional red/green market
  colours (Section 14).

### Unresolved decisions (deliberately open)

- Technology stack, languages, frameworks, databases, charting library.
- Local hardware target and whether any service later moves to a private
  server.
- Upstox/Angel One/FYERS account status and exact current entitlements.
- Which strategies graduate from research to paper to supervised live.
- Live capital amount (separate from paper capital) if readiness is met.

## 5. Local-first functional architecture

Technology is **not finalised**. This section defines what must exist,
how it connects, and what it must guarantee. Stack selection happens in
Phase 1 by comparing options on local performance, reliability,
maintainability, cost and hardware needs.

### 5.1 Deployment principles

- Complete platform runs locally on Ashish's machine or private server.
- Containerised deployment (Docker/Compose-style) is an option, not a
  commitment; equivalent isolation is acceptable.
- Databases, AI inference, analytics and application services local
  wherever practical. Internet only for market feeds, broker APIs and
  explicitly approved integrations (e.g. alert delivery).
- Persistent local storage, automated backups, tested restoration.
- Modular services, independently replaceable/upgradable, with versioned
  internal interfaces. Selected services may later move to a private
  server without redesign.
- No enterprise infrastructure a personal platform does not need: no
  Kubernetes, no multi-region, no public load balancing by default.

### 5.2 Service boundaries (functional, not technological)

1. **Provider Adapters** — one per data/broker provider behind a common
   interface; translate provider formats, enforce rate limits, report
   entitlement and feed health.
2. **Ingestion Service** — ticks, quotes, candles, option-chain snapshots,
   instrument master, corporate actions, events; reconnect/backfill.
3. **Data Platform** — Raw Data Vault, Normalisation, Quality, Historical
   Store, Feature Store, Lineage, Entitlement Registry (Section 6).
4. **Intelligence Services** — regime, sector rotation, scanners,
   opportunity ranking, portfolio risk, event/news (Sections 7–9).
5. **AI/Quant Services** — model training/inference, research centre,
   backtesting, replay (Sections 8, 11).
6. **Risk Services** — Strategy Risk Engine and Independent Execution
   Risk Guardian as separate deployable units (Section 10).
7. **Trading Services** — paper engine; later supervised execution and
   broker reconciliation (Sections 12–13).
8. **Application Service** — API and real-time fan-out to the terminal UI;
   authentication/authorisation; audit logging.
9. **Operations** — scheduler, backups, monitoring, alerting, health.

### 5.3 Architecture and data flow

```
                 INTERNET (only where necessary)
   Upstox feed/API   Angel One API   FYERS API   Event/news sources
          \               |              /              /
           +---- Provider Adapters (rate limits, entitlements) ----+
                                  |
                          Ingestion Service
                                  |
        +-------------------------+-------------------------+
        | Raw Data Vault -> Normalisation -> Quality Engine |
        | Historical Store | Feature Store | Lineage        |
        +-------------------------+-------------------------+
                                  |
     Regime | Sector Rotation | Scanners | Events/News | Fundamentals
                                  |
                    Opportunity Intelligence Engine
                    (TRADE / WATCH / SKIP, explained)
                                  |
              Strategy Risk Engine (sizing, SL, trailing)
                                  |
              Execution Risk Guardian (independent, veto)
                                  |
                    +-------------+-------------+
                    |                           |
              Paper Engine            Supervised Execution
              (simulated fills)       (locked; broker recon)
                    |                           |
                    +-------------+-------------+
                                  |
                          Journal / Analytics
                    Application Service -> Terminal UI (local)
                    Alerts (in-platform; approved external channels)
```

Order-path rule (Amendment 1): **Opportunity → Strategy Risk Engine →
Execution Risk Guardian → Paper Engine OR Supervised Execution.** The
two destinations are parallel; both are validated by the same Strategy
Risk Engine and the same Execution Risk Guardian rules. Paper trading
is therefore a true rehearsal of the live risk path, not a shortcut.

Paper/live isolation (final refinement 1): **paper mode operates
independently and never depends on live execution approval or broker
execution credentials.** Live execution remains technically disabled —
adapter not enabled, credentials not loaded — until separately
authorised under Sections 13/15. The same risk rules are reused for
both paths, but the paper and live execution adapters are isolated so
a paper order can never reach a broker and a live order can never be
silently simulated.

Data-flow rules:

- Raw data is immutable once stored; corrections create new versions.
- Every derived value can be traced to raw inputs via lineage.
- Intelligence reads only quality-passed, point-in-time-correct data.
- No path exists from news/AI interpretation directly to an order.
- Every order **routed through the platform** passes through the
  Execution Risk Guardian, including platform one-click orders.
  Orders Ashish places directly through an external broker interface are
  outside platform control; the Guardian cannot enforce controls on
  them, though reconciliation should detect and journal them in live mode.

### 5.4 Resource and reliability requirements (to size in Phase 1)

- Market-hours ingestion without tick loss for subscribed instruments;
  graceful degradation (reduced subscription set) rather than failure.
- UI responsive during scanning/backtesting; heavy jobs isolated from
  live ingestion and risk services.
- Storage growth modelled before build: ticks (subscribed set), 1-minute
  candles (universe), option-chain snapshots, backtest artefacts.
- Recovery objectives defined per environment; backups tested, not assumed.

## 6. Data architecture and integrity

### 6.1 Components

- **Raw Data Vault:** provider payloads stored as received, with provider,
  instrument, exchange timestamp, receipt timestamp and ingestion batch.
- **Normalisation Engine:** common instrument identity, timezone (IST),
  price/volume units, corporate-action handling, symbol mapping across
  providers; original values retained.
- **Data Quality Engine:** gaps, stale feeds, duplicates, out-of-order
  ticks, impossible prices, missing fields; quality flags travel with data.
- **Historical Data Store:** candles (1m base; 3/5/15/30/60m, daily,
  weekly aggregates), option-chain snapshots recorded by the platform,
  index constituents history, fundamentals/events history.
- **Feature Store:** versioned feature definitions computed identically
  for research, backtest, paper and live; point-in-time correctness.
- **Data Lineage:** every feature/signal/backtest result traceable to raw
  inputs, code version and parameters.
- **Data Entitlement Registry:** per provider — what data is actually
  entitled, limits, history depth, cost, terms, last verified date.
  Design assumes nothing beyond registered entitlements; in particular,
  no unlimited free historical or expired-derivatives data is assumed.
  Private use does not automatically permit indefinite storage or every
  use: provider data storage, historical retention, derived-data usage
  and backup policies must comply with applicable provider agreements
  and exchange/data licensing terms, and the Registry must record these
  restrictions with retention/deletion rules enforced by the platform.

### 6.2 Integrity rules

- Source and timestamp retained wherever possible.
- Missing/unavailable data is explicit (null + reason), never silently 0.
- Lookahead bias prevented by point-in-time features and event timestamps
  (information usable only from when it was knowable).
- Survivorship bias prevented by historical index constituents and
  delisted-instrument retention where data permits; gaps disclosed.
- Corporate actions applied consistently with adjustment audit trail.
- Provider-agnostic internal model; Upstox initial primary, Angel One
  backup/cross-check, FYERS where historical F&O coverage is useful.
- Option-chain history is built by recording snapshots from day one,
  because free feeds do not supply historical chains.

### 6.3 Provider health and failover policy (Amendment 4)

A configured backup provider is not automatically a trusted backup.

- Continuous health checks per provider: connection state, heartbeat,
  tick staleness, timestamp consistency (exchange vs receipt vs local
  clock), sequence gaps and price divergence vs other sources.
- Failover to Angel One (or any backup) only after instrument mapping
  and data quality are validated for the affected instruments; the
  switch, reason and validation result are audit-logged and shown in UI.
- During unvalidated failover, affected instruments are marked degraded;
  scanners/opportunities using them are labelled, not silently trusted.
- **New trades are blocked when feed integrity cannot be established.**
  Existing positions continue to be monitored on the best validated
  source, with alerts; risk exits are never based on stale prices.
- Failback to the primary provider follows the same validation, to
  avoid flapping between sources.
- Provider switching must not create synthetic price jumps or mix
  incompatible price streams within a candle. On switch, the feed is
  re-baselined (new candle/segment boundary marked with provider
  provenance), continuity against the prior source is validated within
  tolerance, and new signals/orders for affected instruments resume
  only after continuity is established.

## 7. Market intelligence

### 7.1 Market Regime Intelligence

- Classify trending, sideways, volatile and transitional regimes per
  index/market, with confidence and the evidence behind the label.
- Track volatility (India VIX, realised vol), breadth (advance/decline,
  % above moving averages, new highs/lows), momentum and
  risk-on/risk-off conditions.
- Map regimes to strategy suitability: which strategies are enabled,
  reduced or disabled in each regime, based on regime-specific evidence.
- Regime output informs opportunity ranking and sizing context, but can
  never override the independent risk layers.

### 7.2 Sector Rotation Intelligence

- Sector performance vs NIFTY; leading, improving, weakening and lagging
  sectors; relative strength across multiple timeframes.
- Capital rotation, sector momentum and participation (breadth within
  sector, volume, delivery where available).
- Direct link from sector strength to stock opportunities: stocks in
  leading sectors get context; strong stocks in weakening sectors are
  flagged as fighting the tape.

### 7.3 Scanners (inputs to opportunity intelligence)

- Intraday: momentum, breakout, volume spike, VWAP reclaim, opening
  range, relative strength, gap plays, liquidity/circuit filters.
- Swing/positional: trend, pullback, consolidation breakout, RS leaders,
  delivery spikes, earnings momentum.
- F&O: OI buildup classification, IV rank/percentile, PCR extremes,
  futures basis/rollover.
- Fundamental: valuation, ROE/ROCE, debt, growth, promoter pledge,
  quality scores — context, not standalone trade triggers.
- Charting/TA: multi-timeframe charts, standard indicator set, drawings,
  auto support/resistance and pattern detection, replay.

### 7.4 Opportunity Intelligence Engine

Unified ranking of every candidate considering: regime compatibility,
sector strength, technical structure, volume/liquidity, fundamental and
event context, AI probability and confidence, risk/reward, and current
portfolio exposure.

Every opportunity is classified **TRADE, WATCH or SKIP**, with:

- **Ranking score** (relative attractiveness vs other candidates),
- **Probability** (estimated likelihood of a defined outcome over a
  specified horizon, e.g. reaching +1.5R before −1R within 10 sessions),
- **Confidence** (reliability of that probability estimate, based on
  sample size, calibration quality and model stability),
- **Risk metrics** (entry, strict SL, trailing rule, quantity, max loss ₹,
  R:R, correlation/sector impact),
kept as separate, visible quantities — never merged into one opaque
number. **Probability and confidence are different things (Amendment 5):**
a model reporting 75% probability does not automatically have high
confidence; a 75% estimate from 40 samples in an unstable regime is weak
evidence, while 58% from 5,000 well-calibrated samples may be strong.
TRADE classification requires both adequate probability and adequate
confidence. Each classification carries a plain-language explanation of
the factors for and against, and what would change the classification.

### 7.5 Portfolio Risk Intelligence

- Aggregate open risk (sum of max loss to SL), sector and correlated-stock
  concentration, gross/net exposure, margin utilisation.
- Options: net delta and other Greeks, premium at risk, expiry exposure.
- Stress tests: market falls, volatility spikes, sector declines,
  correlated gaps, IV changes; estimated loss per scenario in ₹ and %.

### 7.6 Options and futures intelligence

- Live option chain: LTP, bid/ask, volume, OI/change in OI, IV, Greeks,
  PCR, max pain, IV rank/percentile/skew, ATM straddle.
- Strategy builder: standard templates plus custom multi-leg; payoff,
  breakevens, max profit/loss, probability of profit, margin.
- What-if simulator (price/time/IV); adjustment analysis.
- Futures: basis, rollover, OI buildup, cost of carry. Expiry dashboard.

## 8. AI and quantitative research

### 8.1 Separate intelligence components

Distinct models/methods, each validated on its own merits:
regime classification; directional prediction; volatility prediction;
opportunity ranking; anomaly detection; portfolio risk analysis.
No single model is trusted across all problems, trade types or timeframes.

### 8.2 Model accountability

- Every prediction recorded: timestamp, model version, inputs/features
  version, probability, confidence, forecast horizon, regime at
  prediction time. Probability and confidence are stored, displayed and
  evaluated separately (Amendment 5).
- Predictions compared with actual outcomes; calibration, accuracy and
  expectancy measured overall and by regime, sector and setup type.
- Drift detection on inputs and performance; alerts and automatic
  demotion rules when a model degrades.
- Model states: research -> validation -> production, with promotion
  criteria and rollback. Production models are frozen versions.
- Lookahead bias and data leakage prevented by point-in-time features,
  purged walk-forward validation and embargo periods where needed.
- Baselines first (deterministic rules/statistics, then conventional ML);
  complex models only if they beat baselines out-of-sample after costs.
- **Explainability and reproducibility:** every TRADE/WATCH/SKIP decision
  must be reproducible from the exact data snapshot, feature versions,
  model version, configuration and risk rules used at decision time.
  The stored decision record must let Ashish replay why the platform
  recommended, watched or skipped any opportunity, with the explanation
  shown at the time preserved alongside.

### 8.3 Quantitative Research Centre

- Strategy discovery and hypothesis testing with recorded hypotheses.
- Sector- and regime-based performance analysis; event studies.
- Unusual volume/volatility detection; FII/DII and cross-asset analysis.
- Strategy performance comparison under identical cost/risk assumptions.
- Findings graduate to Strategy Lab only with documented evidence.

## 9. Market events and news intelligence

- Coverage: RBI announcements, Union Budget, inflation/GDP releases, Fed
  decisions, earnings and corporate announcements, regulatory changes,
  index rebalancing, major global/domestic events.
- Every item carries source, timestamp and verification status.
- Three clearly separated layers: **verified information**, **reported
  information**, and **AI-generated interpretation** — labelled in UI,
  storage and alerts.
- Event risk feeds regime/opportunity context (e.g. reduced size or
  WATCH-only around binary events, per strategy rules).
- News or AI interpretation must never directly trigger an order.

## 10. Risk management — non-negotiable

### 10.1 Two independent layers

**Strategy Risk Engine** (per strategy/trade):

- Position sizing, initial stop-loss, trailing stop-loss, risk/reward,
  strategy-specific rules (time stop, partial booking, expiry rules).

**Independent Execution Risk Guardian** (platform-wide, veto power):

- Daily/weekly loss limits, maximum exposure, margin checks, stale-feed
  detection, duplicate-order prevention, slippage limits, kill switch,
  order validation and broker reconciliation.
- The Guardian can reject any **platform-routed** order regardless of
  AI/strategy/user one-click intent. Its rules cannot be edited from
  the trading UI; changes require a deliberate settings flow and are
  audit-logged.
- **Execution boundary (Amendment 6):** the Guardian enforces controls
  only on orders routed through the platform. Orders placed directly
  through an external broker app/website cannot be controlled or
  blocked by the platform; in live mode they are detected via
  reconciliation, journalled, and counted toward exposure/limits, and
  Ashish is alerted that they bypassed platform controls.

### 10.2 Stop-loss rules

- Initial SL set before entry (ATR/structure based per strategy), never
  widened to accommodate a losing position. No exceptions, no averaging
  down to rescue a trade.
- Trailing SL: activation and movement are strategy-dependent,
  backtested per strategy and documented (e.g. breakeven-plus-costs at
  +1R, ATR/structure trail thereafter, partial booking rules).
- SL price is not a guaranteed fill: gap, circuit and liquidity risk are
  quantified in the trade plan and stress tests.

### 10.3 Initial risk settings (retained from V1; definitions added)

- **Paper capital ₹5,00,000:** starting paper equity. Equity thereafter =
  cash + mark-to-market of open positions − estimated exit costs.
- **Risk per trade 0.75%:** maximum planned loss to initial SL including
  estimated costs = 0.75% of current equity (₹3,750 at start).
  Quantity = floor(risk amount / (entry − SL + per-unit cost allowance)),
  then capped by margin, liquidity, lot size and concentration limits.
- **Daily loss limit 2%:** realised + unrealised loss vs start-of-day
  equity, including costs (₹10,000 at start).
- **Weekly loss limit 5%:** same basis vs start-of-week equity
  (₹25,000 at start).
- **Maximum open positions 5:** across all strategies combined.
- **Aggregate open-risk cap 3% (Amendment 2):** 3% of current equity is
  the **maximum permitted modelled conservative liquidation-risk
  estimate**, not a guaranteed maximum loss. It is calculated as the
  sum across all open positions of conservative estimated liquidation
  loss, including transaction costs, liquidity/spread impact, gap risk
  and derivatives-specific nonlinear exposure — not merely remaining
  loss to current SL. Actual losses can exceed the estimate (gaps,
  circuits, illiquidity, execution failure). The platform separately
  reports: base-case estimated liquidation loss; stressed liquidation
  loss; severe gap/circuit scenario loss; and unquantifiable or
  insufficiently modelled exposure. New orders are blocked if estimated
  risk would breach the 3% cap, and severe-scenario exposure has its
  own approval threshold (set in Phase 1) above which new orders are
  blocked or require Ashish's explicit override. For options,
  delta-adjusted risk alone is insufficient: stress scenarios must
  account for gamma, vega and expiry effects.
- **Maximum correlated/sector exposure 40% of risk budget:** no sector
  or correlated cluster may exceed 40% of the 3% aggregate cap
  (i.e. 1.2% of equity) in planned SL risk. Exposure is calculated
  across combined positions **including derivatives**, using
  **stressed underlying-equivalent loss** — for options this includes
  gamma, vega, theta and expiry nonlinear effects under stress
  scenarios, not delta-adjusted exposure alone, which can materially
  understate exposure in a sharp move; futures use full risk-to-SL
  under the same stress assumptions. Never by simply counting positions.
  Correlated exposure is assessed across **overlapping** sector and
  correlation clusters: a position contributing to multiple clusters is
  counted in each relevant cluster assessment (so overlapping clusters
  cannot each silently consume 40%), without double-counting it in the
  overall portfolio-risk total.
- **Risk recalculation:** open risk is recalculated on every equity
  change, price update relevant to SL distance, and SL movement.
  When trailing SL moves in favour, freed risk becomes available only
  after the new SL is confirmed active; when equity falls, caps shrink
  immediately for new trades (existing positions are not force-closed
  solely by cap shrinkage, but no additions are allowed and breach
  behaviour below applies if loss limits are hit).
- **Breach behaviour (proposed):** on daily breach — no new entries,
  pending entry orders cancelled, existing positions managed only toward
  exit (SL/trailing/target/time stop continue; no additions, no widening);
  Ashish alerted immediately with square-off option. On weekly breach —
  same, plus no new trades for the rest of the week and a mandatory
  review before resuming; derivatives positions reduced/closed if stress
  tests show loss beyond the weekly limit is plausible.
- **Risk-definition precision (Phase 1 risk-engine specification must
  define):** position-sizing formulae for both long and short positions;
  treatment of transaction costs, slippage allowance, tick-size rounding
  and lot-size rounding (always rounding toward less risk); trading-day
  and trading-week reset boundaries from the exchange session calendar;
  effect of deposits, withdrawals and cash adjustments on daily/weekly
  equity baselines (cash flows must not mask trading losses); and
  whether a multi-leg options strategy counts as one open position
  (proposed: one strategy position for the count limit, with each leg
  fully counted in risk, margin and Greeks).

### 10.4 Derivatives-specific controls

- Lot-size-aware sizing; premium-at-risk cap for option buying; defined
  max loss required for spreads; naked short options disabled unless a
  specific strategy, margin model and Ashish approval exist.
- Greeks limits (net delta, theta, vega), IV-regime rules, expiry-day
  rules, assignment/exercise awareness, margin utilisation cap,
  nonlinear payoff stress tests before entry.

## 11. Backtesting and strategy validation

Strategy Lab requirements:

- Realistic costs: brokerage, STT and other taxes, exchange/SEBI charges,
  GST; slippage and bid/ask spreads where data permits.
- Liquidity constraints, partial fills, circuit limits, execution
  restrictions, corporate actions.
- Historical index constituents (survivorship-bias control) and
  point-in-time features only.
- Walk-forward validation, Monte Carlo simulation, parameter sensitivity,
  regime-specific performance, drawdown and R-multiple analysis.
- Reproducible versions: strategy code/parameters, data snapshot, feature
  versions and cost model recorded with every result.
- No-code builder and code strategies run through the same engine used
  for paper and (later) supervised execution.
- Replay simulator for past sessions, including options premium/Greeks
  from recorded snapshots where available.
- A strategy is not "successful" because it fits history: it must show
  out-of-sample expectancy after costs, across regimes, with acceptable
  drawdown and enough samples (Section 15).

## 12. Paper trading, journal and learning loop

- Paper engine on live data with simulated fills (slippage, partials,
  latency assumptions documented), identical risk layers to live mode.
- Auto-journal for every opportunity: classification, explanation,
  probability, plan, taken/skipped and why, SL/trailing history, exit
  reason, outcome in R and ₹, model/strategy versions, mistake tags.
- Skipped opportunities tracked to outcome to test whether SKIP/WATCH
  decisions add value.
- Analytics: expectancy, win rate, profit factor, drawdown, calibration,
  performance by regime/sector/setup/time, best/worst decisions.
- Pre-market brief and post-market review; weekly performance review.
- Alerts: price, indicator, scanner, OI/IV, event, risk/SL events;
  in-platform first, approved external channels second.

## 13. Compliance and live execution

- Live execution stays locked until technical, broker and regulatory
  requirements are verified at that time. Requirements such as static
  IP, 2FA frequency and order-rate limits are **verified then**, not
  hardcoded now as universal rules.
- Clearly separated modes: (a) personal research and alerts,
  (b) manual order placement by Ashish, (c) broker API integration,
  (d) self-developed automated execution. Each mode has its own
  approvals and safeguards.
- Progression: paper -> supervised execution (system proposes, Ashish
  confirms each order) -> only then any consideration of fuller
  automation, with separate approval.
- **Supervised order flow — two validations:** an order proposal, user
  confirmation, broker submission and broker acknowledgement are four
  distinct, separately logged events. The Guardian validates initially
  before presenting the proposed order, and again **immediately before
  broker submission after Ashish confirms**, because price, margin,
  available capital and portfolio risk may have changed during the
  confirmation delay. If risk assumptions are no longer valid at final
  validation, the order is rejected and re-proposed, never submitted
  on stale assumptions. Acknowledgement is reconciled, not assumed.
- No live order placement without Ashish's explicit approval.
- Private personal use only; nothing in the design supports public
  signals, subscriptions or third-party algo deployment.

## 14. Reliability, security and operations

- Separate environments: development, research, paper trading,
  live execution — isolated data, credentials and risk settings.
- Secure authentication with 2FA; encrypted broker credentials/API
  tokens; secrets outside source code; least-privilege service access.
- No publicly exposed database or cache interfaces; local network
  exposure minimised and documented.
- Automated backups with tested restoration; recovery procedures for
  machine failure during market hours.
- Audit logs for important actions/decisions: logins, settings/risk
  changes, classifications, orders, cancellations, Guardian rejections.
- Feed monitoring: heartbeat, staleness, reconnect with backoff, backfill,
  visible degraded-mode state; trading blocked on stale data.
- Broker/order reconciliation: platform state vs broker state checked
  continuously in live mode; duplicate-order protection via idempotency.
- Uncertain order status handled explicitly: a cancellation request is
  never assumed successful; actual broker state is reconciled before
  further action. Failed/partial operations have defined recovery paths.
- **Market-session state manager (Amendment 7):** a single authoritative
  component tracks exchange session state — pre-market, market open,
  continuous trading, closing session, post-market, holidays and special
  trading sessions (e.g. Muhurat, Budget-day or mock sessions) — per
  exchange/segment where they differ. Scanner timing, order permissions,
  data validation expectations, strategy activation and alert behaviour
  all read session state from this manager rather than assuming clock
  times. Session calendar is data, updated and verified, not hardcoded
  logic; unexpected session states fail safe (no new trades).

## 15. Live trading readiness

Live trading remains disabled until evidence, not enthusiasm, supports it:

- Positive out-of-sample expectancy after all costs.
- Performance demonstrated across different market regimes.
- Properly calibrated probabilities (predicted vs actual, by regime).
- Sufficient trade samples for statistical meaning.
- Acceptable drawdown vs pre-agreed limits.
- Proven stop-loss and trailing-stop behaviour on live paper data.
- Tested kill switch (paper first, then supervised live drills).
- Reliable broker reconciliation, including failure/uncertainty cases.
- Review of both taken and skipped opportunities.
- At least 4–6 weeks of paper trading as an initial observation period —
  necessary, not automatic proof of readiness.
- Final approval for live trading always comes from Ashish, in writing
  in the decision log, with live capital and limits stated.

## 16. UI and user experience

- Professional institutional trading terminal: dark, clean, data-dense
  without clutter; responsive desktop and mobile.
- Restrained Matrix-green accents; conventional red/green reserved for
  market direction/P&L so colour meaning stays unambiguous.
- Actionable intelligence first; charts, tables, filters and drill-downs
  with keyboard shortcuts; confidence and risk always visible.
- Command Centre answers at a glance: What is happening in the market?
  Which sectors lead/weaken? Where are the best opportunities? What is
  the risk? What to watch, trade or avoid? How is the portfolio doing?
- Screens: Command Centre; Regime & Sectors; Scanner/Opportunities;
  Instrument Detail; Options & Futures Desk; Strategy Lab & Research
  Centre; Paper Trading; Portfolio & Journal; AI/Model Accountability;
  Events/News; Settings & System Health. Execution screen exists only
  when unlocked under Sections 13/15.
- Verified vs reported vs AI-interpreted information labelled everywhere.

## 17. Development roadmap

Rule: a phase is complete only when its functional and technical
acceptance criteria pass — never merely because its UI exists.
**Calendar duration alone does not establish readiness:** milestones
such as two weeks of daily use or four weeks of logged classifications
also require sufficient market sessions, data quality, coverage and
representative observations. If the required evidence is unavailable
(e.g. holidays, feed outages, one-regime markets), the phase remains
incomplete regardless of elapsed time.

### Phase 1 — Architecture and technical specification

- Scope: stack comparison/selection, service contracts, data model,
  hardware sizing, security design, entitlement verification.
  Phase 1 specification must also cover: technology/database comparison;
  local hardware benchmarks; data contracts and database schema;
  risk-engine mathematical specifications (Section 10.3 precision list,
  severe-scenario threshold); security and recovery architecture
  including explicit RPO/RTO targets per environment and a threat model
  (local machine compromise, stolen broker tokens, malicious
  dependencies, unauthorised local access); independent alert delivery
  when the primary application/local machine is unavailable; provider
  entitlement verification; performance and acceptance benchmarks.
- **Local hardware decision gate (Amendment 3):** Phase 1 defines two
  deployment profiles from workload benchmarks, without prescribing
  hardware in advance: (a) *minimum viable local setup* — core data
  ingestion, database, dashboard and baseline analytics; (b)
  *recommended setup* — larger universes, heavier backtesting and local
  AI inference. Ashish chooses the profile; the design must run
  acceptably on (a) and scale to (b) without redesign.
- **Captured final-review requirements for Phase 1 (no V2 rewrite):**
  (A) Define non-overridable safety invariants — hard conditions such
  as stale market data, unknown broker order status or unverified
  exposure can never be bypassed by an ordinary trading override;
  Ashish may change risk policy only through a deliberate, audited
  settings process, distinct from overriding a strategy/concentration
  threshold. (B) Unknown, manually placed or unmatched broker positions
  are treated as real portfolio exposure; new platform orders remain
  blocked until the discrepancy is reconciled or explicitly resolved
  through an audited procedure. (C) Paper-period acceptance depends on
  representative observations, sufficient trades and regime coverage,
  not elapsed time alone (4–6 weeks may be one quiet regime).
  (D) Guardian failure behaviour: fail closed — if the Guardian crashes,
  is unreachable or returns an uncertain result, no new platform orders;
  timeout/failure is never interpreted as approval. (E) Paper/live
  consistency: shared logical risk policy, but isolated execution
  contexts, credentials, state and adapters; each context independently
  validates its own orders so the Guardian never makes paper trading
  depend on live broker infrastructure. Settled in Phase 1 service
  contracts.
- **Final 10/10 checklist captured for Phase 1 specification (V2 not
  reopened):** (1) Guardian mathematically enforceable — maximum price
  deviation from approved proposal, maximum slippage, minimum liquidity,
  proposal expiry/revalidation, duplicate/idempotency protection, and
  missing/uncertain validation input means rejection, never approval.
  (2) Stop, Cancel and Liquidate as three separate actions: kill switch
  prevents new orders and does not automatically liquidate; cancellation
  verifies actual broker-side status; liquidation only via separately
  authorised emergency procedure. (3) Broker reconciliation as a formal
  state machine tracking open positions, pending, partially filled,
  rejected/cancelled and unknown/manual orders; unknown exposure blocks
  new orders until reconciled/resolved via audited process.
  (4) Every paper/live execution reproducible: risk-policy, strategy,
  model, feature and configuration versions, market-data snapshot,
  Guardian validation result, approved proposal and final submitted
  order preserved. (5) Failure-test matrix proving resilience:
  internet disconnect (no new orders; recovery + reconciliation),
  broker API unavailable (no assumed success), local crash (recovery
  without duplicates), stale data (trading blocked), Guardian crash
  (fail closed), database unavailable (no unverified execution),
  uncertain cancellation (verify broker state first). Documenting
  resilience is not proving it. (6) Measurable acceptance per phase:
  deliverable, objective pass/fail criteria, test evidence, known
  limitations, explicit approval before proceeding — e.g. Phase 2
  passes on ingestion/integrity/recovery/backfill/lineage thresholds,
  not because a dashboard displays data. Goal: a system that knows
  when it should not trade and cannot accidentally trade when unsafe.
  Design quality does not imply trading performance.
- 26 Dec 2026: Platform named **IWM$** by Ashish.
- Dependencies: V2 approval. Deliverables: tech spec, decision log,
  provider entitlement registry v1, environment plan.
- Acceptance: every V2 service has an interface contract; stack choice
  justified on local performance/reliability/maintainability/cost.
- Testing: prototype ingestion benchmark on target hardware.
- Limitations: no trading functionality. Completion: Ashish approves spec.

### Phase 2 — Local data foundation and market-data integration

- Scope: provider adapters (Upstox first), Raw Vault, normalisation,
  quality engine, historical store, instrument master, backups.
- Dependencies: Phase 1; provider account/API access.
- Deliverables: live + historical ingestion, option-chain recorder,
  feed-health monitoring, restore-tested backups.
- Acceptance: full market session ingested with quality report; gaps
  detected/backfilled; missing data never stored as zero; restore works.
- Testing: reconnect, stale-feed, duplicate/out-of-order, rate-limit tests.
- Limitations: entitlements bound history depth. Completion: one clean
  week of ingestion with lineage on sampled records.

### Phase 3 — Market intelligence terminal and dashboards

- Scope: Command Centre, regime intelligence v1, charts/TA, watchlists,
  breadth/volatility dashboards, auth/2FA, audit log.
- Dependencies: Phase 2. Deliverables: usable daily terminal.
- Acceptance: regime label with evidence; stale data visibly flagged;
  responsive UI; no unauthenticated access.
- Testing: UI performance under live feed; auth/session tests.
- Limitations: regime rules deterministic v1. Completion: Ashish uses it
  daily for market review for two weeks.

### Phase 4 — Scanner, sector rotation and opportunity intelligence

- Scope: sector rotation, scanners, Opportunity Engine with
  TRADE/WATCH/SKIP, separate score/probability/risk, explanations.
- Dependencies: Phases 2–3. Deliverables: ranked explained opportunities.
- Acceptance: every candidate classified with reasons; skipped outcomes
  logged; ranking reproducible from stored inputs.
- Testing: point-in-time replay checks; explanation accuracy sampling.
- Limitations: probabilities may be rule-based until models validate.
- Completion: four weeks of logged classifications ready for review.

### Phase 5 — Risk engine and paper trading

- Scope: Strategy Risk Engine, Execution Risk Guardian (paper mode),
  paper engine, journal, alerts, portfolio risk intelligence, stress tests.
- Dependencies: Phase 4. Deliverables: end-to-end paper trading.
- Acceptance: SL never widened in tests; limits breach behaviour proven;
  kill switch works; journal captures 100% of opportunities/trades.
- Testing: breach simulations, gap/circuit scenarios, duplicate orders.
- Limitations: simulated fills approximate reality. Completion: paper
  trading running under Section 10.3 settings.

### Phase 6 — Strategy Lab and quantitative research

- Scope: backtesting, walk-forward/Monte Carlo, replay, Research Centre,
  model accountability, feature store hardening.
- Dependencies: Phases 2, 5. Deliverables: validated strategy pipeline.
- Acceptance: backtest/live feature parity; costs/slippage/survivorship
  controls demonstrated; reproducible results; calibration reports.
- Testing: lookahead/leakage audits; known-answer backtests.
- Limitations: historical options data bounded by entitlements/recordings.
- Completion: at least one strategy completes full validation reporting.

### Phase 7 — Options and futures intelligence

- Scope: chain/Greeks analytics, strategy builder/payoff, futures/OI,
  derivatives risk controls, volatility models.
- Dependencies: Phases 2, 5, 6. Deliverables: derivatives desk in paper mode.
- Acceptance: Greeks/payoff verified against independent calculation;
  derivatives limits enforced by Guardian in paper tests.
- Testing: expiry, IV shock, margin and assignment scenarios.
- Limitations: expired-contract history per entitlement registry.
- Completion: paper options strategies journalled with full risk metrics.

### Phase 8 — News, events and fundamental intelligence

- Scope: event calendar, verified/reported/AI-interpretation layers,
  fundamentals, FII/DII, earnings context in opportunity engine.
- Dependencies: Phases 3–4. Deliverables: event-aware intelligence.
- Acceptance: every item sourced/timestamped/labelled; no path from
  news/AI interpretation to order exists in tests.
- Testing: misinformation/stale-news handling; event-day behaviour.
- Limitations: source quality varies; verification status shown honestly.
- Completion: one full earnings/event cycle reviewed.

### Phase 9 — Supervised broker execution

- Scope: broker integration, reconciliation, supervised one-click orders,
  compliance verification at that time.
- Dependencies: Section 15 readiness + Ashish's written approval.
- Deliverables: supervised live execution with Guardian veto.
- Acceptance: reconciliation incl. uncertain-status cases; duplicate
  protection; kill-switch drill; every order Ashish-confirmed.
- Testing: sandbox/paper-broker failure drills before real orders.
- Limitations: broker/regulatory requirements as verified then.
- Completion: supervised period reviewed against readiness criteria.

### Phase 10 — Performance optimisation and operational hardening

- Scope: latency/storage optimisation, reliability, backup/recovery
  drills, security review, documentation.
- Dependencies: Phases 2–9 as applicable. Deliverables: hardened platform.
- Acceptance: recovery drill passed; performance budgets met; audit
  review clean. Testing: chaos/failure injection on local services.
- Limitations: personal-scale infrastructure by design.
- Completion: operations runbook approved by Ashish.

## 18. Open items for Ashish's V2 review

1. Approve/revise proposed items: breach behaviour, alert order,
   universe defaults, Matrix-green accent.
2. Confirm local hardware available; final profile chosen at the
   Phase 1 hardware decision gate after benchmarks (Amendment 3).
3. Confirm provider account status (Upstox/Angel One/FYERS).
4. Approve V2, then authorise Phase 1 only.

## 19. Closing principle

Build a dependable, intelligent, private market intelligence system that
protects capital first, explains itself, knows when to do nothing, and
earns the right to trade with real money through evidence.

## 20. Final engineering excellence and production readiness

These requirements strengthen the existing architecture; they do not add
modules, services or enterprise complexity. Technology selection remains
open until Phase 1. Design approval remains separate from implementation
approval and live-trading authorisation.

### 20.1 Failure management and recovery

Formal system state machine:
**Normal → Degraded → Trading Halted → Recovery → Reconciliation → Normal.**
State transitions, triggers and permitted actions are defined per state
and visible in the UI. Documented handling for: internet/market-data
disconnection; local machine crash/restart; broker API unavailability;
stale/inconsistent feeds; uncertain order submission/cancellation;
database/storage failure. No new trades during uncertain states.
Existing positions have documented protection/recovery procedures that
do not assume the local platform remains operational (manual
broker-interface procedures, alerting independent of the trading
process where practical). Broker-side protective orders are relied upon
only where the broker actually supports the required order type and its
behaviour has been verified; they are not a universal substitute for a
recovery procedure.

### 20.2 Advanced portfolio risk

Portfolio risk includes overnight/gap risk; cross-sector and changing
correlation; options gamma, vega, theta and expiry exposure;
conservative liquidation estimates; liquidity/market-impact risk;
margin shortfall and adverse-event scenarios. Risk limits are controls,
not guarantees against losses exceeding those limits, and the UI must
present them that way.

### 20.3 Quantitative evidence standards

Formal evidence required before a strategy graduates between research,
validation, paper and live stages: effective sample size; expectancy
confidence intervals; out-of-sample and walk-forward validation;
multiple-testing/overfitting controls; parameter sensitivity and
robustness; realistic execution/cost assumptions; benchmark comparisons.
Robust evidence is required, not merely attractive historical performance.
Universal numeric thresholds are deliberately not hardcoded in V2,
because strategies and timeframes differ. Instead, **every strategy
must have a documented validation profile before testing begins**,
defining its thresholds and measurement methodology for: sufficient
effective sample size; acceptable expectancy confidence interval;
excessive drawdown; model/strategy deterioration; and automatic
suspension triggers — plus approval criteria for each lifecycle gate.
Thresholds set after seeing results are invalid; changes require a new
validation cycle.

### 20.4 Market data integrity

Explicit data-truth and reconciliation rules: exchange vs receipt
timestamps; clock synchronisation; provider price divergence handling;
missing ticks and candle reconstruction (marked as reconstructed);
instrument mapping conflicts; corporate-action adjustments;
provider-specific quality scoring. Unverified or questionable data must
not silently feed trading decisions; it is flagged, excluded or blocks
trading per Section 6.3.

### 20.5 Strategy lifecycle governance

Controlled lifecycle: **Research → Validation → Paper Trading →
Supervised Live → Production Monitoring**, with defined promotion,
suspension, rollback and retirement criteria at each gate. Performance
deterioration triggers review and, where criteria are met, automatic
suspension without waiting for manual intervention. **Production
monitoring refers to ongoing strategy, model and operational
monitoring; it does not authorise autonomous execution or remove the
requirement for separate live-execution approval.**

### 20.6 Hierarchical safety controls

Independent controls at each level: strategy suspension; model
suspension; instrument-level restrictions; provider-level restrictions;
global new-order kill switch; emergency liquidation procedure.
Emergency liquidation has separately defined authorisation and
safeguards (who can trigger, confirmation, order sequencing, audit),
distinct from the ordinary kill switch.

### 20.7 Operational observability

Platform-health dashboard: feed latency/freshness/missing-data rates;
API rate-limit consumption; database/storage health; model inference
latency; scanner processing performance; order acknowledgement and
reconciliation status; backup/recovery status; local CPU/RAM/GPU
utilisation. The platform must identify and clearly communicate when
its own data, models or infrastructure cannot be trusted, and degrade
or halt accordingly (Section 20.1).

### 20.8 Formal acceptance and sign-off

Every module and phase has measurable pass/fail criteria and documented
evidence covering data integrity, functional correctness, risk
enforcement, performance, security, failure recovery and
reproducibility. No module graduates based solely on UI completion or
elapsed time. Sign-off is recorded in the decision log.

## Appendix A. Revision history

- 26 Dec 2026: V2 drafted from V1 (local-first, two-layer risk, data
  integrity, model accountability, 10-phase roadmap).
- 26 Dec 2026: Seven refinement amendments incorporated: parallel
  Paper/Supervised destinations; precise aggregate/sector risk limits;
  Phase 1 hardware decision gate; validated provider failover;
  probability vs confidence; execution boundary; market-session state
  manager. Stack undecided until Phase 1; not cloud-first by default.
- 26 Dec 2026: Final corrections incorporated and V2 frozen for design
  approval: paper/live adapter isolation; conservative liquidation-loss
  aggregate risk with gamma/vega/expiry stress; overlapping-cluster
  correlation assessment; failover continuity/re-baselining; decision
  reproducibility; data licensing/retention compliance; evidence-based
  (not calendar-based) phase completion. No new modules added.
- 26 Dec 2026: Final engineering excellence and production readiness
  amendments added as Section 20 (failure state machine, advanced
  portfolio risk, quantitative evidence standards, data-truth rules,
  strategy lifecycle governance, hierarchical safety controls,
  operational observability, formal acceptance/sign-off).
- 26 Dec 2026: Final design-review corrections; architecture frozen.
  3% cap defined as modelled estimate with tiered scenario reporting;
  two-stage supervised order validation; stressed underlying-equivalent
  derivatives exposure; risk-definition precision list for Phase 1;
  per-strategy validation profiles; production-monitoring clarification;
  RPO/RTO, threat model and independent alerting captured for Phase 1.
- 26 Dec 2026: Final review (9.9/10 qualitative). V2 frozen; four
  observations and the paper/live Guardian-consistency point captured
  as Phase 1 requirements in Section 17 rather than reopening V2.
  Boundary: design approval → Phase 1 specification → Phase 1 review →
  incremental build with evidence-based acceptance.
- 26 Dec 2026: Final 10/10 checklist captured into Phase 1 requirements
  (enforceable Guardian contract; Stop/Cancel/Liquidate separation;
  reconciliation state machine; execution reproducibility; failure-test
  matrix; measurable phase acceptance). V2 remains frozen.
