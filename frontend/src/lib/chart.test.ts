import { describe, expect, it } from "vitest";
import { emaSeries, linePoints, priceScale, type ChartCandle } from "./chart";

const candles: ChartCandle[] = [
  { open_paise: 100, high_paise: 120, low_paise: 90, close_paise: 110 },
  { open_paise: 110, high_paise: 130, low_paise: 105, close_paise: 125 },
];

describe("chart scaling", () => {
  it("maps max price near top and min near bottom", () => {
    const scale = priceScale(candles, 200, 10);
    expect(scale.min).toBe(90);
    expect(scale.max).toBe(130);
    expect(scale.y(130)).toBeCloseTo(10);
    expect(scale.y(90)).toBeCloseTo(190);
    expect(scale.y(110)).toBeCloseTo(100);
  });
  it("handles empty and flat series without NaN", () => {
    expect(priceScale([], 100).y(5)).toBe(50);
    const flat = priceScale(
      [{ open_paise: 50, high_paise: 50, low_paise: 50, close_paise: 50 }],
      100,
    );
    expect(Number.isFinite(flat.y(50))).toBe(true);
  });
  it("ema warms up with nulls then tracks", () => {
    const ema = emaSeries([10, 10, 10, 10], 3);
    expect(ema[0]).toBeNull();
    expect(ema[1]).toBeNull();
    expect(ema[2]).toBeCloseTo(10);
    expect(emaSeries([0, 10], 2)[1]).toBeCloseTo(20 / 3);
  });
  it("line points skip null warmup values", () => {
    const scale = priceScale(candles, 100, 0);
    const points = linePoints([null, 110, 125], 300, scale);
    expect(points.split(" ")).toHaveLength(2);
    expect(points.startsWith("150.0,")).toBe(true);
  });
});
