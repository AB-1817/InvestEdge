import { Fragment, useMemo, useState } from "react";
import { baseSymbol } from "../../lib/symbol";
import type { HoldingRow, PortfolioUpdates } from "../../queries";
import css from "../Portfolio.module.css";
import SymbolLink from "../ui/SymbolLink";
import HoldingUpdates from "./HoldingUpdates";
import { sortHoldings, type SortKey } from "./holdings";
import { direction, inr, signedInr, signedPct } from "./money";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "symbol", label: "Company" },
  { key: "qty", label: "Quantity" },
  { key: "avg_cost", label: "Average cost" },
  { key: "current_price", label: "Price" },
  { key: "pnl", label: "Profit or loss" },
  { key: "weight_pct", label: "Share of total" },
];
const SIGNALS: Record<string, string> = { oversold: "Oversold reading", neutral: "No strong reading", overbought: "Overbought reading", below_trend: "Below 50-day average" };

type Update = PortfolioUpdates["holdings"][number];
const fresh = (u: Update | undefined) => (u ? u.news.filter((x) => x.new).length + u.filings.filter((x) => x.new).length : 0);

export default function HoldingsTable({ rows, updates, updatesLoading, onEdit, onRemove }: {
  rows: HoldingRow[]; updates: PortfolioUpdates | undefined; updatesLoading: boolean; onEdit: (symbol: string) => void; onRemove: (symbol: string) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean } | null>(null);
  // A row is open because the user opened it, or because it has something new and they haven't closed it.
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const bySymbol = useMemo(() => new Map((updates?.holdings ?? []).map((u) => [baseSymbol(u.symbol), u])), [updates]);
  const shown = sort ? sortHoldings(rows, sort.key, sort.desc) : rows;
  const press = (key: SortKey) => setSort((s) => (s?.key === key ? { key, desc: !s.desc } : { key, desc: key !== "symbol" }));

  return (
    <div className={css.tableWrap}>
      <table className={css.holdings}>
        <caption className={css.srOnly}>Your holdings. Column headings sort the table.</caption>
        <thead>
          <tr>
            {COLUMNS.map((c) => (
              <th key={c.key} scope="col" aria-sort={sort?.key === c.key ? (sort.desc ? "descending" : "ascending") : "none"}>
                <button type="button" onClick={() => press(c.key)}>{c.label}<span aria-hidden="true" className={css.arrow}>{sort?.key === c.key ? (sort.desc ? "↓" : "↑") : ""}</span></button>
              </th>
            ))}
            <th scope="col"><span className={css.srOnly}>Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {shown.map((h) => {
            const symbol = baseSymbol(h.symbol);
            const u = bySymbol.get(symbol), n = fresh(u);
            const open = toggled[symbol] ?? n > 0;
            const priced = !h.error && h.current_price != null;
            return (
              <Fragment key={symbol}>
                <tr>
                  <th scope="row" data-label="Company">
                    <SymbolLink symbol={h.symbol} />
                    <span className={css.reading} title={h.signal_reason}>{h.error ?? (priced ? (SIGNALS[h.signal ?? ""] ?? "No reading") : "No price, so not counted")}</span>
                  </th>
                  <td data-label="Quantity">{h.qty?.toLocaleString("en-IN")}</td>
                  <td data-label="Average cost">{h.avg_cost != null && inr(h.avg_cost)}</td>
                  <td data-label="Price">{priced ? inr(h.current_price!) : <span className={css.muted}>Price unavailable</span>}</td>
                  <td data-label="Profit or loss" data-dir={direction(h.pnl)}>{h.pnl == null ? <span className={css.muted}>Not counted</span> : <>{signedInr(h.pnl)}<small>{signedPct(h.pnl_pct)}</small></>}</td>
                  <td data-label="Share of total">{h.weight_pct == null ? <span className={css.muted}>—</span> : <>{h.weight_pct}%<i className={css.weight} aria-hidden="true"><b style={{ width: `${h.weight_pct}%` }} /></i></>}</td>
                  <td className={css.rowActions}>
                    <button type="button" aria-expanded={open} onClick={() => setToggled((t) => ({ ...t, [symbol]: !open }))} aria-label={`News and filings for ${symbol}${n ? `, ${n} new` : ""}`}>{n > 0 ? `News, ${n} new` : "News"}</button>
                    <button type="button" onClick={() => onEdit(symbol)} aria-label={`Edit ${symbol}`}>Edit</button>
                    <button type="button" onClick={() => onRemove(symbol)} aria-label={`Remove ${symbol}`}>Remove</button>
                  </td>
                </tr>
                {open && (
                  <tr className={css.detail}>
                    <td colSpan={7}>
                      {updatesLoading || u
                        ? <HoldingUpdates symbol={symbol} updates={u} loading={updatesLoading} filingsDown={updates?.filings?.status === "unavailable"} />
                        : <p className={css.quiet}>Headlines and filings couldn't be loaded.</p>}
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
