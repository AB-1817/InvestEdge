import { useState } from "react";
import { changeText, keptText, margin, moneySign, plain, quarterName, scaleFor, yearBefore } from "../lib/results";
import { useCompanyResults, type CompanyResults, type PastResult, type ResultPeriod } from "../queries";
import css from "./Earnings.module.css";
import fund from "./funds/funds.module.css";
import BarChart, { chartGrid, type BarSeries } from "./ui/BarChart";
import { QueryBoundary } from "./ui/QueryBoundary";
import Segmented from "./ui/Segmented";
import { Provenance } from "./ui/States";

const VIEWS = [{ id: "quarters", label: "Quarters" }, { id: "years", label: "Full years" }] as const;
type View = (typeof VIEWS)[number]["id"];
type Line = "revenue" | "profit" | "net_worth" | "borrowings";
const LINES: [Line, string][] = [["revenue", "Revenue"], ["profit", "Net profit"], ["net_worth", "Net worth"], ["borrowings", "Borrowings"]];

function Charts({ d, view }: { d: CompanyResults; view: View }) {
  const newest = d[view], rows = [...newest].reverse();
  const quarterly = view === "quarters";
  const name = (r: ResultPeriod) => (quarterly ? quarterName(r.end) : r.end.slice(0, 4));
  const periods = rows.map((r) => (quarterly ? quarterName(r.end).replace(" ", "\n") : r.end.slice(0, 4)));
  const sign = moneySign(d.currency);
  const has = (k: Line) => rows.some((r) => r[k] != null);
  const chart = (title: string, lines: [Line, string, BarSeries["tone"]?][], note?: string | null) => {
    const s = scaleFor(lines.flatMap(([k]) => rows.map((r) => r[k] ?? null)), d.currency, d.unit);
    return <BarChart key={title} title={title} unit={s.unit} places={s.places} note={note} periods={periods} series={lines.map(([k, n, tone]) => ({ name: n, tone, values: rows.map((r) => (r[k] == null ? null : r[k]! / s.by)) }))} />;
  };
  const last = newest[0]!, before = quarterly ? newest.find((r) => r.end === yearBefore(last.end)) : newest[1];
  const when = quarterly ? "in the same quarter a year earlier" : `in ${before?.end.slice(0, 4)}`;
  const standing = LINES.slice(2).filter(([k]) => has(k)).map(([k, n]): [Line, string, BarSeries["tone"]?] => [k, n, k === "borrowings" ? "second" : undefined]);
  return (
    <>
      <div className={chartGrid}>
        {has("revenue") && chart("Revenue", [["revenue", "Revenue"]], changeText(last.revenue, before?.revenue, when))}
        {has("profit") && chart("Net profit", [["profit", "Net profit", "sign"]], quarterly ? changeText(last.profit, before?.profit, when) : keptText(newest.map((r) => r.revenue), newest.map((r) => r.profit), sign))}
        {quarterly && rows.some((r) => margin(r.revenue, r.profit) != null) && (
          <BarChart title={`Profit per ${sign}100 of revenue`} note="How much of each sale was left after every cost" prefix={sign} periods={periods} series={[{ name: `Profit per ${sign}100 of revenue`, tone: "sign", values: rows.map((r) => margin(r.revenue, r.profit)) }]} />
        )}
        {!quarterly && standing.length > 0 && chart(standing.map(([, n], i) => (i ? n.toLowerCase() : n)).join(" and "), standing)}
      </div>
      <details className={css.asTable}>
        <summary>See these as a table</summary>
        <div className={css.scroll}>
          <table className={fund.compare}>
            <thead><tr><th scope="col">{sign.trim()} {d.unit}</th>{newest.map((r) => <th key={r.end} scope="col">{name(r)}</th>)}</tr></thead>
            <tbody>{LINES.filter(([k]) => has(k)).map(([k, n]) => <tr key={k}><th scope="row">{n}</th>{newest.map((r) => <td key={r.end}>{r[k] == null ? "No figure" : plain(r[k]!)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      </details>
    </>
  );
}

function Loaded({ d }: { d: CompanyResults }) {
  const both = d.quarters.length > 0 && d.years.length > 0;
  const [picked, pick] = useState<View>("quarters");
  const view: View = d[picked].length ? picked : picked === "quarters" ? "years" : "quarters";
  if (!d[view].length) return <p className={css.quiet}>No recent results were found for {d.symbol}.</p>;
  return (
    <>
      <div className={css.head}>
        <p className={css.quiet}>
          What {d.symbol} has reported, latest on the right. Each chart has its own scale.
          {d.currency !== "INR" && ` ${d.symbol} reports in ${d.currency === "USD" ? "US dollars" : d.currency}, so these are not in rupees.`}
          {!d.quarters.length && " Its recent quarters aren't available from this source, so only full years are shown."}
        </p>
        {both && <Segmented label="Period" options={VIEWS} value={view} onChange={pick} />}
      </div>
      <Charts d={d} view={view} />
      <p className={css.source}>Net profit includes one-off gains and losses. <Provenance source={d.source} asOf={d.as_of} /></p>
    </>
  );
}

export default function EarningsResults({ symbol }: { symbol: string }) {
  const q = useCompanyResults(symbol);
  return (
    <section className={css.section} aria-labelledby="results-title">
      <h2 id="results-title" className={css.h2}>Results so far</h2>
      <QueryBoundary query={q} what={`${symbol} results`} loadingLabel="Loading reported results">{(d) => <Loaded key={d.symbol} d={d} />}</QueryBoundary>
    </section>
  );
}

/** How the price moved across each past announcement. */
export function PastReactions({ events }: { events: PastResult[] }) {
  if (!events.length) return null;
  const rows = [...events].sort((a, b) => a.earnings_date.localeCompare(b.earnings_date));
  const rose = rows.filter((e) => Math.round(e.reaction_pct * 10) > 0).length;
  const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  return (
    <section className={css.section} aria-labelledby="reaction-title">
      <h2 id="reaction-title" className={css.h2}>How the price moved on past results</h2>
      <p className={css.quiet}>From the last close before each announcement to the first close after it. The price rose {rose} of {rows.length} times. That is too few to say anything about next time, and other news moves prices too.</p>
      <div className={css.reaction}>
        <BarChart title="Price change across the announcement" suffix="%" periods={rows.map((e) => `${day(e.earnings_date)}\n${e.earnings_date.slice(0, 4)}`)} series={[{ name: "Price change", tone: "sign", values: rows.map((e) => e.reaction_pct) }]} />
      </div>
    </section>
  );
}
