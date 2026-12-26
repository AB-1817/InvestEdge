import fund from "../funds/funds.module.css";
import type { Financials } from "./api";
import css from "./ipos.module.css";
import { keptText, plain, versusLastYear } from "./words";

const LINES = [["revenue", "Revenue"], ["profit", "Profit after tax"], ["net_worth", "Net worth"], ["borrowings", "Borrowings"]] as const;

interface Series { name: string; values: number[]; tone?: "second" | "sign" }

/** Columns on one scale from a shared zero line, oldest year first; losses hang below it. */
function Bars({ title, note, years, series }: { title: string; note?: string | null; years: number[]; series: Series[] }) {
  const all = series.flatMap((s) => s.values);
  const top = Math.max(0, ...all), bottom = Math.min(0, ...all), span = top - bottom || 1;
  const pct = (v: number) => (v / span) * 100;
  const order = years.map((_, i) => i).sort((a, b) => years[a]! - years[b]!);
  const spoken = series.map((s) => `${s.name}: ${order.map((i) => `${plain(s.values[i]!)} in ${years[i]}`).join(", ")}`).join(". ");
  return (
    <figure className={css.chart} data-pair={series.length > 1 || undefined}>
      <figcaption>
        <h3>{title}</h3>
        {series.length > 1 ? <p className={css.key}>{series.map((s) => <span key={s.name} data-tone={s.tone}>{s.name}</span>)}</p> : note && <p>{note}</p>}
      </figcaption>
      <div role="img" aria-label={`${spoken}. In crore rupees.`}>
        <div className={css.plot} data-below={bottom < 0 || undefined}>
          <div className={css.columns}>
            <i className={css.zero} style={{ top: `${pct(top)}%` }} />
            {order.map((i) => (
              <div key={years[i]} className={css.year}>
                {series.map((s) => {
                  const v = s.values[i]!, tall = Math.abs(pct(v));
                  return (
                    <div key={s.name} className={css.slot}>
                      <div className={css.col} data-tone={s.tone} data-negative={v < 0 || undefined} style={{ top: `${pct(top - Math.max(v, 0))}%`, height: `${tall}%` }}>
                        <span>{plain(v, Math.abs(v) >= 1000 ? 0 : 1)}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
        <div className={css.years}>{order.map((i) => <span key={years[i]}>{years[i]}</span>)}</div>
      </div>
    </figure>
  );
}

export default function Results({ f }: { f: Financials }) {
  const { revenue, profit, net_worth: worth, borrowings } = f.rows;
  const standing: Series[] = [
    ...(worth ? [{ name: "Net worth", values: worth }] : []),
    ...(borrowings ? [{ name: "Borrowings", values: borrowings, tone: "second" as const }] : []),
  ];
  return (
    <section className={css.section} aria-labelledby="results-title">
      <h2 id="results-title" className={css.h2}>Last three full years</h2>
      <p className={css.quiet}>₹ crore, years ending in March. Each chart has its own scale.</p>
      <div className={css.charts}>
        {revenue && <Bars title="Revenue" note={versusLastYear(revenue, f.years)} years={f.years} series={[{ name: "Revenue", values: revenue }]} />}
        {profit && <Bars title="Profit after tax" note={revenue && keptText(revenue, profit)} years={f.years} series={[{ name: "Profit after tax", values: profit, tone: "sign" }]} />}
        {standing.length > 0 && <Bars title={standing.map((s) => s.name).join(" and ").replace("and B", "and b")} years={f.years} series={standing} />}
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
