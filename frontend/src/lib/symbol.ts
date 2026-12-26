import { useEffect, useState } from "react";

const SYMBOL = /^[A-Z0-9][A-Z0-9&-]{0,19}$/;

/** "INFY.NS" and "infy" both name the same company; the app uses the bare NSE symbol. */
export const baseSymbol = (s: string) => s.trim().toUpperCase().replace(/\.(NS|BO)$/, "");
export const isSymbol = (s: string) => SYMBOL.test(baseSymbol(s));
export const companyPath = (s: string) => `/company/${encodeURIComponent(baseSymbol(s))}`;

const RECENT_KEY = "investedge_recent_companies";
export function recentCompanies(): string[] {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(RECENT_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && isSymbol(x)).slice(0, 8) : [];
  } catch {
    return [];
  }
}
export function rememberCompany(symbol: string) {
  const s = baseSymbol(symbol);
  localStorage.setItem(RECENT_KEY, JSON.stringify([s, ...recentCompanies().filter((x) => x !== s)].slice(0, 8)));
}

export const forgetCompanies = () => localStorage.removeItem(RECENT_KEY);

/** The value once it has stopped changing for `ms`, so typing doesn't send a request per key. */
export function useSettled<T>(value: T, ms = 160): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}
