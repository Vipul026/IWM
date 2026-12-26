import type { BacktestSummary, DataHealth, Opportunity, Regime, SystemState } from "../api";
import { decisionClass, formatPaise, formatPct, formatR, formatScore } from "../lib/format";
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

export function PortfolioPanel({ state, badge }: { state: SystemState; badge?: string }) {
  return (
    <Panel title="Paper Portfolio" badge={badge}>
      <dl className="kv">
        <div><dt>Open positions</dt><dd className="num">{state.open_positions}</dd></div>
        <div><dt>Mode</dt><dd>PAPER</dd></div>
        <div><dt>Live execution</dt><dd className="neg">DISABLED</dd></div>
      </dl>
      <p className="note">Positions appear here once paper proposals fill through the Guardian. Nothing here can place a live order.</p>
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
