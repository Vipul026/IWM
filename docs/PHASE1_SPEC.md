# IWM$ — Phase 1 Technical Specification (Draft)

Platform: **IWM$** — private, personal, local-first market intelligence
platform. Owner: Ashish Bhardwaj.
Date: 27 December 2026. Status: **Draft for Ashish's review.**
Repository: `aaahsheeesh/IWM` (private; access selection pending at time
of drafting — this draft was prepared locally and is not yet pushed).

> **How to read this document.** Every substantive statement is tagged:
> **[APPROVED]** = frozen in Design V2 or approved by Ashish;
> **[RECOMMENDATION]** = proposed by this spec, needs Ashish's sign-off;
> **[OPEN]** = undecided, listed in Section 14. Nothing tagged
> RECOMMENDATION or OPEN is a decision until Ashish approves it in the
> decision log.

## 1. Purpose, scope, non-goals, approval gates

### 1.1 Purpose [APPROVED]

IWM$ is a market intelligence system that happens to generate trades —
not a stock prediction bot (Design V2 §1). Phase 1 turns the frozen
Design V2 architecture into enforceable engineering contracts: service
boundaries, data contracts, risk mathematics, the Execution Risk
Guardian contract, reconciliation and failure behaviour, security and
recovery design, and measurable acceptance criteria. Phase 1 must prove
the architecture *can enforce* what V2 promises, before any trading
functionality is built.

### 1.2 Scope of Phase 1

1. Technology comparison and a justified recommendation (Section 2),
   decided by benchmark evidence, not preference.
2. Service/module contracts and boundaries (Section 3).
3. Canonical data contracts, provider adapters, failover (Section 4).
4. Database schema outline, retention, backup (Section 5).
5. Precise risk mathematics (Section 6).
6. The mathematically enforceable Guardian contract (Section 7).
7. Broker reconciliation state machine (Section 8).
8. Decision/execution reproducibility record (Section 9).
9. Failure state machine and failure-test matrix (Section 10).
10. Security threat model, RPO/RTO, independent alerting, observability
    (Section 11).
11. Paper/live isolation design (Section 12).
12. Measurable acceptance criteria for Phase 1 and outlines for later
    phases (Section 13).
13. Open decisions for Ashish (Section 14).
14. Repository structure and workflow proposal (Section 15).
15. A prototype ingestion benchmark on target hardware (V2 §17 Phase 1
    testing requirement) — benchmark code only, not product code.

### 1.3 Non-goals [APPROVED]

- No trading functionality, signals, or order placement of any kind.
- No broker account connection; no broker credentials requested or stored.
- No public signup, subscriptions, SaaS features, public signals, or
  market-data redistribution. Private, personal use only, never public.
- No enterprise infrastructure: no Kubernetes, multi-region, or public
  load balancing by default (V2 §5.1).
- No guaranteed-return claims anywhere in code, UI, or docs. AI output
  is probabilistic evidence, never fact (V2 §3).
- No reopening of Design V2. Gaps found during Phase 1 are recorded as
  spec decisions or open items, not silent design changes.

### 1.4 Approval gates [APPROVED]

| Gate | State | Evidence |
| --- | --- | --- |
| Design V2 approval | **Approved by Ashish, 27 Dec 2026** | This spec was authorised on that basis |
| Phase 1 specification | In progress (this document) | Ashish reviews and approves/revises |
| Implementation (Phase 2+) | **NOT approved** | Requires Phase 1 review sign-off in decision log |
| Paper trading with real data | NOT approved | Phase 5 acceptance (Section 13) |
| Live/supervised execution | **NOT approved; technically disabled** | V2 §13/§15 readiness + Ashish's written approval with live capital and limits stated |
| Autonomous execution | NOT approved; production monitoring does not authorise it (V2 §20.5) | Separate future decision, if ever |

Design approval is not implementation approval, and neither is
live-trading authorisation. Each gate is recorded in the decision log
(Section 15.4) with date, scope, and conditions.

### 1.5 Governing principles carried from V2 [APPROVED]

Capital preservation → disciplined decisions → measurable performance →
realistic returns. Optimise risk-adjusted expectancy after all costs.
No-trade is a first-class, logged decision. Deterministic calculation is
the foundation; AI interprets and explains. Local-first and self-hosted
wherever practical; internet only for market feeds, broker APIs, and
explicitly approved integrations. Missing data is explicit (null +
reason), never silently zero. News/AI interpretation never directly
triggers an order. The system must know when it should not trade and
cannot accidentally trade when unsafe.

## 2. Technology comparison, hardware profiles, benchmarks

Stack was deliberately undecided in V2; this section compares options
and recommends, but **the final choice is Ashish's, made after the
benchmark plan in §2.6 runs on his hardware** [APPROVED process].

### 2.1 Decision criteria and weights [RECOMMENDATION]

| Criterion | Weight | What it means here |
| --- | --- | --- |
| Local performance | 25% | Ingestion throughput, scanner latency, backtest speed on Ashish's machine |
| Reliability | 25% | Crash behaviour, data integrity, recovery, failure isolation |
| Maintainability | 25% | Ashish + Muse can read, test, and change it for years; ecosystem health |
| Cost | 10% | Licences, hosting (target ₹0 recurring beyond data/broker) |
| Hardware needs | 15% | Runs acceptably on the minimum profile (§2.5) |

Scoring is 1–5 per criterion with written justification; any option
scoring <3 on reliability is eliminated regardless of total.

### 2.2 Backend / services

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| **Python 3.12 + FastAPI** | Best quant/ML ecosystem (pandas, polars, scikit-learn, vectorised backtests); fast development; Ashish's scripting base | GIL limits CPU parallelism (mitigate: separate processes per service); runtime type safety weaker (mitigate: strict typing + pydantic contracts) | **Recommended** |
| Go | Excellent concurrency, single binary, strong for ingestion/Guardian | Quant/ML ecosystem thin; backtest/research code would still need Python → two languages to maintain | Strong alternative for Guardian/ingestion only |
| TypeScript + Node (NestJS/Fastify) | One language with frontend; good WebSocket story | Numerical/ML ecosystem weakest of the three; research code awkward | Not recommended as primary |
| Rust | Maximum performance/safety | Slowest development; smallest hiring/AI-assist surface for this domain | Overkill for personal scale |

**[RECOMMENDATION]** Python 3.12, FastAPI for HTTP/WebSocket APIs,
pydantic v2 for all contracts, `uv` for dependency management, Ruff +
mypy (strict on risk/guardian packages). Services run as separate
processes (Section 3); the Guardian is its own process with its own
deployment unit so its failure domain is isolated (V2 §10.1). If the
§2.6 benchmark shows Python ingestion cannot sustain the subscribed
tick rate with <50% CPU on the minimum profile, revisit Go for the
ingestion service only — the adapter contract (Section 4) makes that a
contained swap.

### 2.3 Frontend

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| **React + TypeScript + Vite** | Largest ecosystem; terminal-style dense UI well supported; local static build served by backend | SPA routing/auth handled manually | **Recommended** |
| Next.js | SSR, routing, conventions | SSR/server runtime unnecessary for a local single-user terminal; more moving parts | Not needed |
| SvelteKit | Light, fast | Smaller charting/component ecosystem | Viable, second choice |

**[RECOMMENDATION]** React + TypeScript + Vite, served locally as
static assets by the application service; WebSocket fan-out for live
updates. No public hosting. Dark institutional terminal, restrained
Matrix-green accents, conventional red/green for market direction
(V2 §16; accent **[OPEN]** confirmation, Section 14).

### 2.4 Database, time-series, queue/eventing, charting

**Primary store:**

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| **PostgreSQL 16 + TimescaleDB** | One store for relational + time-series; hypertables, compression, continuous aggregates for candles; mature backup/PITR; SQL everywhere | Heavier than SQLite; Timescale licence terms to record in entitlement/dependency register | **Recommended** |
| PostgreSQL alone | Simpler; partitioning by month manually | Candle aggregation/compression hand-rolled | Fallback if Timescale rejected |
| SQLite (+ DuckDB for analytics) | Zero-admin, single file, excellent local story | Concurrent writers (ingestion + UI + backtest) contend; time-series queries slower at scale | Viable for minimum profile; migration path must be proven |
| ClickHouse | Superb analytics throughput | Second database to operate; weak transactional story for orders/journal | Overkill now; revisit if backtest data outgrows Postgres |

**[RECOMMENDATION]** PostgreSQL 16 + TimescaleDB as the single primary
store; DuckDB permitted as a read-only analytics sidecar over exported
Parquet for research, never as a system of record.

**Queue/eventing:**

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| **Redis Streams** | Simple, durable-enough consumer groups, also cache/pub-sub for UI fan-out | Another process; persistence must be configured (AOF) | **Recommended** |
| NATS JetStream | Excellent streaming semantics | Extra system to learn/operate; less needed at this scale | Second choice |
| In-process queues only | Zero infrastructure | No crash isolation between ingestion and consumers; tick loss on restart | Only acceptable inside a single service |
| Kafka | Industry standard at scale | Operationally absurd for one user | Rejected |

**[RECOMMENDATION]** Redis 7 with AOF persistence for inter-service
events and UI fan-out; every event also journalled to Postgres where it
is decision-relevant (Section 9), so Redis loss never loses audit
history. Event contracts are versioned (Section 3.3); transport is
replaceable.

**Charting:**

| Option | Strengths | Weaknesses | Fit |
| --- | --- | --- | --- |
| **TradingView Lightweight Charts** | Fast canvas OHLC, indicators/drawings feasible, small | Attribution requirement; advanced drawings hand-built | **Recommended for price charts** |
| Apache ECharts | Rich dashboards, heatmaps, payoff curves | Heavier; OHLC interactions less trading-native | **Recommended for analytics/payoff/sector views** |
| Plotly | Research-friendly | Slow for live dense terminal | Research notebooks only |

**[RECOMMENDATION]** Lightweight Charts for instrument charts, ECharts
for everything else. Licence/attribution obligations recorded in the
dependency register (Section 11.2).

**AI/ML:** scikit-learn + LightGBM/XGBoost baselines first; PyTorch only
if a model beats baselines out-of-sample after costs (V2 §8.2). Local
inference only; no external AI API receives portfolio/order data unless
Ashish explicitly approves that integration **[APPROVED principle]**.

**Deployment:** Docker Compose on the local machine **[RECOMMENDATION]**
(V2 allows equivalent isolation). One compose file per environment
(dev/research/paper/live), live profile disabled by default and absent
credentials (Section 12).

### 2.5 Hardware profiles [RECOMMENDATION — Ashish chooses, V2 Amendment 3]

Workload basis: NIFTY 500 universe scanning **[OPEN default]**, ~2,000
subscribed instruments full-mode ticks (Upstox free-tier scale, to be
verified in entitlement registry), 1-minute candles for universe,
option-chain snapshots for NIFTY/BANKNIFTY + F&O underlyings during
market hours, nightly backtests.

Storage model (to validate in benchmark): 1m candles, 500 symbols ×
375/day × 250 days ≈ 47M rows/year uncompressed; Timescale compression
typically 10–20× on OHLCV → plan 5–15 GB/year candles. Ticks retained
only per entitlement terms (Section 5.4); option-chain snapshots
(NIFTY weekly chain ~100 strikes × 2 sides × 1/min × 375 × 250) ≈
19M rows/year per index before compression.

| | (a) Minimum viable | (b) Recommended |
| --- | --- | --- |
| CPU | 4 cores (modern x86/ARM) | 8+ cores |
| RAM | 16 GB | 32 GB |
| Storage | 256 GB SSD (NVMe preferred), ≥100 GB free for platform | 1 TB NVMe |
| GPU | None required | Optional, only if local ML inference proves necessary |
| Network | Stable broadband; UPS strongly advised | Broadband + UPS + 4G/5G failover for alerts |
| Must sustain | Ingestion + DB + dashboard + baseline scanners | Larger universes, parallel backtests, local AI inference |

The design must run acceptably on (a) and scale to (b) without redesign
**[APPROVED]**. Which machine Ashish actually has is **[OPEN]**
(Section 14) — the benchmark plan runs on that machine.

### 2.6 Benchmark plan (Phase 1 evidence) [RECOMMENDATION thresholds]

Prototype ingestion benchmark (throwaway code, clearly labelled):

1. **Tick ingestion:** replay synthetic/recorded ticks at 1×, 2×, 5×
   expected peak (peak assumption: 2,000 instruments, avg 2 ticks/s,
   burst 10/s → 4,000–20,000 ticks/s). Pass: zero loss at 2× peak for
   30 min, ingestion CPU <50% of minimum profile, p99 tick-to-DB-commit
   < 250 ms.
2. **Candle query:** 1 year of 1m candles, 50 symbols, aggregated to
   15m. Pass: p95 < 2 s on minimum profile.
3. **Scanner sweep:** full-universe (500) indicator computation on 1m
   data. Pass: < 10 s end-to-end.
4. **Backtest:** 5 years daily + 1 year 1m, single strategy, walk-forward
   12 folds. Pass: < 10 min on minimum profile.
5. **UI fan-out:** 500 symbols updating 1/s to browser. Pass: UI frame
   budget maintained, no dropped WebSocket messages over 30 min.
6. **Recovery:** kill -9 ingestion and DB mid-replay; measure restart,
   gap detection, backfill correctness (Section 10 tests F-03/F-06).

Results recorded in `docs/benchmarks/phase1/` with machine spec, code
version, and raw output. Stack recommendation is confirmed or revised
based on these numbers — that is the Phase 1 decision gate.

## 3. Service/module contracts and boundaries

### 3.1 Module map [APPROVED boundaries, V2 §5.2]

Each module is independently deployable (own process/container),
communicates only through versioned contracts (§3.3), and owns its
tables (Section 5). No module reads another module's tables directly.

| # | Module | Owns | Must never |
| --- | --- | --- | --- |
| 1 | Provider Adapters (per provider) | Provider sessions, rate limits, format translation, entitlement + feed-health reporting | Leak provider formats past the adapter; place orders (data adapters) |
| 2 | Ingestion Service | Subscriptions, reconnect/backfill, raw capture | Discard or mutate raw payloads; silently drop ticks |
| 3 | Data Platform (Vault, Normalisation, Quality, Historical, Feature Store, Lineage, Entitlement Registry) | Canonical data, quality flags, feature versions | Serve unflagged questionable data to intelligence |
| 4 | Market-Session State Manager | Authoritative session state per exchange/segment (V2 Amendment 7) | Let modules assume clock times |
| 5 | Intelligence (Regime, Sector Rotation, Scanners, Events/News, Fundamentals) | Labels, rankings inputs, verified/reported/AI layers | Trigger orders; override risk layers |
| 6 | Opportunity Engine | TRADE/WATCH/SKIP with separate score/probability/confidence/risk + explanation | Merge score/probability/risk into one number |
| 7 | Strategy Risk Engine | Sizing, SL/trailing plan, R:R, strategy rules | Submit orders; widen an initial SL |
| 8 | Execution Risk Guardian | Independent veto, limits, kill switch, final validation | Approve on missing/uncertain input; be editable from trading UI |
| 9 | Paper Engine | Simulated fills on live data, paper portfolio | Touch broker credentials or network order paths |
| 10 | Supervised Execution (disabled) | Broker order submission after Ashish confirms; reconciliation | Exist enabled before V2 §13/§15 gates; submit unconfirmed orders |
| 11 | Journal & Analytics | Decision/trade records, skipped-opportunity outcomes, reviews | Mutate historical records (append-only corrections) |
| 12 | Alerts | In-platform + approved external channels; independent path (§11.4) | Depend solely on the trading process being alive |
| 13 | Application Service + Terminal UI | API, WebSocket fan-out, auth/2FA, audit log | Expose DB/cache publicly; hold broker secrets in browser |
| 14 | Operations | Scheduler, backups, monitoring, health, failure state machine (§10.1) | Auto-restart into trading without reconciliation |

### 3.2 Order-path contract [APPROVED, V2 §5.3]

`Opportunity → Strategy Risk Engine → Execution Risk Guardian →
Paper Engine OR Supervised Execution` (parallel destinations, same risk
validation). Every platform-routed order, including one-click, passes
the Guardian. Orders Ashish places directly in a broker app are outside
platform control; reconciliation detects, journals, and counts them
(V2 Amendment 6). No path exists from news/AI interpretation to an order.

### 3.3 Contract rules [RECOMMENDATION mechanics]

- All inter-module messages are versioned schemas (pydantic models
  exported as JSON Schema in `contracts/`), semantic-versioned;
  breaking change = major bump + migration note.
- Every message carries: `message_id` (UUIDv7), `schema_version`,
  `produced_at` (UTC), `correlation_id` (decision/order trace),
  `source_module`, `environment` (dev/research/paper/live).
- Commands (e.g. `SubmitOrderProposal`) are distinct from events
  (e.g. `OrderAcknowledged`); commands may be rejected, events are facts.
- Idempotency: every command carries an idempotency key (§4.4);
  consumers must be safe under at-least-once redelivery.
- Timeouts are explicit per contract; timeout on a Guardian call =
  rejection (Section 7), never approval.
- Health contract: each module exposes liveness, readiness, and a
  domain-health payload (e.g. feed staleness, last successful backup).

## 4. Data contracts

### 4.1 Identity, time, units [RECOMMENDATION mechanics, APPROVED rules]

- **Instrument identity:** internal `instrument_id` (UUID) mapped to
  exchange + segment + symbol + expiry/strike/option-type where
  applicable; provider symbols are mappings, never primary keys.
  Instrument master is versioned; delisted instruments retained
  (survivorship control, V2 §6.2).
- **Timestamps:** stored in UTC (`timestamptz`), displayed in IST
  (Asia/Kolkata). Every market record carries `exchange_ts`,
  `receipt_ts`, and `ingested_ts`; clock offset vs NTP is monitored and
  alerted if > 500 ms (V2 §20.4).
- **Prices:** integer paise internally for equity/index (or
  `NUMERIC(12,2)` at contract boundary — pick one in implementation and
  never use float for money). Quantities are integers; lot sizes from
  instrument master. Percentages/ratios are decimal strings in contracts.
- **Missing data:** `null` + `missing_reason` enum
  (`not_entitled`, `feed_gap`, `provider_null`, `not_yet_available`,
  `quality_rejected`). Never zero-filled (V2 §6.2).

### 4.2 Canonical schemas (fields; types enforced by contract schemas)

**Tick:** `instrument_id, exchange_ts, receipt_ts, ltp, bid, ask,
bid_qty, ask_qty, last_qty, volume_cumulative, oi (nullable),
provider, provider_seq (nullable), quality_flags[], segment_id`
(segment marks failover re-baselining, §4.6).

**Candle:** `instrument_id, timeframe (1m base; 3/5/15/30/60m, 1d, 1w
aggregates), bucket_start_utc, open, high, low, close, volume, oi_close
(nullable), tick_count, source (provider|reconstructed|backfilled),
segment_id, quality_flags[], is_final`. Reconstructed candles are
marked as such (V2 §20.4); a candle never mixes providers (§4.6).

**Option-chain snapshot:** `underlying_id, expiry, snapshot_ts,
strike, option_type, ltp, bid, ask, volume, oi, oi_change, iv,
delta, gamma, theta, vega, provider, quality_flags[]`. Recorded from
day one because free feeds do not supply historical chains (V2 §6.2).

**Order proposal:** `proposal_id, correlation_id, environment,
strategy_id+version, instrument_id, side, order_type, qty, limit_price
(nullable), entry_reference_price, stop_loss, trailing_rule_id,
target_rule_id, risk_amount_inr, risk_pct_equity, max_loss_inr,
created_at, expires_at, decision_record_id` (Section 9).

**Order (submitted):** `order_id (platform), idempotency_key,
proposal_id, broker_order_id (nullable until ack), submitted_at,
submitted_payload_hash, state` (Section 8 states), `filled_qty,
avg_fill_price, broker_status_raw`.

**Position:** `position_id, environment, instrument_id,
strategy_position_id (multi-leg grouping, §6.9), qty_signed,
avg_entry_price, stop_loss_current, trailing_state, opened_at,
origin (platform|manual_detected|unknown), reconciliation_state`.

**Decision record:** Section 9 (TRADE/WATCH/SKIP + reproducibility).

**Event/news item:** `item_id, source, published_ts, received_ts,
layer (verified|reported|ai_interpretation), headline, body_ref,
instruments[], verification_status, model_version (if AI layer)`.
Layers are separated in storage, UI, and alerts (V2 §9) **[APPROVED]**.

### 4.3 Lineage [APPROVED requirement]

Every derived artefact (feature value set, signal, decision, backtest
result) records: input dataset identifiers + versions/snapshot hashes,
feature-definition versions, code version (git SHA), parameters, and
produced_at. Lineage query must answer "which raw records produced this
decision?" for a sampled decision within the Phase 2 acceptance test.

### 4.4 Idempotency keys [RECOMMENDATION mechanics]

- Order submission: `idempotency_key = hash(environment, proposal_id,
  attempt_epoch)`; the Guardian and execution adapter both deduplicate
  on it; a retry after uncertain submission first reconciles broker
  state (Section 8) and never blindly resubmits.
- Ingestion: `(provider, instrument_id, exchange_ts, provider_seq)` or
  payload hash where sequence is absent; duplicates are counted and
  flagged, not double-stored as distinct ticks.
- Journal/analytics writes: natural key per record type; append-only.

### 4.5 Entitlement Registry [APPROVED, V2 §6.1]

One row per provider × data product, fields: `provider, product,
entitled (bool), instruments_limit, rate_limits, history_depth_by_interval,
expired_derivatives_available, storage_permitted, retention_limit,
derived_data_permitted, backup_permitted, redistribution_permitted
(always false for IWM$), cost_inr, terms_url, terms_checked_at,
verified_by, next_review_date, notes`. Design assumes nothing beyond
registered entitlements; retention/deletion jobs enforce recorded
limits. **Phase 1 deliverable:** registry v1 with Upstox/Angel One/FYERS
terms verified from current provider documentation — account status
itself is **[OPEN]** (Section 14).

Provider roles **[APPROVED]**: Upstox initial primary (free real-time),
Angel One backup/cross-check, FYERS where historical F&O coverage
helps. All behind the adapter contract; no module knows provider
formats. Static-IP/2FA/order-rate requirements are verified at
execution time, not hardcoded (V2 §13).

### 4.6 Provider health and failover re-baselining [APPROVED, V2 §6.3]

- Continuous health per provider: connection, heartbeat, tick
  staleness, exchange-vs-receipt timestamp consistency, sequence gaps,
  price divergence vs other sources.
- Failover only after instrument mapping + data quality validation for
  affected instruments; switch, reason, validation result audit-logged
  and shown in UI. Unvalidated failover ⇒ instruments marked degraded;
  scanners/opportunities labelled, not silently trusted.
- **Re-baselining:** on switch, a new `segment_id` begins; the current
  candle is closed at the switch boundary (marked partial) and a new
  candle starts from the new provider — streams are never mixed within
  a candle and no synthetic price jump is manufactured. Continuity
  check: first validated price from new provider vs last price from old
  within tolerance **[RECOMMENDATION: max(0.5%, 3× recent 1m ATR)]**;
  outside tolerance ⇒ instrument halted for new signals/orders until
  continuity is established or Ashish resolves it.
- New trades blocked when feed integrity cannot be established;
  existing positions monitored on best validated source; risk exits
  never based on stale prices. Failback follows the same validation
  (anti-flapping: minimum dwell **[RECOMMENDATION: 15 min]** unless
  primary is hard-down).

## 5. Database schema outline

### 5.1 Conventions [RECOMMENDATION]

PostgreSQL schemas per module (`data`, `intelligence`, `risk`,
`trading_paper`, `trading_live`, `journal`, `ops`, `audit`); cross-schema
foreign keys only to `data.instruments` and decision/order IDs.
Migrations are versioned, forward-only in production profiles, and
tested against a restored backup before release. All tables have
`created_at`; mutable entities have `updated_at` + `version`
(optimistic locking). Audit/journal tables are append-only (UPDATE/
DELETE revoked for application roles).

### 5.2 Core entities (outline, not DDL)

- **data:** `instruments`, `instrument_provider_map`,
  `instrument_master_versions`, `corporate_actions`, `raw_payloads`
  (vault; partitioned monthly), `ticks` (hypertable; retention per
  entitlement), `candles_1m` (hypertable) + continuous aggregates,
  `option_chain_snapshots` (hypertable), `index_constituents_history`,
  `quality_events`, `entitlement_registry`, `provider_health_events`,
  `feature_definitions`, `feature_values` (point-in-time:
  `as_of_ts`, `known_at_ts`), `lineage_edges`.
- **intelligence:** `regime_labels`, `sector_scores`, `scanner_hits`,
  `opportunities`, `decisions` (Section 9), `news_items`,
  `event_calendar`, `model_registry`, `model_predictions`,
  `model_outcomes`, `strategy_registry`, `validation_profiles`.
- **risk:** `risk_policies` (versioned), `risk_policy_changes` (audit),
  `guardian_validations`, `limit_breaches`, `kill_switch_events`,
  `liquidation_events`.
- **trading_paper / trading_live** (identical shape, separate schemas,
  separate credentials — Section 12): `proposals`, `orders`, `fills`,
  `positions`, `position_legs`, `portfolio_snapshots`,
  `reconciliation_runs`, `reconciliation_discrepancies`.
- **journal:** `journal_entries`, `skipped_opportunity_outcomes`,
  `reviews`, `mistake_tags`.
- **ops/audit:** `audit_log`, `alerts`, `backup_runs`, `restore_drills`,
  `system_state_transitions`, `decision_log` (approvals).

### 5.3 Keys and integrity [RECOMMENDATION]

UUIDv7 primary keys (time-ordered); unique constraints on idempotency
keys (§4.4) and natural keys (e.g. candle bucket). Check constraints:
prices > 0 where applicable, `stop_loss` on correct side of entry for
long/short, filled_qty ≤ qty. Money as `NUMERIC(14,2)` INR; ratios as
`NUMERIC(10,6)`.

### 5.4 Retention [APPROVED principle, RECOMMENDATION values]

Retention follows the Entitlement Registry first (provider terms win
over convenience). Defaults pending registry verification: raw payloads
90 days hot then compressed archive if terms permit; ticks per terms
(possibly session-only); 1m candles indefinite if terms permit;
option-chain snapshots indefinite (platform-recorded); decisions,
orders, journal, audit: indefinite (they are Ashish's own records).
Deletion jobs log what was deleted, when, and under which registry rule.

### 5.5 Backup [APPROVED requirement]

Automated backups with tested restoration (V2 §5.1/§14). Mechanics in
§11.3 (RPO/RTO). A backup that has never been restored is treated as
no backup; restore drills are scheduled and logged in `restore_drills`.

## 6. Risk mathematics

Initial settings **[APPROVED as starting paper parameters, V2 §10.3]**:
paper capital ₹5,00,000; risk/trade 0.75%; daily loss limit 2%; weekly
5%; max 5 open positions; aggregate open-risk cap 3% (modelled, §6.7);
sector/correlated cluster cap 40% of risk budget (§6.8). All values
live in versioned `risk_policies`; changes only via the audited settings
process (§7.6), never from the trading UI.

### 6.1 Equity and baselines

- `equity = cash + Σ(position qty × mark price) − estimated exit costs`
  for open positions; mark = last validated price (stale mark ⇒ equity
  flagged estimated; Guardian treats unverified equity as missing input).
- Start-of-day equity: equity at previous session close (or paper
  start). Start-of-week: equity at previous week's last session close.
  Session boundaries come from the Market-Session State Manager /
  exchange calendar, including special sessions (V2 Amendment 7) —
  never hardcoded clock times.
- **Cash flows:** deposits/withdrawals/adjustments are recorded as
  cash-flow events and adjust baselines rupee-for-rupee so they cannot
  mask trading losses: `adjusted_baseline = baseline + Σ cash flows
  since baseline`. Daily P&L = equity − adjusted start-of-day baseline.

### 6.2 Position sizing — long and short

Risk amount: `R_inr = risk_pct × current_equity` (0.75% ⇒ ₹3,750 at
₹5,00,000). Per-unit planned loss including cost allowance:

- Long: `loss_per_unit = (entry − stop) + cost_per_unit`
- Short: `loss_per_unit = (stop − entry) + cost_per_unit`
where `cost_per_unit` = estimated round-trip cost per unit (§6.4) +
slippage allowance (§6.4). Raw quantity:
`qty_raw = floor(R_inr / loss_per_unit)`.
Then apply, in order, each rounding **toward less risk**:

1. **Lot rounding:** `qty = floor(qty_raw / lot_size) × lot_size`
   (lot_size = 1 for cash equity). If qty = 0, trade is not taken —
   never rounded up.
2. **Margin cap:** qty reduced until required margin ≤ available margin
   × utilisation cap **[RECOMMENDATION: 80% paper]**.
3. **Liquidity cap:** qty ≤ participation cap × recent volume
   **[RECOMMENDATION: ≤1% of 20-day average daily volume for swing,
   ≤5% of average 5-min volume for intraday]**; also order value vs
   visible depth check in Guardian (§7.3).
4. **Concentration caps:** §6.7/§6.8 headroom; qty reduced or trade
   rejected if it would breach.
5. **Premium-at-risk cap (option buying):** total premium paid ≤
   per-trade risk amount unless strategy validation profile states a
   smaller cap (V2 §10.4).

Worked example: equity ₹5,00,000, R = ₹3,750; entry ₹1,000, SL ₹980,
cost+slippage allowance ₹2/unit ⇒ loss/unit ₹22 ⇒ qty_raw = 170;
lot 1 ⇒ 170 shares; planned max loss = 170 × ₹22 = ₹3,740 ≤ ₹3,750. ✔

### 6.3 Tick-size rounding

Entry limit prices round toward the market side that does not increase
risk (long entry: round down; short entry: round up). Stop-loss prices
round **away from entry** only if that keeps planned loss ≤ R_inr after
re-sizing; otherwise quantity is reduced. Rounding must never silently
increase planned loss beyond R_inr — the sizing function re-verifies
`qty × loss_per_unit ≤ R_inr` after all rounding and fails closed if not.

### 6.4 Costs and slippage model

Cost model is versioned data, not code constants: brokerage, STT,
exchange charges, SEBI charges, GST, stamp duty — per segment
(equity delivery/intraday, futures, options) with effective dates;
verified against broker contract notes when live is ever authorised.
Slippage allowance per strategy profile: default
**[RECOMMENDATION]** `max(1 tick, 0.05% of price)` for liquid equity,
wider for options (half the typical bid-ask spread). Backtest, paper,
and Guardian all use the same cost-model version for a given decision
(reproducibility, Section 9).

### 6.5 Stop-loss and trailing rules [APPROVED principles]

- Initial SL set before entry (ATR/structure per strategy), **never
  widened**. No averaging down. SL fill is not guaranteed; gap/circuit/
  liquidity risk quantified in the plan and stress tiers (§6.7).
- Trailing: strategy-defined, backtested, documented in the validation
  profile. Reference pattern (V1/V2): at +1R move SL to breakeven +
  costs; thereafter trail at highest price − k×ATR (long) / lowest +
  k×ATR (short), k per strategy (e.g. 2–2.5), moving only in favour;
  optional partial booking 40–50% at +1.5R to +2R; time stop per
  strategy. A trailing move frees risk budget only after the new SL is
  confirmed active (V2 §10.3).
- **R multiple:** `R = initial planned loss per unit × qty` (including
  cost allowance). Trade outcome in R = net P&L after actual costs ÷ R.
  All expectancy reporting is in R and ₹, after costs.

### 6.6 Daily/weekly limits and breach behaviour

- Daily loss = −(equity − adjusted start-of-day baseline) when
  negative; breach at ≥ 2% of start-of-day equity. Weekly likewise at
  5% of start-of-week equity. Realised + unrealised, including costs.
- Breach behaviour **[OPEN — proposed in V2, needs Ashish approval]**:
  daily breach ⇒ no new entries, pending entry orders cancelled,
  existing positions managed only toward exit, immediate alert with
  square-off option presented (not auto-executed). Weekly breach ⇒
  same + no new trades rest of week + mandatory review before resuming;
  derivatives reduced/closed if stress tiers show beyond-limit loss is
  plausible. Until approved, the stricter reading applies in paper:
  breach blocks new entries; nothing auto-liquidates (Section 7.7).

### 6.7 Aggregate open risk — 3% modelled cap with tiered scenarios [APPROVED]

The 3% cap is the **maximum permitted modelled conservative
liquidation-risk estimate**, not a guaranteed maximum loss (V2 §10.3).
For each open position, conservative estimated liquidation loss =
loss if exited now under stressed assumptions: exit price moved against
the position by slippage/liquidity impact, plus exit costs, plus gap
allowance for overnight/illiquid positions, plus nonlinear derivatives
revaluation (§6.8). Aggregate = sum across positions (no netting credit
between uncorrelated positions in the cap calculation; netting shown
only as supplementary information).

Four tiers are computed and displayed separately:

1. **Base-case** estimated liquidation loss (current prices + costs).
2. **Stressed** (adverse move: **[RECOMMENDATION]** index −2%/+2% as
   applicable, IV +5 points, spreads ×2).
3. **Severe gap/circuit** (**[RECOMMENDATION]** index ±5%, individual
   names to circuit, IV +15 points, no exit liquidity for one session).
4. **Unquantifiable / insufficiently modelled** exposure (flagged, with
   reason — e.g. unknown position, stale mark, unmodelled payoff).

Rules: new order blocked if post-trade stressed-tier aggregate would
exceed 3% of current equity. Severe-tier exposure has its own approval
threshold **[OPEN: value for Ashish, Section 14; RECOMMENDATION
starting point 6% of equity]** above which new orders block or require
explicit audited override (overrides never bypass §7.6 invariants).
Any unquantifiable exposure blocks new orders until resolved (§8).
Recalculation on every equity change, relevant price update, and SL
movement; caps shrink immediately when equity falls (existing positions
not force-closed solely by shrinkage; no additions).

### 6.8 Sector/correlation clusters and derivatives stress [APPROVED]

- No sector or correlated cluster may exceed 40% of the 3% aggregate
  cap (= 1.2% of equity) in stressed underlying-equivalent loss.
- Clusters: sector membership plus correlation clusters computed from
  rolling returns **[RECOMMENDATION: 60-session daily returns,
  |ρ| ≥ 0.6]**, refreshed weekly, versioned. A position in multiple
  clusters counts in **each** cluster assessment (overlapping clusters
  cannot each silently consume 40%) but once in the portfolio total.
- Derivatives exposure = stressed underlying-equivalent loss under the
  §6.7 scenarios, revaluing with gamma, vega, theta, and expiry effects
  (full revaluation, not delta approximation, for the stressed/severe
  tiers). Futures: full risk-to-SL under same stress. Delta-only
  exposure is displayed for information and never used for limits.
- Greeks limits (net delta/theta/vega), IV-regime and expiry-day rules,
  margin utilisation cap, naked short options disabled unless specific
  strategy + margin model + Ashish approval exist (V2 §10.4).

### 6.9 Multi-leg counting [RECOMMENDATION — proposed in V2]

A multi-leg options strategy counts as **one** position toward the
max-5 count; every leg counts fully in risk tiers, margin, and Greeks.
Legs share `strategy_position_id`. If one leg fills and another does
not, the partial structure is immediately re-risked as-is (not as the
intended spread) and alerted; Guardian blocks further entries until
the structure is completed, hedged, or closed per strategy rules.

## 7. Execution Risk Guardian — enforceable contract

The Guardian is an independent process with veto over every
platform-routed order (paper and, later, supervised live). It validates
**twice** in supervised flow — before proposal presentation and again
immediately before broker submission after Ashish confirms (V2 §13);
in paper flow it validates before proposal and again at simulated
submission. Proposal, confirmation, submission, and acknowledgement
are four distinct logged events.

### 7.1 Validation inputs (all required; §7.5 on missing/uncertain)

Proposal (§4.2), current validated market snapshot for the instrument
(price, bid/ask, depth summary, feed age, segment/provider), session
state, portfolio state (positions, pending orders, equity, margin),
risk policy version, reconciliation state, system failure state
(§10.1), kill-switch state, strategy lifecycle state (suspended
strategies cannot propose), cost-model version.

### 7.2 Validation checks (each returns pass/fail + measured value)

1. **Session:** market open for segment; order type permitted in
   current session state; unexpected session state ⇒ fail.
2. **Feed integrity:** snapshot age ≤ **[RECOMMENDATION: 2 s intraday,
   15 s swing]**; provider validated (not unvalidated failover);
   continuity established after any switch (§4.6).
3. **Price deviation:** |current price − proposal entry reference| ≤
   max deviation **[RECOMMENDATION: min(0.25% of price, 0.25×ATR(14,1m))
   intraday; 0.5% swing]**; beyond ⇒ reject and re-propose, never chase.
4. **Slippage bound:** estimated execution slippage (spread + depth
   walk for qty) ≤ strategy slippage allowance (§6.4); limit orders
   must have limit price within deviation bound of current price.
5. **Liquidity:** spread ≤ **[RECOMMENDATION: 0.2% equity / 2% option
   premium]**; visible depth ≥ qty within slippage bound; instrument
   not in circuit lock against the trade direction; volume participation
   caps (§6.2) respected.
6. **Proposal expiry:** now ≤ `expires_at` **[RECOMMENDATION: 30 s
   intraday, 5 min swing/positional, or strategy-defined shorter]**;
   expired ⇒ reject; revalidation creates a new proposal, never extends.
7. **Sizing integrity:** qty, SL side/distance, planned loss ≤ R_inr
   after rounding (§6.3); initial SL present (no SL ⇒ reject; the only
   exception is a fully defined-risk structure whose max loss is the SL
   equivalent, documented in its validation profile).
8. **Portfolio limits:** post-trade aggregate stressed risk ≤ 3% cap;
   cluster caps ≤ 40%; position count ≤ 5; daily/weekly limits not
   breached; severe-tier threshold (§6.7); margin utilisation cap.
9. **Duplicate/idempotency:** idempotency key unseen, or seen with
   identical payload and known outcome (§4.4); same instrument+strategy
   duplicate entry within **[RECOMMENDATION: 60 s]** flagged and
   rejected unless strategy profile explicitly allows scaling.
10. **Reconciliation:** state = reconciled; no unknown/unmatched
    exposure (Section 8); no order in uncertain state for the account.
11. **System state:** failure state = Normal (Degraded only for
    explicitly whitelisted non-trading functions; no new orders in
    Degraded/Halted/Recovery/Reconciliation) (§10.1).
12. **Kill switch:** not engaged (Stop state, §7.7).

### 7.3 Output contract

`GuardianDecision { proposal_id, decision: APPROVE|REJECT,
checks: [{name, result, measured, threshold, policy_version}],
validated_at, snapshot_ref, guardian_version, decision_hash }`.
Approval is bound to the exact proposal payload hash and snapshot;
any change to qty/price/SL invalidates approval and requires
revalidation. Approval validity window **[RECOMMENDATION: 5 s]** to
submission; after that, revalidate (this is the second validation in
supervised flow).

### 7.4 Fail-closed behaviour [APPROVED]

Guardian crash, unreachable, timeout **[RECOMMENDATION: 2 s]**,
malformed response, or uncertain result ⇒ **no new platform orders**.
Timeout/failure is never approval. Paper trading is equally blocked
(paper rehearses the live risk path) but paper never depends on live
broker infrastructure (Section 12).

### 7.5 Missing/uncertain input = reject [APPROVED]

If any §7.1 input is missing, stale, internally inconsistent, or
flagged unquantifiable, the Guardian rejects with reason
`INPUT_MISSING_OR_UNCERTAIN` naming the input. There is no partial
approval and no default-allow path in code; unit tests must prove each
input's absence rejects (Section 13).

### 7.6 Non-overridable invariants vs overridable thresholds [APPROVED]

**Non-overridable** (no trading override exists; changing them requires
the audited risk-policy settings process with deliberate confirmation,
cooling-off **[RECOMMENDATION: changes apply next session]**, and
decision-log entry): stale/unvalidated feed, unknown broker order
status, unverified/unknown exposure, Guardian unavailable, kill switch
engaged, missing initial SL (or defined-risk equivalent), daily/weekly
hard limits, session closed/unexpected.
**Overridable with explicit audited override** (Ashish confirms, reason
recorded, single-order scope): severe-tier threshold (§6.7), cluster
cap, price-deviation bound within 2× default. Overrides never persist
beyond the single proposal.

### 7.7 Stop / Cancel / Liquidate — three separate actions [APPROVED]

- **Stop (kill switch):** prevents all new platform orders immediately;
  does not cancel pending orders and does **not** liquidate positions.
  Engaging Stop is one action, always available, no confirmation delay;
  disengaging requires deliberate confirmation + reconciliation check.
- **Cancel:** requests cancellation of pending orders and **verifies
  actual broker-side status** per order (Section 8); a cancel request
  is never assumed successful. Uncertain cancellation blocks new orders
  in that instrument/account until verified.
- **Liquidate:** closes open positions only through a separately
  authorised emergency procedure: Ashish explicitly authorises,
  confirmation shows positions, estimated exit costs, and sequencing
  (most liquid / highest risk first **[RECOMMENDATION]**), each exit
  still Guardian-checked for price/liquidity sanity where feasible,
  fully audit-logged. A technical incident must not automatically
  become a financial disaster: no failure path auto-liquidates.

Hierarchical controls (V2 §20.6) map onto these: strategy suspension,
model suspension, instrument restriction, provider restriction, global
Stop, emergency Liquidate — each independently engageable and logged.

## 8. Broker reconciliation state machine

Applies in full to supervised live (Phase 9); the same machine runs in
paper against the paper engine's ledger so behaviour is rehearsed
**[RECOMMENDATION]**. Reconciliation is continuous in live mode
(V2 §14), not a once-a-day comparison of totals.

### 8.1 Order states

`PROPOSED → GUARDIAN_APPROVED → CONFIRMED (supervised) → SUBMITTED →
ACKNOWLEDGED → PARTIALLY_FILLED → FILLED`, with terminal/alternate
states `REJECTED_BY_GUARDIAN`, `REJECTED_BY_BROKER`, `CANCEL_REQUESTED
→ CANCELLED_VERIFIED`, `EXPIRED`, `UNKNOWN` (submission/cancellation
outcome uncertain). `UNKNOWN` is a first-class state: it blocks new
orders (account-wide for submission-unknown; instrument-wide minimum
for cancel-unknown) until broker state is fetched and the order is
resolved to a known state. No state transition is assumed from a
timeout.

### 8.2 Position reconciliation

Platform positions vs broker positions compared on: instrument, qty,
avg price (tolerance **[RECOMMENDATION: 1 tick]**), product type.
Discrepancy classes: `MATCHED`, `QTY_MISMATCH`, `PRICE_MISMATCH`,
`PLATFORM_ONLY` (expected fill missing), `BROKER_ONLY` (manual/unknown
order — origin `manual_detected`/`unknown`), `STALE_BROKER_DATA`.
**Unknown, manually placed, or unmatched broker positions are real
portfolio exposure: they count toward all limits immediately, and new
platform orders remain blocked until reconciled or resolved through an
audited procedure** [APPROVED, V2 §17(B)]. Resolution procedure:
Ashish reviews discrepancy, chooses adopt-into-platform (with strategy
tag or `manual` tag + mandatory SL plan), close-externally, or
correct-platform-record; choice + reason audit-logged; Guardian
unblocks only when discrepancy state = resolved.

### 8.3 Reconciliation runs

Triggers: startup/recovery, after every submission/ack/cancel, on
broker reconnect, periodically **[RECOMMENDATION: every 60 s during
market hours in live]**, and on demand. Each run records inputs
(broker snapshot hash, platform snapshot hash), discrepancies, and
outcome in `reconciliation_runs`. Recovery from any failure passes
through Reconciliation before Normal (§10.1) — no exceptions.

## 9. Decision and execution reproducibility

Every TRADE/WATCH/SKIP decision and every paper/live execution
preserves an immutable record sufficient to reconstruct exactly why it
was permitted, rejected, taken, or skipped [APPROVED, V2 §8.2/§17]:

- Decision: timestamp, instrument, classification, ranking score,
  probability, confidence (separate quantities), explanation shown,
  regime label + evidence, sector context, feature values + feature
  definition versions, model ID + version (or rule-set version),
  data snapshot reference (segment IDs + snapshot hash), configuration
  version, risk-policy version, cost-model version.
- Proposal/execution: proposal payload + hash, Guardian decision
  (§7.3) for both validations, confirmation event (supervised),
  submitted payload + hash, broker ack, fills, slippage vs reference,
  SL/trailing history, exit reason, outcome in R and ₹.
- Skipped/watch outcomes tracked to horizon for learning loop (V2 §12).
- Replay: given a decision record, a replay tool must reproduce the
  classification from stored inputs bit-for-bit (deterministic parts)
  or explain any nondeterminism (model inference settings recorded).
  Replay success is a Phase 4/5 acceptance test.

## 10. Failure management

### 10.1 Failure state machine [APPROVED, V2 §20.1]

`Normal → Degraded → Trading Halted → Recovery → Reconciliation →
Normal`. Transitions, triggers, and permitted actions are defined per
state, visible in UI, and logged in `system_state_transitions`.

- **Normal:** all functions.
- **Degraded:** non-critical impairment (e.g. backup provider in use
  validated, news source down, one scanner failing). No new orders if
  impairment touches feed integrity, Guardian, DB, or reconciliation;
  otherwise orders allowed with visible degraded banner
  **[RECOMMENDATION boundary — Ashish to confirm]**.
- **Trading Halted:** Stop engaged, limit breach, stale feed, Guardian
  down, unknown exposure, DB unavailable. No new orders; monitoring
  and exit-management continue where safe.
- **Recovery:** components restarting/reconnecting; no orders.
- **Reconciliation:** state verified against broker/paper ledger
  (Section 8); only then Normal.
No new trades during uncertain states. Existing-position protection
does not assume the local platform stays alive: documented manual
broker-interface procedure + independent alerting (§11.4); broker-side
protective orders relied on only where supported and verified
(V2 §20.1).

### 10.2 Failure-test matrix (prove, don't document) [APPROVED scenarios]

Each test runs in paper/simulation before the relevant phase sign-off;
pass = required behaviour observed in logs/UI + no invariant violated.

| ID | Scenario | Required behaviour | Pass criteria |
| --- | --- | --- | --- |
| F-01 | Internet disconnects mid-session | No new orders; feed marked stale within threshold; alert via independent path if configured | Guardian rejects with feed reason; zero submissions during outage; recovery passes through Reconciliation |
| F-02 | Broker API unavailable at submission | No assumed success; order → UNKNOWN; new orders blocked | No duplicate on retry; resolution only via broker state fetch |
| F-03 | Local machine/process crash (kill -9 each service) | Restart without duplicate orders; gaps detected/backfilled | Idempotency holds; journal complete; state machine path logged |
| F-04 | Market data stale (frozen feed, heartbeat alive) | Trading blocked on staleness, not just disconnect | Rejection within staleness threshold (§7.2.2); UI shows stale |
| F-05 | Guardian crashes / hangs | Fail closed | 100% of proposals rejected/unsubmitted during outage; timeout ≠ approval proven |
| F-06 | Database unavailable | No unverified execution; ingestion buffers or halts safely | Zero orders submitted; no silent tick loss beyond declared buffer; recovery reconciles |
| F-07 | Cancellation uncertain (broker timeout on cancel) | Verify broker-side state before proceeding | Order stays CANCEL_REQUESTED/UNKNOWN; new orders in instrument blocked until verified |
| F-08 | Provider failover with price divergence | Re-baseline; no synthetic jump; halt if continuity fails (§4.6) | Segment boundary marked; candle not mixed; divergence case blocks signals |
| F-09 | Clock skew > 500 ms | Alert; trading blocked if timestamps untrustworthy | Skew detected, logged, Guardian rejects |
| F-10 | Duplicate proposal submission (double-click/retry storm) | Single order | Idempotency dedupe proven under 10× concurrent submit |
| F-11 | Unknown/manual broker position appears | Counted as exposure; new orders blocked | §8.2 flow; unblock only via audited resolution |
| F-12 | Disk full / backup failure | Alert before failure; trading halted if journal/audit cannot persist | No order without durable audit record |
| F-13 | Partial fill then disconnect | Position re-risked as-is; alert | §6.9 behaviour; limits reflect actual fills |
| F-14 | Kill switch during pending orders | Stop blocks new; pending untouched until Cancel chosen | §7.7 separation proven; no auto-liquidation |

## 11. Security, recovery, alerting, observability

### 11.1 Threat model [APPROVED scope, V2 §17]

Assets: broker credentials/tokens (future), market-data entitlements,
portfolio/decision records, risk-policy integrity, local machine.
Threats and mitigations:

- **Local machine compromise / malware:** least-privilege service
  accounts, encrypted disk, OS updates, no inbound public exposure;
  broker tokens (when they exist) encrypted at rest with key outside
  repo/DB, short-lived where provider supports; live adapter disabled
  by default so a compromise outside trading hours finds no live path.
- **Stolen broker tokens:** token scope minimised, rotation procedure,
  anomaly alerting on order activity not originated by platform
  (reconciliation detects), immediate revocation runbook.
- **Malicious/compromised dependencies:** pinned versions + lockfiles,
  dependency register with licence + provenance, vulnerability scanning
  in CI, no install scripts from untrusted sources, review of new deps.
- **Unauthorised local access:** app auth + 2FA (V2 §14), session
  timeout, audit log of logins/settings changes; DB/cache never
  publicly exposed; LAN exposure minimised and documented.
- **Repo leakage:** secrets never in git (pre-commit secret scanning),
  private repo, branch protection (§15), `.env` gitignored with
  `.env.example` containing names only.
- **Data-provider terms breach:** entitlement registry + retention
  enforcement (§4.5/§5.4); no redistribution, ever.
- **Insider/self-harm to capital (fat-finger, override abuse):**
  Guardian invariants (§7.6), confirmation screens showing max loss ₹,
  cooling-off on risk-policy changes.

### 11.2 Secrets handling [RECOMMENDATION mechanics]

Secrets via OS keyring or encrypted local vault; injected as env vars
at process start; never in code, repo, logs, DB plaintext, or chat.
Separate credentials per environment; paper has **no** broker
credentials at all (Section 12). Rotation and revocation runbooks
written before any live credential exists.

### 11.3 RPO/RTO per environment [RECOMMENDATION values]

| Environment | RPO | RTO | Mechanism |
| --- | --- | --- | --- |
| Dev/research | 24 h | Best effort | Git + nightly DB dump |
| Paper | 5 min (journal/decisions); ticks per entitlement | 1 h | WAL archiving / 5-min snapshots + nightly full backup, one copy off-machine (encrypted) |
| Live (future) | 0 for orders/audit (synchronous journal before submission ack handling); 5 min other data | 15 min to Trading Halted + reconciled state (not necessarily Normal) | As paper + pre-market backup verification + restore drill monthly |

Restore drills: scheduled, timed, logged; drill failure = Degraded
state until fixed. Backup encryption keys stored separately from backups.

### 11.4 Independent alerting [APPROVED requirement]

Alerts must reach Ashish when the primary app/local machine is down:
an external heartbeat monitor (e.g. hosted ping/watchdog service)
alerts on missed heartbeat during market hours; critical alerts
(Stop engaged, limit breach, unknown exposure, feed stale > threshold)
also go via approved external channel. Channel order
**[OPEN: in-platform first, Telegram second proposed]** — Telegram bot
token, if used, is a secret under §11.2 and messages contain no
credentials or full account identifiers.

### 11.5 Observability [APPROVED, V2 §20.7]

Health dashboard: feed latency/freshness/missing-data rate, API
rate-limit consumption, DB/storage health, model inference latency,
scanner duration, order ack + reconciliation status, backup/restore
status, CPU/RAM/GPU. Structured logs with correlation IDs; metrics
retained 90 days **[RECOMMENDATION]**. The platform must visibly
declare when its own data/models/infrastructure cannot be trusted and
degrade/halt accordingly.

## 12. Paper/live isolation [APPROVED, V2 §5.3/§17(E)]

- Shared **logical** risk policy (same `risk_policies` versions, same
  Guardian check code) with **isolated execution contexts**: separate
  schemas, credentials, state, adapters, and processes/containers.
- Paper mode operates independently: never depends on live approval,
  live credentials, or broker infrastructure. Paper adapter has no
  network path to any broker order endpoint (enforced by config +
  network policy + tests).
- Live adapter is not enabled and credentials not loaded until V2
  §13/§15 gates pass; enabling is a deliberate, logged deployment
  change, not a UI toggle.
- Each context independently validates its own orders through its own
  Guardian instance; a live-context failure cannot block paper, and a
  paper order can never reach a broker nor a live order be silently
  simulated. Environment is stamped on every record (§3.3) and checked
  at every boundary; cross-environment writes are rejected and alerted.
- Separate environments overall: dev, research, paper, live — isolated
  data, credentials, risk settings (V2 §14).

## 13. Acceptance criteria and test evidence

Rule **[APPROVED]**: every phase has a deliverable, objective pass/fail
criteria, test evidence, known limitations, and explicit approval
before proceeding. Calendar duration alone never establishes readiness;
evidence must cover sufficient sessions, data quality, and
representative observations/regimes.

### 13.1 Phase 1 acceptance (this spec)

Phase 1 passes only when **all** hold:

1. Every V2 service has an interface contract (Section 3) and every
   Section 17 captured requirement + final checklist item maps to a
   spec section (traceability table in the Phase 1 review).
2. Stack recommendation justified against §2.1 criteria **and** §2.6
   benchmark results on Ashish's actual hardware (or explicitly
   deferred with reason if hardware unavailable).
3. Risk mathematics (Section 6) reviewed with worked examples verified
   by independent calculation (spreadsheet or second implementation of
   sizing/limit formulae in tests).
4. Guardian contract (Section 7) has a test plan proving: each missing
   input rejects, timeout rejects, invariants have no override path,
   Stop/Cancel/Liquidate are separable.
5. Entitlement Registry v1 completed from current provider docs
   (Upstox/Angel One/FYERS), with terms URLs and check dates.
6. Threat model, RPO/RTO, independent alerting design reviewed.
7. Open decisions (Section 14) either decided or explicitly deferred
   with owner and trigger.
8. **Ashish approves the spec in the decision log.** That approval
   authorises Phase 2 planning/implementation only — not paper/live
   trading.

### 13.2 Later phases (outline; each gets its own spec + evidence)

- **Phase 2 Data foundation:** full session ingested with quality
  report; gaps detected/backfilled; missing never zero; lineage sampled;
  restore drill passed; F-01/F-04/F-08/F-09 tests pass. Not passed
  because a dashboard shows data.
- **Phase 3 Terminal:** regime label with evidence; stale visibly
  flagged; auth/2FA; UI performance under live feed.
- **Phase 4 Opportunity:** every candidate classified with reasons;
  score/probability/confidence separate; replay reproduces decisions;
  skipped outcomes logged; sufficient sessions/regimes, not just weeks.
- **Phase 5 Risk + paper:** SL never widened in tests; breach behaviour
  proven; kill switch + F-05/F-10/F-14 pass; journal captures 100% of
  opportunities/trades; paper acceptance by representative evidence,
  sufficient trades, regime coverage (4–6 weeks is an observation
  period, not proof).
- **Phase 6 Research:** backtest/live feature parity; costs, slippage,
  survivorship, lookahead controls demonstrated; per-strategy validation
  profiles written **before** testing (V2 §20.3); calibration reports.
- **Phase 7 Derivatives:** Greeks/payoff verified vs independent
  calculation; derivatives limits enforced in paper; expiry/IV/margin
  scenarios pass.
- **Phase 8 Events/news:** sourced/timestamped/layer-labelled; test
  proves no news/AI→order path exists.
- **Phase 9 Supervised execution:** V2 §15 readiness evidence +
  Ashish's written approval; reconciliation incl. UNKNOWN cases
  (F-02/F-07/F-11); duplicate protection; kill-switch drill; every
  order Ashish-confirmed with two Guardian validations.
- **Phase 10 Hardening:** recovery drills, performance budgets, security
  review, runbook approved.

### 13.3 Test evidence standards [RECOMMENDATION]

Evidence = automated test output + logs + screenshots where UI claims
are made, stored under `docs/evidence/phase-N/` with code version and
date. Risk/Guardian packages: 100% branch coverage target on validation
logic; property-based tests for sizing (planned loss ≤ R_inr for all
inputs) and Guardian (no approval when any invariant violated).
Known-answer tests for cost model, Greeks, and R-multiple accounting.

## 14. Open decisions for Ashish [OPEN — undecided]

1. **Hardware:** what machine will IWM$ run on (CPU/RAM/storage/OS,
   always-on?, UPS?) — determines profile (a)/(b) and benchmark target.
2. **Broker/data accounts:** Upstox / Angel One / FYERS account status;
   willingness to open Upstox for API access if not held.
3. **Alert channel order:** in-platform → Telegram proposed; confirm or
   choose alternative (email/WhatsApp/other) + independent heartbeat
   monitor choice (§11.4).
4. **Universe defaults:** NIFTY 500 scanning + F&O stocks + major
   indices proposed; confirm scope for Phase 2 subscriptions.
5. **Severe-scenario threshold:** §6.7 recommendation 6% of equity;
   confirm or set value.
6. **Breach behaviour:** §6.6 proposal (daily/weekly) — approve/revise.
7. **Guardian numeric defaults:** deviation, slippage, liquidity,
   expiry, staleness thresholds (§7.2) — approve as starting paper
   values or adjust.
8. **Degraded-state order boundary:** §10.1 recommendation — confirm
   which impairments still allow orders.
9. **Multi-leg counting:** §6.9 proposal (one strategy position) —
   confirm.
10. **Stack confirmation:** §2 recommendations after benchmarks.
11. **UI accent:** Matrix-green restrained accent — confirm.
12. **Live capital / strategies to graduate:** deliberately later;
    no decision needed now.

## 15. Repository structure and workflow (`aaahsheeesh/IWM`)

### 15.1 Proposed structure [RECOMMENDATION]

```
IWM/
  README.md                  # what IWM$ is/isn't, status, gates
  docs/
    design/DESIGN_V2.md      # frozen baseline (approved 27 Dec 2026)
    spec/PHASE1_SPEC.md      # this document
    decisions/DECISION_LOG.md
    benchmarks/  evidence/  runbooks/
  contracts/                 # versioned JSON Schemas (§3.3)
  services/
    provider-adapters/ ingestion/ data-platform/ session-manager/
    intelligence/ opportunity/ strategy-risk/ guardian/
    paper-engine/ supervised-execution/  # disabled profile
    journal/ alerts/ app-api/
  frontend/                  # React + TypeScript + Vite
  libs/                      # shared: contracts, money/time, cost model
  infra/                     # compose files per environment, backup jobs
  tests/                     # contract, failure-matrix, property tests
  .github/workflows/         # CI: lint, typecheck, tests, secret scan
```

### 15.2 Branching / PR workflow [RECOMMENDATION]

- `main` = approved baseline only; branch protection: PR required, CI
  green, no force-push, no direct commits (including by Muse).
- Work branches: `spec/phase1`, `feat/<phase>-<module>`,
  `fix/<issue>`, `docs/<topic>`. One phase/module per PR where feasible.
- PR description must state: scope, design/spec section implemented,
  tests + evidence, risks, what is explicitly NOT included, and
  approval gate affected. Risk/Guardian PRs additionally require the
  §13.3 coverage/property evidence.
- Muse works on branches and opens PRs; Ashish merges. Design/spec
  changes require decision-log entry in the same PR.
- Conventional commits; small, reviewable commits; no secrets ever
  (pre-commit + CI secret scanning, §11.1).

### 15.3 Coding standards [RECOMMENDATION — Ashish asked for best practices]

- Python: Ruff (lint+format), mypy strict on `guardian`, `strategy-risk`,
  `libs`; pydantic contracts at every boundary; no float for money;
  timezone-aware datetimes only; tests with pytest + hypothesis.
- TypeScript: strict mode, ESLint + Prettier, no `any` in contract code.
- SQL: migrations reviewed like code; no manual prod DDL.
- Every module: README with contract, failure behaviour, and how to run
  its tests. Definition of done = code + tests + docs + evidence.
- Dependencies: pinned + lockfiles; new dependency needs justification
  in PR (licence, maintenance, alternatives).

### 15.4 Decision log [APPROVED requirement]

`docs/decisions/DECISION_LOG.md` records every approval: date, decision,
scope, conditions, superseded decisions. Design V2 approval
(27 Dec 2026) is entry #1. Implementation and live-trading approvals,
when/if they happen, are separate explicit entries — silence is never
approval.

---

*End of Phase 1 specification draft. Next step: Ashish reviews,
decides Section 14 items (or defers explicitly), benchmarks run on his
hardware, entitlement registry v1 is verified — then Phase 1 sign-off
in the decision log before any Phase 2 implementation.*
