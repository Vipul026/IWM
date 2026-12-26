import type {
  AlertsResponse,
  BacktestSummary,
  DataHealth,
  Opportunity,
  PaperPortfolio,
  Regime,
  SessionStatus,
  SystemHealth,
} from "../api";
import { decisionClass, formatPaise, formatPct, formatR, formatScore, signedClass } from "../lib/format";
import { Panel } from "./Panel";

export function RegimePanel({ regime, badge }: { regime: Regime; badge?: string }) {
  return (
    <Panel title="Market Regime" badge={badge}>
      <div className="regime-name">{regime.regime.replaceAll("_", " ")}</div>
      <dl className="kv">
        <div><dt>Confidence</dt><dd className="num">{formatPct(regime.confidence * 100, 0)}</dd></div>
        <div><dt>Probability</dt><dd className="num">uncalibrated</dd></div>
        <div><dt>Feature version</dt><dd className="num">{regime.feature_version}</dd></div>
      </dl>
      <ul className="reasons">
        {regime.reasons.map((reason) => <li key={reason}>{reason}</li>)}
      </ul>
    </Panel>
  );
}

export function OpportunityPanel({ rows, badge }: { rows: Opportunity[]; badge?: string }) {
  return (
    <Panel title="Opportunities — TRADE / WATCH / SKIP" badge={badge} className="panel-wide">
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Decision</th><th scope="col">Symbol</th><th scope="col">Scanner</th>
              <th scope="col">Side</th><th scope="col">Score</th><th scope="col">Confidence</th>
              <th scope="col">Expected</th><th scope="col">Quality</th><th scope="col">Reasons</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.symbol}-${row.scanner_id ?? "none"}`}>
                <td><span className={decisionClass(row.decision)}>{row.decision}</span></td>
                <td className="symbol">{row.symbol}</td>
                <td>{row.scanner_id ?? "—"}</td>
                <td>{row.side ?? "—"}</td>
                <td className="num">{formatScore(row.ranking_score)}</td>
                <td className="num">{row.confidence === null ? "—" : formatPct(row.confidence * 100, 0)}</td>
                <td className="num">{formatR(row.expected_r)}</td>
                <td className="num">{formatScore(row.quality_score)}</td>
                <td className="reasons-cell">{row.reasons.join("; ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">Probability is deliberately uncalibrated — scores are rankings, not odds. No-trade is a first-class decision.</p>
    </Panel>
  );
}

export function PortfolioPanel({
  portfolio,
  badge,
}: {
  portfolio: PaperPortfolio;
  badge?: string;
}) {
  const durable = portfolio.durable_state;
  return (
    <Panel title="Paper Portfolio (durable)" badge={badge} className="panel-wide">
      <dl className="kv">
        <div><dt>Cash</dt><dd className="num">{formatPaise(portfolio.cash_paise)}</dd></div>
        <div><dt>Equity</dt><dd className="num">{formatPaise(portfolio.equity_paise)}</dd></div>
        <div>
          <dt>Realised PnL</dt>
          <dd className={signedClass(portfolio.realised_pnl_paise)}>
            {formatPaise(portfolio.realised_pnl_paise)}
          </dd>
        </div>
        <div>
          <dt>Unrealised PnL</dt>
          <dd className={signedClass(portfolio.unrealised_pnl_paise)}>
            {formatPaise(portfolio.unrealised_pnl_paise)}
          </dd>
        </div>
        <div>
          <dt>Total PnL</dt>
          <dd className={signedClass(portfolio.total_pnl_paise)}>
            {formatPaise(portfolio.total_pnl_paise)}
          </dd>
        </div>
        <div><dt>Open positions</dt><dd className="num">{portfolio.open_positions}</dd></div>
        <div><dt>Orders (fills)</dt><dd className="num">{portfolio.orders.length}</dd></div>
        <div><dt>Entries allowed</dt><dd>{portfolio.entries_allowed ? "YES" : "NO"}</dd></div>
      </dl>
      {portfolio.positions.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Symbol</th><th scope="col">Side</th><th scope="col">Qty</th>
                <th scope="col">Avg entry</th><th scope="col">Stop</th><th scope="col">Mark</th>
                <th scope="col">Unrealised</th><th scope="col">Strategy</th>
              </tr>
            </thead>
            <tbody>
              {portfolio.positions.map((pos) => (
                <tr key={pos.position_id}>
                  <td className="symbol">{pos.symbol}</td>
                  <td>{pos.side}</td>
                  <td className="num">{pos.quantity}</td>
                  <td className="num">{formatPaise(pos.avg_entry_paise)}</td>
                  <td className="num">{formatPaise(pos.stop_loss_paise)}</td>
                  <td className="num">{formatPaise(pos.mark_paise)}</td>
                  <td className={signedClass(pos.unrealised_pnl_paise)}>
                    {formatPaise(pos.unrealised_pnl_paise)}
                  </td>
                  <td>{pos.strategy_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="note">No open paper positions. Fills through the Guardian appear here and survive restarts.</p>
      )}
      <p className="note">
        Durable state: {durable.state_file} (schema v{durable.schema_version})
        {durable.restored_on_startup ? ", restored on startup" : ""}
        {durable.corrupt ? ` — CORRUPT: ${durable.corrupt_detail ?? "unknown"}` : ""}.
        Missing marks show PnL as unknown (—), never zero. Live execution DISABLED.
      </p>
    </Panel>
  );
}

export function OpsPanel({
  session,
  health,
  badge,
}: {
  session: SessionStatus;
  health: SystemHealth;
  badge?: string;
}) {
  const durable = health.durable_state;
  return (
    <Panel title="Operations — Session & Failure" badge={badge}>
      <div className="regime-name">{session.state.replaceAll("_", " ")}</div>
      <dl className="kv">
        <div><dt>Entries allowed</dt><dd>{session.entries_allowed ? "YES" : "NO"}</dd></div>
        <div><dt>Square-off warning</dt><dd>{session.square_off_warning ? "YES" : "NO"}</dd></div>
        <div><dt>Failure state</dt><dd>{health.failure_state.replaceAll("_", " ")}</dd></div>
        <div>
          <dt>Reconciliation</dt>
          <dd className={health.requires_reconciliation ? "neg" : undefined}>
            {health.requires_reconciliation ? "REQUIRED" : "not pending"}
          </dd>
        </div>
        <div>
          <dt>Kill switch</dt>
          <dd className={health.kill_switch_engaged ? "neg" : "pos"}>
            {health.kill_switch_engaged ? "ENGAGED" : "OFF"}
          </dd>
        </div>
        <div><dt>Overall health</dt><dd>{health.status.toUpperCase()}</dd></div>
        <div><dt>Next transition (IST)</dt><dd className="num">{session.next_transition_ist ?? "—"}</dd></div>
        <div><dt>State schema</dt><dd className="num">v{durable.schema_version}</dd></div>
      </dl>
      <p className="note">{session.reason}. As of {session.as_of_ist}.</p>
      {health.requires_reconciliation ? (
        <p className="note neg">
          Restart recovery: new entries stay blocked until reconciliation passes
          (POST /system/reconcile). Nothing auto-liquidates.
        </p>
      ) : null}
      {durable.corrupt ? (
        <p className="note neg">Paper state CORRUPT — halted fail-closed. Restore from backup; the suspect file is preserved.</p>
      ) : null}
      <ul className="provider-list">
        {health.components.map((component) => (
          <li key={component.name}>
            <span
              className={`dot ${component.status === "ok" ? "dot-ok" : "dot-off"}`}
              aria-hidden="true"
            />
            <span className="symbol">{component.name}</span>
            <span className="muted">{component.status}</span>
            <span className="muted detail">{component.detail}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

const severityClass: Record<string, string> = {
  INFO: "badge badge-skip",
  WARNING: "badge badge-watch",
  CRITICAL: "badge badge-live-off",
};

export function AlertsPanel({
  alerts,
  badge,
}: {
  alerts: AlertsResponse;
  badge?: string;
}) {
  return (
    <Panel title="Alerts" badge={badge}>
      {alerts.alerts.length === 0 ? (
        <p className="note">No alerts recorded. External (Telegram) delivery is {alerts.external_configured ? "configured" : "not configured"}.</p>
      ) : (
        <ul className="journal-list">
          {alerts.alerts.map((alert) => (
            <li key={alert.alert_id}>
              <span className={severityClass[alert.severity] ?? "badge badge-skip"}>
                {alert.severity}
              </span>
              <span className="symbol">{alert.title}</span>
              <span className="muted">{alert.message}</span>
              <span className="num muted">{alert.ts.slice(0, 19).replace("T", " ")}</span>
              <span className="muted detail">{alert.source} · {alert.external_delivery}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="note">Alert text is secret-redacted before storage or delivery.</p>
    </Panel>
  );
}

export function DataHealthPanel({ health, badge }: { health: DataHealth; badge?: string }) {
  return (
    <Panel title="Data Health" badge={badge}>
      <ul className="provider-list">
        {health.providers.map((provider) => (
          <li key={provider.name}>
            <span className={`dot ${provider.connected ? "dot-ok" : "dot-off"}`} aria-hidden="true" />
            <span className="symbol">{provider.name}</span>
            <span className="muted">{provider.configured ? "configured" : "not configured"}</span>
            <span className="muted detail">{provider.detail}</span>
          </li>
        ))}
      </ul>
      <p className="note">Provider credentials come from backend environment variables only and are never shown here.</p>
    </Panel>
  );
}

export function BacktestPanel({ summary, badge }: { summary: BacktestSummary; badge?: string }) {
  const m = summary.metrics;
  return (
    <Panel title="Backtest Summary" badge={badge}>
      <dl className="kv">
        <div><dt>Strategy</dt><dd>{summary.strategy_id}</dd></div>
        <div><dt>Trades</dt><dd className="num">{m.trades ?? 0}</dd></div>
        <div><dt>Win rate</dt><dd className="num">{formatPct((m.win_rate ?? 0) * 100, 0)}</dd></div>
        <div><dt>Expectancy</dt><dd className="num">{formatR(m.expectancy_r)}</dd></div>
        <div><dt>Profit factor</dt><dd className="num">{(m.profit_factor ?? 0).toFixed(2)}</dd></div>
        <div><dt>Max drawdown</dt><dd className="num">{formatPct(m.max_drawdown_pct)}</dd></div>
        <div><dt>Skipped</dt><dd className="num">{summary.skipped_opportunities}</dd></div>
        <div><dt>Net PnL</dt><dd className="num">{formatPaise(m.net_pnl_paise)}</dd></div>
        <div><dt>Return</dt><dd className="num">{formatPct(m.return_pct, 2)}</dd></div>
        <div><dt>Validation</dt><dd>{summary.validation.profile_passed ? "PASSED" : "NOT PASSED"}</dd></div>
      </dl>
      <p className="note">Baseline strategies are unproven until out-of-sample and paper evidence says otherwise. Synthetic backtest results are pipeline checks, not market evidence.</p>
    </Panel>
  );
}

export interface JournalDisplayEntry {
  time: string;
  symbol: string;
  decision: string;
  note: string;
}

export function JournalPanel({ entries, badge }: { entries: JournalDisplayEntry[]; badge?: string }) {
  return (
    <Panel title="Decision Journal" badge={badge}>
      <ul className="journal-list">
        {entries.map((entry, index) => (
          <li key={`${entry.symbol}-${index}`}>
            <span className="num muted">{entry.time}</span>
            <span className="symbol">{entry.symbol}</span>
            <span>{entry.decision}</span>
            <span className="muted">{entry.note}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
