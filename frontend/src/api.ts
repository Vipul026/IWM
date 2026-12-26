import type { Decision } from "./lib/format";

export interface Health {
  status: string;
  version: string;
  mode: string;
}

export interface DurableState {
  durable: boolean;
  state_file: string;
  schema_version: number;
  restored_on_startup: boolean;
  corrupt: boolean;
  corrupt_detail: string | null;
}

export interface SystemState {
  system_state: string;
  kill_switch_engaged: boolean;
  live_enabled: boolean;
  open_positions: number;
  risk_policy_version: string;
  failure_state?: string;
  requires_reconciliation?: boolean;
  durable_state?: DurableState;
}

export interface SessionStatus {
  state: string;
  as_of_ist: string;
  entries_allowed: boolean;
  square_off_warning: boolean;
  reason: string;
  next_transition_ist: string | null;
}

export interface ComponentHealth {
  name: string;
  status: string;
  detail: string;
}

export interface SystemHealth {
  status: string;
  live_enabled: boolean;
  components: ComponentHealth[];
  session: SessionStatus;
  failure_state: string;
  requires_reconciliation: boolean;
  kill_switch_engaged: boolean;
  durable_state: DurableState;
  alerts_external_configured: boolean;
}

export interface AlertItem {
  alert_id: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  title: string;
  message: string;
  source: string;
  external_delivery: string;
  ts: string;
}

export interface AlertsResponse {
  alerts: AlertItem[];
  external_configured: boolean;
  live_enabled: boolean;
}

export interface PaperPosition {
  position_id: string;
  symbol: string;
  side: string;
  quantity: number;
  avg_entry_paise: number;
  stop_loss_paise: number;
  strategy_id: string;
  mark_paise: number | null;
  unrealised_pnl_paise: number | null;
  risk_to_stop_paise: number | null;
}

export interface PaperOrder {
  proposal_id: string;
  symbol: string;
  side: string;
  quantity: number;
  fill_price_paise: number;
  costs_paise: number;
  state: string;
  ts: string;
}

export interface PaperPortfolio {
  mode: string;
  live_enabled: boolean;
  cash_paise: number;
  realised_pnl_paise: number;
  unrealised_pnl_paise: number | null;
  total_pnl_paise: number | null;
  equity_paise: number | null;
  open_positions: number;
  positions: PaperPosition[];
  orders: PaperOrder[];
  kill_switch_engaged: boolean;
  failure_state: string;
  requires_reconciliation: boolean;
  entries_allowed: boolean;
  durable_state: DurableState;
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

export function fetchSession(signal: AbortSignal): Promise<SessionStatus> {
  return getJson<SessionStatus>("/system/session", signal);
}

export function fetchSystemHealth(signal: AbortSignal): Promise<SystemHealth> {
  return getJson<SystemHealth>("/system/health", signal);
}

export function fetchAlerts(signal: AbortSignal): Promise<AlertsResponse> {
  return getJson<AlertsResponse>("/alerts?limit=20", signal);
}

export function fetchPaperPortfolio(signal: AbortSignal): Promise<PaperPortfolio> {
  return getJson<PaperPortfolio>("/paper/portfolio", signal);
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
