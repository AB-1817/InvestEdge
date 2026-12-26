/** Wording and units for a company's reported figures, shared by the IPO and earnings pages. */
export const plain = (n: number, places = 1) => `${n < 0 ? "−" : ""}${Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: places, maximumFractionDigits: places })}`;

/** "8% higher than in 2025". Null when a percentage would mean nothing: a missing figure, or a loss on either side. */
export function changeText(now: number | null | undefined, before: number | null | undefined, when: string): string | null {
  if (now == null || before == null || before <= 0 || now < 0) return null;
  const change = Math.round((now / before - 1) * 100);
  if (change === 0) return `About the same as ${when}`;
  if (change >= 100) return `${plain(now / before)} times as much as ${when}`;
  return `${Math.abs(change)}% ${change > 0 ? "higher" : "lower"} than ${when}`;
}

/** Profit out of every 100 of revenue. */
export const margin = (revenue: number | null | undefined, profit: number | null | undefined) => (revenue != null && revenue > 0 && profit != null ? (profit / revenue) * 100 : null);

export function keptText(revenue: (number | null)[], profit: (number | null)[], sign = "₹"): string | null {
  const say = (v: number) => `${sign}${plain(Math.abs(v))} ${v < 0 ? "lost" : "kept"}`;
  const now = margin(revenue[0], profit[0]), before = margin(revenue[1], profit[1]);
  if (now == null) return null;
  return `${say(now)} per ${sign}100 of revenue${before == null ? "" : `, against ${say(before)} the year before`}`;
}

export interface Scale { unit: string; by: number; places?: number }
/** The unit one chart is drawn in. Six-figure crores are easier to read as lakh crore. */
export function scaleFor(values: (number | null)[], currency: string, unit: string): Scale {
  const biggest = Math.max(0, ...values.map((v) => Math.abs(v ?? 0)));
  const sign = moneySign(currency);
  if (currency === "INR" && unit === "crore" && biggest >= 100_000) return { unit: "₹ lakh crore", by: 100_000, places: 2 };
  return { unit: `${sign.trim()} ${unit}`, by: 1 };
}
export const moneySign = (currency: string) => (currency === "INR" ? "₹" : currency === "USD" ? "US$" : `${currency} `);

const month = (end: string, offset = 0) => new Date(Number(end.slice(0, 4)), Number(end.slice(5, 7)) - 1 + offset, 1);
const short = (d: Date) => d.toLocaleDateString("en-IN", { month: "short" }).slice(0, 3);
/** "2026-09" -> "Jul–Sep 2026": the three months a quarter covers. */
export const quarterName = (end: string) => `${short(month(end, -2))}–${short(month(end))} ${end.slice(0, 4)}`;
export const yearBefore = (end: string) => `${Number(end.slice(0, 4)) - 1}${end.slice(4)}`;
