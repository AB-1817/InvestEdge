import fund from "../funds/funds.module.css";
import { changeText, keptText, plain } from "../../lib/results";
import BarChart, { chartGrid, type BarSeries } from "../ui/BarChart";
import type { Financials } from "./api";
import css from "./ipos.module.css";

const LINES = [["revenue", "Revenue"], ["profit", "Profit after tax"], ["net_worth", "Net worth"], ["borrowings", "Borrowings"]] as const;

export default function Results({ f }: { f: Financials }) {
  const { revenue, profit, net_worth: worth, borrowings } = f.rows;
  // The document prints the newest year first; charts read left to right.
  const old = (v: number[]) => [...v].reverse();
  const years = old(f.years).map(String);
  const standing: BarSeries[] = [
    ...(worth ? [{ name: "Net worth", values: old(worth) }] : []),
    ...(borrowings ? [{ name: "Borrowings", values: old(borrowings), tone: "second" as const }] : []),
  ];
  return (
    <section className={css.section} aria-labelledby="results-title">
      <h2 id="results-title" className={css.h2}>Last three full years</h2>
      <p className={css.quiet}>₹ crore, years ending in March. Each chart has its own scale.</p>
      <div className={chartGrid}>
        {revenue && <BarChart title="Revenue" note={changeText(revenue[0], revenue[1], `in ${f.years[1]}`)} spokenUnit="crore rupees" periods={years} series={[{ name: "Revenue", values: old(revenue) }]} />}
        {profit && <BarChart title="Profit after tax" note={revenue && keptText(revenue, profit)} spokenUnit="crore rupees" periods={years} series={[{ name: "Profit after tax", values: old(profit), tone: "sign" }]} />}
        {standing.length > 0 && <BarChart title={standing.map((s) => s.name).join(" and ").replace("and B", "and b")} spokenUnit="crore rupees" periods={years} series={standing} />}
      </div>
      <details className={css.asTable}>
        <summary>See these as a table</summary>
        <table className={`${fund.compare} ${css.results}`}>
          <caption className={css.srOnly}>Restated figures in crore rupees</caption>
          <thead><tr><th scope="col">₹ crore, year to March</th>{f.years.map((y) => <th key={y} scope="col">{y}</th>)}</tr></thead>
          <tbody>
            {LINES.map(([k, label]) => f.rows[k] && <tr key={k}><th scope="row">{label}</th>{f.rows[k]!.map((v, i) => <td key={f.years[i]}>{plain(v)}</td>)}</tr>)}
            {revenue && profit && <tr><th scope="row">Profit per ₹100 of revenue</th>{revenue.map((r, i) => <td key={f.years[i]}>{r > 0 ? `₹${plain((profit[i]! / r) * 100)}` : "—"}</td>)}</tr>}
          </tbody>
        </table>
      </details>
      <p className={css.footnote}>Net worth is what the company owns minus what it owes. Full years only: the document also has figures for the months since the last year ended.</p>
    </section>
  );
}
