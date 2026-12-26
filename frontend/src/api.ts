import type { Decision } from "./lib/format";

export interface Health {
  status: string;
  version: string;
  mode: string;
}

export interface SystemState {
  system_state: string;
  kill_switch_engaged: boolean;
  live_enabled: boolean;
  open_positions: number;
  risk_policy_version: string;
}

export interface ProviderHealth {
  name: string;
  configured: boolean;
  connected: boolean;
  detail: string;
}

export interface DataHealth {
  providers: ProviderHealth[];
  live_enabled: boolean;
}

export interface Opportunity {
  decision: Decision;
  symbol: string;
  scanner_id: string | null;
  side: string | null;
  ranking_score: number | null;
  probability: number | null;
  probability_label: string;
  confidence: number | null;
  expected_r: number | null;
  reasons: string[];
  regime: string | null;
  quality_score: number | null;
}

export interface Regime {
  regime: string;
  confidence: number;
  probability: number | null;
  reasons: string[];
  feature_version: string;
}

export interface BacktestSummary {
  strategy_id: string;
  metrics: Record<string, number>;
  skipped_opportunities: number;
  validation: Record<string, unknown>;
}

const API_BASE: string =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export const apiBaseUrl = API_BASE;

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { signal });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return (await response.json()) as T;
}

export function fetchHealth(signal: AbortSignal): Promise<Health> {
  return getJson<Health>("/health", signal);
}

export function fetchSystemState(signal: AbortSignal): Promise<SystemState> {
  return getJson<SystemState>("/system/state", signal);
}

export function fetchDataHealth(signal: AbortSignal): Promise<DataHealth> {
  return getJson<DataHealth>("/data/health", signal);
}

export interface Candle {
  symbol: string;
  interval_minutes: number;
  open_paise: number;
  high_paise: number;
  low_paise: number;
  close_paise: number;
  volume: number;
  is_complete: boolean;
  provider: string;
  ts: string;
}

export interface JournalEntry {
  entry_id: string;
  kind: string;
  symbol: string;
  decision: string | null;
  strategy_id: string | null;
  realised_r: number | null;
  pnl_paise: number | null;
  reasons: string[];
  ts: string;
}

export interface ResearchRun {
  synthetic: boolean;
  label: string;
  mode: string;
  live_enabled: boolean;
  probability: number | null;
  probability_label: string;
  as_of: string;
  metadata: {
    seed: number;
    days: number;
    symbols: string[];
    regime_labels: Record<string, string>;
    note: string;
  };
  regime: Regime & { index_symbol: string };
  data_quality: Record<string, { score: number; passed: boolean; reasons: string[] }>;
  opportunities: Opportunity[];
  backtest: BacktestSummary & {
    skipped_reasons: Record<string, number>;
    recent_trades: unknown[];
    equity_curve: [string, number][];
  };
  journal: {
    entries: JournalEntry[];
    summary: Record<string, unknown>;
  };
  candles_by_symbol: Record<string, Candle[]>;
}

export async function fetchResearchRun(signal: AbortSignal): Promise<ResearchRun> {
  const response = await fetch(`${API_BASE}/research/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
    signal,
  });
  if (!response.ok) throw new Error(`/research/run returned ${response.status}`);
  return (await response.json()) as ResearchRun;
}
