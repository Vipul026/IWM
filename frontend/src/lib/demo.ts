import type { BacktestSummary, DataHealth, Opportunity, Regime, SystemState } from "../api";

/** Clearly-labelled demo data, shown only when the local API is unreachable. */
export const demoSystemState: SystemState = {
  system_state: "NORMAL",
  kill_switch_engaged: false,
  live_enabled: false,
  open_positions: 0,
  risk_policy_version: "risk-policy-v1",
};

export const demoRegime: Regime = {
  regime: "TREND_UP",
  confidence: 0.72,
  probability: null,
  reasons: ["EMA9 above EMA21", "trend efficiency healthy", "ATR% within normal band"],
  feature_version: "regime-v1",
};

export const demoOpportunities: Opportunity[] = [
  {
    decision: "TRADE",
    symbol: "RELIANCE",
    scanner_id: "momentum_breakout",
    side: "LONG",
    ranking_score: 82,
    probability: null,
    probability_label: "uncalibrated",
    confidence: 0.78,
    expected_r: 2.1,
    reasons: ["breakout above 20d high", "volume 1.8× average", "regime compatible"],
    regime: "TREND_UP",
    quality_score: 96,
  },
  {
    decision: "WATCH",
    symbol: "TCS",
    scanner_id: "ema_pullback",
    side: "LONG",
    ranking_score: 64,
    probability: null,
    probability_label: "uncalibrated",
    confidence: 0.61,
    expected_r: 1.7,
    reasons: ["pullback to EMA21", "awaiting confirmation candle"],
    regime: "TREND_UP",
    quality_score: 92,
  },
  {
    decision: "SKIP",
    symbol: "INFY",
    scanner_id: null,
    side: null,
    ranking_score: null,
    probability: null,
    probability_label: "uncalibrated",
    confidence: null,
    expected_r: null,
    reasons: ["no scanner hit — no-trade is a decision"],
    regime: "TREND_UP",
    quality_score: 90,
  },
];

export const demoDataHealth: DataHealth = {
  providers: [
    { name: "upstox", configured: false, connected: false, detail: "not configured (env)" },
    { name: "angel_one", configured: false, connected: false, detail: "not configured (env)" },
    { name: "fyers", configured: false, connected: false, detail: "not configured (env)" },
    { name: "replay", configured: true, connected: true, detail: "deterministic replay ready" },
  ],
  live_enabled: false,
};

export const demoBacktest: BacktestSummary = {
  strategy_id: "momentum-breakout-v1",
  metrics: {
    trades: 0,
    win_rate: 0,
    expectancy_r: 0,
    profit_factor: 0,
    max_drawdown_pct: 0,
  },
  skipped_opportunities: 0,
  validation: { status: "insufficient evidence — run a backtest on replay data" },
};

export interface JournalEntry {
  time: string;
  symbol: string;
  decision: string;
  note: string;
}

export const demoJournal: JournalEntry[] = [
  { time: "—", symbol: "—", decision: "SKIP", note: "No journal entries yet. Decisions and skipped opportunities will be recorded here." },
];
