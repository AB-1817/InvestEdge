import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../api";

export type Phase = "open" | "upcoming" | "dates_unknown" | "closed" | "draft";
export type Stage = "draft" | "rhp" | "prospectus";
export type Reading = "none" | "pending" | "failed" | "unreadable" | "read";
/** Amounts are in crore rupees. Which of these exist depends on what the document states. */
export interface Size {
  mode?: "both" | "fresh" | "sale";
  fresh_shares?: number; sale_shares?: number; total_shares?: number;
  fresh_crore?: number; sale_crore?: number; total_crore?: number;
}
export interface Ipo {
  slug: string;
  company: string;
  phase: Phase;
  stage: Stage;
  filed_on: string;
  opens: string | null;
  closes: string | null;
  size: Size | null;
  reading: Reading;
  updates: number;
}
export interface IpoList { ipos: Ipo[]; today: string; source: string; as_of: string }
export interface Financials { years: number[]; unit: "crore"; rows: Partial<Record<"revenue" | "profit" | "net_worth" | "borrowings", number[]>> }
export interface Facts {
  dates: { opens?: string; closes?: string; anchor?: string };
  size: Size;
  face_value: number | null;
  exchanges: string[];
  registrar: string | null;
  business: string | null;
  objects: { name: string; crore: number | null }[];
  financials: Financials | null;
  risks: string[];
  auditor: string | null;
}
export interface OfferFiling { title: string; stage: Stage; kind: "document" | "update"; url: string; short_url: string | null; filed_on: string }
export interface IpoDetail extends Ipo {
  facts: Facts | null;
  read_from: { title: string; url: string; stage: Stage; filed_on: string };
  filings: OfferFiling[];
  today: string;
  source: string;
  as_of: string;
}

export const useIpos = () => useQuery({ queryKey: ["ipos"], staleTime: 10 * 60_000, queryFn: ({ signal }) => apiFetch<IpoList>("/api/ipos", { signal }) });
export const useIpo = (slug: string) =>
  useQuery({
    queryKey: ["ipo", slug], staleTime: 10 * 60_000,
    queryFn: ({ signal }) => apiFetch<IpoDetail>(`/api/ipos/${encodeURIComponent(slug)}`, { signal }),
    // The server reads the document on first request, which takes a few seconds.
    refetchInterval: (q) => (q.state.data?.reading === "pending" && q.state.dataUpdateCount < 30 ? 4000 : false),
  });
