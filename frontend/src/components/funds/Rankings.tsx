import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { day } from "../portfolio/money";
import { QueryBoundary } from "../ui/QueryBoundary";
import Segmented from "../ui/Segmented";
import { useFundCategories, useRankings, type FundCategory, type Period, type Plan, type Rankings as Data } from "./api";
import css from "./funds.module.css";
import { fundPath, inSentence, PERIODS, pct } from "./words";

const PLANS = [{ id: "direct", label: "Direct" }, { id: "regular", label: "Regular" }] as const;
const FIRST = 10;

function Table({ d }: { d: Data }) {
  const [all, setAll] = useState(false);
  if (d.status === "not_ranked") return <p className={css.quiet}>{d.reason} Use the search above to open one.</p>;
  const label = PERIODS.find((p) => p.id === d.period)?.label;
  if (!d.funds.length) return <p className={css.quiet}>No {inSentence(d.category.name)} fund has a {d.plan === "direct" ? "Direct" : "Regular"} plan with {label} of history.</p>;
  const rows = all ? d.funds : d.funds.slice(0, FIRST);
  return (
    <>
      <table className={css.ranking}>
        <caption className={css.srOnly}>{d.category.name} funds, {d.plan} plans, ordered by yearly return over {label}</caption>
        <thead><tr><th scope="col">Place</th><th scope="col">Fund</th>{PERIODS.map((p) => <th key={p.id} scope="col" data-on={p.id === d.period}>{p.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((f) => (
            <tr key={f.code}>
              <td>{f.rank}</td>
              <th scope="row"><Link to={fundPath(f.code)}>{f.name}</Link><small>{f.house.replace(/ Mutual Fund$/i, "")}</small></th>
              {PERIODS.map((p) => <td key={p.id} data-on={p.id === d.period}>{pct(f.returns[p.id])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {d.funds.length > FIRST && <button type="button" className="btn btn-secondary" onClick={() => setAll(!all)}>{all ? `Show the first ${FIRST}` : `Show all ${d.funds.length}`}</button>}
      <p className={css.footnote}>
        Yearly compounded return of growth plans to {day(d.as_of.slice(0, 10))}, after the fund's costs, worked out from {d.source} NAVs. Past order says little about future order.
        {d.without_history > 0 && ` ${d.without_history} ${d.without_history === 1 ? "fund is" : "funds are"} not placed because there is no usable NAV that far back.`}
      </p>
    </>
  );
}

export default function Rankings() {
  const cats = useFundCategories();
  return (
    <section className={css.section} aria-labelledby="rankings-title">
      <h2 id="rankings-title" className={css.h2}>Compare funds in a category</h2>
      <p className={css.lead}>Funds in a category follow the same SEBI rules on what they may hold, so their returns can be set side by side.</p>
      <QueryBoundary query={cats} what="mutual funds" loadingLabel="Loading the fund list">{(c) => <Picker categories={c.categories} />}</QueryBoundary>
    </section>
  );
}

function Picker({ categories }: { categories: FundCategory[] }) {
  // The choice lives in the address, so it survives Back and can be shared.
  const [params, setParams] = useSearchParams();
  const category = categories.find((c) => c.name === params.get("category"))?.name ?? categories.find((c) => c.name === "Flexi cap")?.name ?? categories[0]?.name ?? "";
  const plan: Plan = params.get("plan") === "regular" ? "regular" : "direct";
  const period: Period = PERIODS.find((p) => p.id === params.get("period"))?.id ?? "5y";
  const set = (k: string, v: string) => setParams((p) => { p.set(k, v); return p; }, { replace: true, preventScrollReset: true });
  const q = useRankings(category, plan, period, !!category);
  return (
    <>
      <div className={css.controls}>
        <label className={css.category}>
          <span className={css.srOnly}>Category</span>
          <select className="input" value={category} onChange={(e) => set("category", e.target.value)}>
            {[...new Set(categories.map((c) => c.group))].map((g) => (
              <optgroup key={g} label={g}>{categories.filter((c) => c.group === g).map((c) => <option key={c.name} value={c.name}>{c.name} ({c.funds})</option>)}</optgroup>
            ))}
          </select>
        </label>
        <Segmented label="Period" options={PERIODS} value={period} onChange={(v) => set("period", v)} />
        <Segmented label="Plan" options={PLANS} value={plan} onChange={(v) => set("plan", v)} />
      </div>
      <QueryBoundary query={q} what="this category" loadingLabel="Comparing funds">{(d) => <Table key={category} d={d} />}</QueryBoundary>
    </>
  );
}
