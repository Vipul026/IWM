import type { Candle } from "../api";
import { emaSeries, linePoints, priceScale } from "../lib/chart";
import { formatPaise } from "../lib/format";
import { Panel } from "./Panel";

const WIDTH = 720;
const HEIGHT = 240;
const VISIBLE = 90;

interface ChartPanelProps {
  candlesBySymbol: Record<string, Candle[]>;
  symbols: string[];
  selected: string;
  onSelect: (symbol: string) => void;
  badge?: string;
  regimeLabel?: string;
}

export function ChartPanel({
  candlesBySymbol,
  symbols,
  selected,
  onSelect,
  badge,
  regimeLabel,
}: ChartPanelProps) {
  const all = candlesBySymbol[selected] ?? [];
  const candles = all.slice(-VISIBLE);
  const scale = priceScale(candles, HEIGHT);
  const closes = candles.map((c) => c.close_paise);
  const ema9 = linePoints(emaSeries(closes, 9), WIDTH, scale);
  const ema21 = linePoints(emaSeries(closes, 21), WIDTH, scale);
  const step = candles.length ? WIDTH / candles.length : WIDTH;
  const bodyWidth = Math.max(1, step * 0.6);
  const last = candles[candles.length - 1];

  return (
    <Panel title="Price Chart — daily candles + EMA9/21" badge={badge} className="panel-wide">
      <div className="symbol-selector" role="group" aria-label="Chart symbol">
        {symbols.map((symbol) => (
          <button
            key={symbol}
            type="button"
            className={`symbol-btn ${symbol === selected ? "symbol-btn-active" : ""}`}
            aria-pressed={symbol === selected}
            onClick={() => onSelect(symbol)}
          >
            {symbol}
          </button>
        ))}
        <span className="muted">
          {selected}
          {regimeLabel ? ` · ${regimeLabel.replaceAll("_", " ")}` : ""}
          {last ? ` · last ${formatPaise(last.close_paise)}` : ""}
        </span>
      </div>
      {candles.length === 0 ? (
        <p className="note">No candles available (API offline). Start the backend to load the synthetic pipeline.</p>
      ) : (
        <svg
          className="chart"
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${selected} daily candlestick chart, ${candles.length} candles, high ${formatPaise(scale.max)}, low ${formatPaise(scale.min)}`}
        >
          {candles.map((candle, i) => {
            const x = i * step + step / 2;
            const up = candle.close_paise >= candle.open_paise;
            const color = up ? "var(--pos)" : "var(--neg)";
            const top = scale.y(Math.max(candle.open_paise, candle.close_paise));
            const bottom = scale.y(Math.min(candle.open_paise, candle.close_paise));
            return (
              <g key={candle.ts}>
                <line x1={x} x2={x} y1={scale.y(candle.high_paise)} y2={scale.y(candle.low_paise)} stroke={color} strokeWidth="1" />
                <rect x={x - bodyWidth / 2} y={top} width={bodyWidth} height={Math.max(1, bottom - top)} fill={color} />
              </g>
            );
          })}
          <polyline points={ema21} fill="none" stroke="var(--warn)" strokeWidth="1.5" />
          <polyline points={ema9} fill="none" stroke="var(--accent)" strokeWidth="1.5" />
          <text x="6" y="14" className="chart-label">{formatPaise(scale.max)}</text>
          <text x="6" y={HEIGHT - 6} className="chart-label">{formatPaise(scale.min)}</text>
        </svg>
      )}
      <p className="note">
        Green EMA9, amber EMA21. Synthetic daily candles — shape only, not market data.
      </p>
    </Panel>
  );
}
