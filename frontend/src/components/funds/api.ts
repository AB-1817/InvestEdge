import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../api";

export type Plan = "direct" | "regular";
export type Period = "1y" | "3y" | "5y";
export type Returns = Partial<Record<Period, number>>;
export interface Stamp { source: string; as_of: string }

export interface FundBrief {
  code: number;
  name: string;
  house: string;
  plan: Plan | null;
  option: string;
  option_label: string;
  category: string;
  group: string;
  nav: number;
  nav_date: string;
  returns: Returns;
}
export interface Standing { rank: number; of: number; median: number }
export interface PlanGap { period: Period; direct_code: number; regular_code: number; direct_pct: number; regular_pct: number; gap: number }
export interface FundDetail extends FundBrief, Stamp {
  isin: string | null;
  rankable: boolean;
  change_pct: number | null;
  standing: Partial<Record<Period, Standing>>;
  plan_gap: PlanGap | null;
  variants: FundBrief[];
}
export interface FundCategory { group: string; name: string; rankable: boolean; funds: number }
export interface Rankings extends Stamp {
  status: "ok" | "not_ranked";
  category: FundCategory;
  plan: Plan;
  period: Period;
  funds: (FundBrief & { rank: number })[];
  without_history: number;
  reason?: string;
}
export type HistoryRange = "1y" | "3y" | "5y" | "max";
export interface NavPoint { time: string; nav: number }
export interface FundHistory extends Stamp {
  code: number;
  range: HistoryRange;
  from: string;
  to: string;
  first: string;
  series: NavPoint[];
  payouts_excluded: boolean;
  worst_fall: { pct: number; from: string; to: string; recovered: string | null } | null;
  volatility_pct: number | null;
  rolling: { years: number; periods: number; worst: number; middle: number; best: number; loss_share: number } | null;
  sip: { years: number; monthly: number; invested: number; value: number; yearly_pct: number }[];
}
export interface MyFund extends FundBrief {
  units: number;
  avg_nav: number;
  value: number;
  invested: number;
  gain: number;
  gain_pct: number;
  day_change: number | null;
  weight_pct: number;
  standing: (Standing & { period: Period }) | null;
  plan_gap: PlanGap | null;
}
export interface FundInput { code: number; units: number; avg_nav: number }
export interface Share { name: string; pct: number }
export interface MyFunds extends Partial<Stamp> {
  status: "ok" | "empty";
  funds: MyFund[];
  no_nav?: FundInput[];
  summary?: { value: number; invested: number; gain: number; gain_pct: number | null; day_change: number | null; count: number };
  mix?: { group: Share[]; category: Share[]; house: Share[] };
}

const HOUR = 60 * 60_000;
export const useFundCategories = () =>
  useQuery({ queryKey: ["fund-categories"], staleTime: HOUR, queryFn: ({ signal }) => apiFetch<{ categories: FundCategory[]; schemes: number } & Stamp>("/api/funds/categories", { signal }) });
export const useFundSearch = (q: string) =>
  useQuery({
    queryKey: ["fund-search", q.toLowerCase()], enabled: q.length > 1, retry: false, staleTime: HOUR,
    queryFn: ({ signal }) => apiFetch<{ results?: FundBrief[] }>(`/api/funds/search?q=${encodeURIComponent(q)}`, { signal }),
  });
export const useRankings = (category: string, plan: Plan, period: Period, enabled = true) =>
  useQuery({
    queryKey: ["fund-rankings", category, plan, period], enabled, staleTime: HOUR,
    // Switching plan or period keeps the table on screen; another category must not show this one's funds.
    placeholderData: (prev: Rankings | undefined) => (prev?.category?.name === category ? prev : undefined),
    queryFn: ({ signal }) => apiFetch<Rankings>(`/api/funds/rankings?${new URLSearchParams({ category, plan, period })}`, { signal }),
  });
export const useFund = (code: number | null) =>
  useQuery({ queryKey: ["fund", code], enabled: code != null, staleTime: HOUR, queryFn: ({ signal }) => apiFetch<FundDetail>(`/api/funds/${code}`, { signal }) });
export const useFundHistory = (code: number, range: HistoryRange) =>
  useQuery({
    queryKey: ["fund-history", code, range], staleTime: HOUR,
    placeholderData: (prev: FundHistory | undefined) => (prev?.code === code ? prev : undefined),
    queryFn: ({ signal }) => apiFetch<FundHistory>(`/api/funds/${code}/history?range=${range}`, { signal }),
  });
export const useMyFunds = () => useQuery({ queryKey: ["my-funds"], staleTime: 60_000, queryFn: ({ signal }) => apiFetch<MyFunds>("/api/me/funds", { signal }) });
export const useSaveFunds = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (funds: FundInput[]) => apiFetch<{ funds: FundInput[] }>("/api/me/funds", { method: "PUT", body: { funds } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-funds"] }),
  });
};
/** Everything saved, including schemes AMFI no longer lists, so saving a change never drops one. */
export const savedList = (d: MyFunds): FundInput[] => [...d.funds, ...(d.no_nav ?? [])].map(({ code, units, avg_nav }) => ({ code, units, avg_nav }));
