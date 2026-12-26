import { useEffect, useState } from "react";
import {
  fetchAlerts,
  fetchDataHealth,
  fetchHealth,
  fetchPaperPortfolio,
  fetchResearchRun,
  fetchSession,
  fetchSystemHealth,
  fetchSystemState,
  type AlertsResponse,
  type DataHealth,
  type PaperPortfolio,
  type ResearchRun,
  type SessionStatus,
  type SystemHealth,
  type SystemState,
} from "./api";
import { ChartPanel } from "./components/ChartPanel";
import { Header } from "./components/Header";
import {
  AlertsPanel,
  BacktestPanel,
  DataHealthPanel,
  JournalPanel,
  OpportunityPanel,
  OpsPanel,
  PortfolioPanel,
  RegimePanel,
  type JournalDisplayEntry,
} from "./components/Panels";
import {
  demoAlerts,
  demoBacktest,
  demoDataHealth,
  demoJournal,
  demoOpportunities,
  demoPortfolio,
  demoRegime,
  demoSession,
  demoSystemHealth,
  demoSystemState,
} from "./lib/demo";

function journalDisplay(run: ResearchRun): JournalDisplayEntry[] {
  return run.journal.entries.map((entry) => ({
    time: entry.ts.slice(0, 10),
    symbol: entry.symbol,
    decision: entry.decision ?? entry.kind.toUpperCase(),
    note:
      entry.kind === "trade"
        ? `${entry.reasons.join("; ")} · ${entry.realised_r?.toFixed(2) ?? "—"}R`
        : entry.reasons.slice(0, 2).join("; "),
  }));
}

export default function App() {
  const [apiOnline, setApiOnline] = useState(false);
  const [version, setVersion] = useState<string | null>(null);
  const [state, setState] = useState<SystemState>(demoSystemState);
  const [dataHealth, setDataHealth] = useState<DataHealth>(demoDataHealth);
  const [research, setResearch] = useState<ResearchRun | null>(null);
  const [session, setSession] = useState<SessionStatus>(demoSession);
  const [systemHealth, setSystemHealth] = useState<SystemHealth>(demoSystemHealth);
  const [alerts, setAlerts] = useState<AlertsResponse>(demoAlerts);
  const [portfolio, setPortfolio] = useState<PaperPortfolio>(demoPortfolio);
  const [symbol, setSymbol] = useState("RELIANCE");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      // allSettled: ops/portfolio panels stay live even if the
      // synthetic research run fails, and vice versa.
      const [health, systemState, healthData, run, sessionStatus, opsHealth, alertList, paper] =
        await Promise.allSettled([
          fetchHealth(controller.signal),
          fetchSystemState(controller.signal),
          fetchDataHealth(controller.signal),
          fetchResearchRun(controller.signal),
          fetchSession(controller.signal),
          fetchSystemHealth(controller.signal),
          fetchAlerts(controller.signal),
          fetchPaperPortfolio(controller.signal),
        ]);
      if (controller.signal.aborted) return;
      if (health.status === "fulfilled") {
        setVersion(health.value.version);
        setApiOnline(true);
      } else {
        setApiOnline(false);
      }
      if (systemState.status === "fulfilled") setState(systemState.value);
      if (healthData.status === "fulfilled") setDataHealth(healthData.value);
      if (run.status === "fulfilled") setResearch(run.value);
      if (sessionStatus.status === "fulfilled") setSession(sessionStatus.value);
      if (opsHealth.status === "fulfilled") setSystemHealth(opsHealth.value);
      if (alertList.status === "fulfilled") setAlerts(alertList.value);
      if (paper.status === "fulfilled") setPortfolio(paper.value);
    }
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);

  const synthetic = apiOnline && research !== null && research.synthetic;
  const badge = synthetic ? "SYNTHETIC" : "DEMO";
  const symbols = research?.metadata.symbols ?? ["NIFTY", "RELIANCE", "TCS", "HDFCBANK", "INFY"];

  return (
    <div className="app">
      <Header state={state} apiOnline={apiOnline} version={version} synthetic={synthetic} />
      <main className="grid">
        <RegimePanel regime={research?.regime ?? demoRegime} badge={badge} />
        <OpsPanel session={session} health={systemHealth} badge={apiOnline ? undefined : "DEMO"} />
        <DataHealthPanel health={dataHealth} badge={apiOnline ? undefined : "DEMO"} />
        <PortfolioPanel portfolio={portfolio} badge={apiOnline ? undefined : "DEMO"} />
        <AlertsPanel alerts={alerts} badge={apiOnline ? undefined : "DEMO"} />
        <ChartPanel
          candlesBySymbol={research?.candles_by_symbol ?? {}}
          symbols={symbols}
          selected={symbol}
          onSelect={setSymbol}
          badge={badge}
          regimeLabel={research?.metadata.regime_labels[symbol]}
        />
        <OpportunityPanel rows={research?.opportunities ?? demoOpportunities} badge={badge} />
        <BacktestPanel summary={research?.backtest ?? demoBacktest} badge={badge} />
        <JournalPanel
          entries={research ? journalDisplay(research) : demoJournal}
          badge={badge}
        />
      </main>
      <footer className="footer">
        IWM$ is private and paper-only.{" "}
        {synthetic
          ? "Panels show real engine output computed on deterministic SYNTHETIC data — not market data, not evidence of edge. "
          : "API offline: DEMO placeholder data. "}
        Probability is uncalibrated. No guaranteed returns. Live execution stays
        disabled until separately authorised.
      </footer>
    </div>
  );
}
