import type { FundBrief, Period, Standing } from "./api";

export const PERIODS = [{ id: "1y", label: "1 year" }, { id: "3y", label: "3 years" }, { id: "5y", label: "5 years" }] as const;
export const YEARS: Record<Period, number> = { "1y": 1, "3y": 3, "5y": 5 };

export function ordinal(n: number): string {
  const tens = n % 100;
  if (tens >= 11 && tens <= 13) return `${n}th`;
  return `${n}${["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
}
/** Category name inside a sentence: "Flexi cap" becomes "flexi cap", "ELSS tax saver" stays. */
export const inSentence = (category: string) => (/^[A-Z]{2}/.test(category) ? category : category.charAt(0).toLowerCase() + category.slice(1));
export const standingText = (s: Standing, category: string, period: Period) => `${ordinal(s.rank)} of ${s.of} ${inSentence(category)} funds by ${YEARS[period]}-year return`;
export const planName = (f: Pick<FundBrief, "plan" | "option_label">) => [f.plan === "direct" ? "Direct" : f.plan === "regular" ? "Regular" : null, f.option_label].filter(Boolean).join(", ");
export const pct = (n: number | null | undefined) => (n == null ? "—" : `${n < 0 ? "−" : ""}${Math.abs(n).toFixed(2)}%`);
export const fundPath = (code: number) => `/funds/${code}`;
