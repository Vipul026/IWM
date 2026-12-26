/** Pure chart math for the synthetic candlestick panel (unit-tested). */

export interface ChartCandle {
  open_paise: number;
  high_paise: number;
  low_paise: number;
  close_paise: number;
}

export interface PriceScale {
  min: number;
  max: number;
  /** Map a price (paise) to an SVG y coordinate. */
  y: (price: number) => number;
}

export function priceScale(
  candles: ChartCandle[],
  height: number,
  padding = 8,
): PriceScale {
  if (candles.length === 0) {
    return { min: 0, max: 1, y: () => height / 2 };
  }
  let min = Math.min(...candles.map((c) => c.low_paise));
  let max = Math.max(...candles.map((c) => c.high_paise));
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const span = max - min;
  const usable = Math.max(1, height - padding * 2);
  return {
    min,
    max,
    y: (price: number) => padding + ((max - price) / span) * usable,
  };
}

/** EMA aligned to input; null until the period is warmed up. */
export function emaSeries(values: number[], period: number): (number | null)[] {
  if (period <= 0) throw new Error("period must be positive");
  const k = 2 / (period + 1);
  let current = values[0] ?? 0;
  return values.map((value, i) => {
    current = i === 0 ? value : value * k + current * (1 - k);
    return i >= period - 1 ? current : null;
  });
}

export function linePoints(
  values: (number | null)[],
  width: number,
  scale: PriceScale,
): string {
  if (values.length === 0) return "";
  const step = width / values.length;
  return values
    .map((value, i) =>
      value === null ? null : `${(i * step + step / 2).toFixed(1)},${scale.y(value).toFixed(1)}`,
    )
    .filter((point): point is string => point !== null)
    .join(" ");
}
