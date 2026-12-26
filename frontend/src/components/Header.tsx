import type { SystemState } from "../api";

interface HeaderProps {
  state: SystemState;
  apiOnline: boolean;
  version: string | null;
  synthetic: boolean;
}

export function Header({ state, apiOnline, version, synthetic }: HeaderProps) {
  return (
    <header className="topbar">
      <div className="brand">
        <span className="logo" aria-hidden="true">IWM$</span>
        <span className="brand-sub">Market Intelligence Terminal</span>
      </div>
      <div className="topbar-status" role="status" aria-label="System status">
        <span className="badge badge-paper">PAPER MODE</span>
        <span className="badge badge-live-off">LIVE DISABLED</span>
        <span className={`badge ${apiOnline ? "badge-ok" : "badge-demo"}`}>
          {apiOnline ? "API ONLINE" : "DEMO DATA — API OFFLINE"}
        </span>
        {synthetic ? <span className="badge badge-demo">SYNTHETIC DATA</span> : null}
        <span className="stat">State <strong>{state.system_state}</strong></span>
        <span className="stat">
          Kill switch{" "}
          <strong className={state.kill_switch_engaged ? "neg" : "pos"}>
            {state.kill_switch_engaged ? "ENGAGED" : "OFF"}
          </strong>
        </span>
        <span className="stat">Risk policy <strong>{state.risk_policy_version}</strong></span>
        {version ? <span className="stat">v{version}</span> : null}
      </div>
    </header>
  );
}
