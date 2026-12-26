import { useEffect, useState } from "react";
import {
  fetchDataHealth,
  fetchHealth,
  fetchSystemState,
  type DataHealth,
  type SystemState,
} from "./api";
import { Header } from "./components/Header";
import {
  BacktestPanel,
  DataHealthPanel,
  JournalPanel,
  OpportunityPanel,
  PortfolioPanel,
  RegimePanel,
} from "./components/Panels";
import {
  demoBacktest,
  demoDataHealth,
  demoJournal,
  demoOpportunities,
  demoRegime,
  demoSystemState,
} from "./lib/demo";

export default function App() {
  const [apiOnline, setApiOnline] = useState(false);
  const [version, setVersion] = useState<string | null>(null);
  const [state, setState] = useState<SystemState>(demoSystemState);
  const [dataHealth, setDataHealth] = useState<DataHealth>(demoDataHealth);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const [health, systemState, healthData] = await Promise.all([
          fetchHealth(controller.signal),
          fetchSystemState(controller.signal),
          fetchDataHealth(controller.signal),
        ]);
        setVersion(health.version);
        setState(systemState);
        setDataHealth(healthData);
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

  const demo = !apiOnline;

  return (
    <div className="app">
      <Header state={state} apiOnline={apiOnline} version={version} />
      <main className="grid">
        <RegimePanel regime={demoRegime} demo />
        <PortfolioPanel state={state} demo={demo} />
        <DataHealthPanel health={dataHealth} demo={demo} />
        <OpportunityPanel rows={demoOpportunities} demo />
        <BacktestPanel summary={demoBacktest} demo />
        <JournalPanel entries={demoJournal} demo />
      </main>
      <footer className="footer">
        IWM$ is private and paper-only. AI output is probabilistic evidence, not fact.
        No guaranteed returns. Live execution stays disabled until separately authorised.
      </footer>
    </div>
  );
}
