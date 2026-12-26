export type Decision = "TRADE" | "WATCH" | "SKIP";

export function formatPaise(paise: number | null | undefined): string {
  if (paise === null || paise === undefined || Number.isNaN(paise)) return "—";
  const rupees = paise / 100;
  return `₹${rupees.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatPct(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(0);
}

export function formatR(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(2)}R`;
}

export function decisionClass(decision: Decision): string {
  switch (decision) {
    case "TRADE":
      return "badge badge-trade";
    case "WATCH":
      return "badge badge-watch";
    case "SKIP":
      return "badge badge-skip";
  }
}

export function signedClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "num";
  return value > 0 ? "num pos" : "num neg";
}
