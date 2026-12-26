import type { Ipo, Size, Stage } from "./api";

const DAY = 86_400_000;
const at = (iso: string) => new Date(`${iso}T00:00:00`);
export const shortDay = (iso: string) => at(iso).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
const daysTo = (today: string, iso: string) => Math.round((at(iso).getTime() - at(today).getTime()) / DAY);
const inDays = (n: number) => (n === 0 ? "today" : n === 1 ? "tomorrow" : `in ${n} days`);

export const STAGES: Record<Stage, string> = { draft: "Draft prospectus", rhp: "Red herring prospectus", prospectus: "Final prospectus" };

/** Where the issue stands, in one sentence. */
export function phaseText(i: Pick<Ipo, "phase" | "stage" | "opens" | "closes">, today: string): string {
  if (i.phase === "open" && i.closes) return `Open for bids, closes ${inDays(daysTo(today, i.closes))}`;
  if (i.phase === "upcoming" && i.opens) return `Opens ${inDays(daysTo(today, i.opens))}`;
  if (i.phase === "closed") return i.closes ? `Bidding closed on ${shortDay(i.closes)}` : "Bidding has closed";
  if (i.phase === "draft") return "Draft filed, no bidding dates yet";
  return "Prospectus filed; check the document for bidding dates";
}

export const crore = (n: number) => `₹${n.toLocaleString("en-IN", { maximumFractionDigits: n < 100 ? 2 : 0 })} crore`;
/** Shares the way Indian documents say them: 1,27,36,000 is 1.27 crore, 9,00,000 is 9 lakh. */
export function shares(n: number): string {
  const [v, unit] = n >= 1e7 ? [n / 1e7, "crore"] : [n / 1e5, "lakh"];
  return `${v.toLocaleString("en-IN", { maximumFractionDigits: 2 })} ${unit} shares`;
}
const part = (money?: number, count?: number) => (money != null ? crore(money) : count != null ? shares(count) : null);

export function sizeText(s: Size | null | undefined): string | null {
  if (!s) return null;
  const total = part(s.total_crore, s.total_shares);
  if (total) return total;
  const fresh = part(s.fresh_crore, s.fresh_shares), sale = part(s.sale_crore, s.sale_shares);
  return fresh && sale ? `${fresh} new, plus ${sale} from owners` : null;
}
/** Share of the issue that goes to the company, when the document lets it be worked out. */
export function toCompany(s: Size | null | undefined): number | null {
  if (!s?.mode) return null;
  if (s.mode === "fresh") return 100;
  if (s.mode === "sale") return 0;
  for (const [a, b] of [[s.fresh_crore, s.sale_crore], [s.fresh_shares, s.sale_shares]]) if (a != null && b != null && a + b > 0) return Math.round((a / (a + b)) * 100);
  return null;
}
export function whoGetsIt(s: Size | null | undefined): string | null {
  const p = toCompany(s);
  if (p === 100) return "All to the company";
  if (p === 0) return "All to existing owners";
  if (p != null) return `${p}% to the company`;
  return s?.mode === "both" ? "Company and existing owners" : null;
}
/** "SHRIRAM FOOD INDUSTRY LIMITED" is easier to read as a name; short all-capital words may be initials. */
export const tidyName = (n: string) => (n === n.toUpperCase() ? n.replace(/[A-Z&]+/g, (w) => (w.length <= 3 ? w : w.charAt(0) + w.slice(1).toLowerCase())) : n);
export const ipoPath = (slug: string) => `/ipos/${slug}`;

export const plain = (n: number, places = 1) => `${n < 0 ? "−" : ""}${Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: places, maximumFractionDigits: places })}`;
/** Both lists run newest first, as the document prints them. */
export function versusLastYear(values: number[], years: number[]): string | null {
  const [now, before] = values;
  if (now == null || before == null || before <= 0 || now < 0) return null;
  const change = Math.round((now / before - 1) * 100);
  if (change === 0) return `About the same as in ${years[1]}`;
  if (change >= 100) return `${plain(now / before)} times the ${years[1]} figure`;
  return `${Math.abs(change)}% ${change > 0 ? "higher" : "lower"} than in ${years[1]}`;
}
export function keptText(revenue: number[], profit: number[]): string | null {
  const per = (i: number) => (revenue[i]! > 0 && profit[i] != null ? (profit[i]! / revenue[i]!) * 100 : null);
  const say = (v: number) => `₹${plain(Math.abs(v))} ${v < 0 ? "lost" : "kept"}`;
  const now = per(0), before = per(1);
  if (now == null) return null;
  return `${say(now)} per ₹100 of revenue${before == null ? "" : `, against ${say(before)} the year before`}`;
}
