import { useEffect, useState } from "react";
import {
  fetchDataHealth,
  fetchHealth,
  fetchResearchRun,
  fetchSystemState,
  type DataHealth,
  type ResearchRun,
  type SystemState,
} from "./api";
import { ChartPanel } from "./components/ChartPanel";
import { Header } from "./components/Header";
import {
  BacktestPanel,
  DataHealthPanel,
  JournalPanel,
  OpportunityPanel,
  PortfolioPanel,
  RegimePanel,
  type JournalDisplayEntry,
} from "./components/Panels";
import {
  demoBacktest,
  demoDataHealth,
  demoJournal,
  demoOpportunities,
  demoRegime,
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
  const [symbol, setSymbol] = useState("RELIANCE");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const [health, systemState, healthData, run] = await Promise.all([
          fetchHealth(controller.signal),
          fetchSystemState(controller.signal),
          fetchDataHealth(controller.signal),
          fetchResearchRun(controller.signal),
        ]);
        setVersion(health.version);
        setState(systemState);
        setDataHealth(healthData);
        setResearch(run);
        setApiOnline(true);
      } catch {
        if (!controller.signal.aborted) setApiOnline(false);
      }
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
        <PortfolioPanel state={state} badge={apiOnline ? undefined : "DEMO"} />
        <DataHealthPanel health={dataHealth} badge={apiOnline ? undefined : "DEMO"} />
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
