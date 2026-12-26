import { describe, expect, it } from "vitest";
import { decisionClass, formatPaise, formatPct, formatR, signedClass } from "./format";

describe("format helpers", () => {
  it("formats paise as rupees", () => {
    expect(formatPaise(123456)).toContain("1,234.56");
    expect(formatPaise(null)).toBe("—");
  });
  it("formats pct and R, missing as dash", () => {
    expect(formatPct(62.34)).toBe("62.3%");
    expect(formatR(1.5)).toBe("1.50R");
    expect(formatR(undefined)).toBe("—");
  });
  it("maps decisions to badge classes", () => {
    expect(decisionClass("TRADE")).toContain("badge-trade");
    expect(decisionClass("WATCH")).toContain("badge-watch");
    expect(decisionClass("SKIP")).toContain("badge-skip");
  });
  it("signs numbers for market semantics", () => {
    expect(signedClass(1)).toContain("pos");
    expect(signedClass(-1)).toContain("neg");
    expect(signedClass(0)).toBe("num");
  });
});
