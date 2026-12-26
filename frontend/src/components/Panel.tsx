import type { ReactNode } from "react";

interface PanelProps {
  title: string;
  badge?: string;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, badge, children, className }: PanelProps) {
  return (
    <section className={`panel ${className ?? ""}`} aria-label={title}>
      <header className="panel-head">
        <h2>{title}</h2>
        {badge ? <span className="panel-badge">{badge}</span> : null}
      </header>
      <div className="panel-body">{children}</div>
    </section>
  );
}
