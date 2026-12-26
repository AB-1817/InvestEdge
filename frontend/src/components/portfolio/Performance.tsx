import { lazy, Suspense, useState } from "react";
import { usePortfolioPerformance, usePortfolioSectors, type HoldingRow, type Mover, type PerformanceRange, type PortfolioPerformance } from "../../queries";
import { isUnavailable } from "../../api";
import { baseSymbol } from "../../lib/symbol";
import css from "../Portfolio.module.css";
import { QueryBoundary } from "../ui/QueryBoundary";
import Segmented from "../ui/Segmented";
import { Provenance } from "../ui/States";
import SymbolLink from "../ui/SymbolLink";
import type { Point } from "./CompareCanvas";
import { day, direction, signedInr, signedPct } from "./money";

const Canvas = lazy(() => import("./CompareCanvas"));
const RANGES = [{ id: "1mo", label: "1M" }, { id: "6mo", label: "6M" }, { id: "1y", label: "1Y" }] as const;

function Movers({ title, rows }: { title: string; rows: Mover[] }) {
  return (
    <div>
      <h3 className={css.h3}>{title}</h3>
      {rows.length === 0 ? <p className={css.quiet}>None in this period.</p> : (
        <ul className={css.movers}>
          {rows.map((m) => (
            <li key={m.symbol}><SymbolLink symbol={m.symbol} /><span data-dir={direction(m.change)}>{signedInr(m.change, 0)}</span><span data-dir={direction(m.change)}>{signedPct(m.change_pct)}</span></li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Period({ p, basis }: { p: NonNullable<PortfolioPerformance["period"]>; basis: string }) {
  const [hover, setHover] = useState<Point | null>(null);
  const gains = p.holdings.filter((h) => h.change > 0).slice(0, 3);
  const losses = p.holdings.filter((h) => h.change < 0).slice(-3).reverse();
  const mine = hover ? hover.portfolio - 100 : p.change_pct;
  const index = hover ? (hover.benchmark == null ? null : hover.benchmark - 100) : p.benchmark_change_pct;
  return (
    <>
      <dl className={css.legend}>
        <div data-line="mine"><dt>{basis}</dt><dd data-dir={direction(mine)}>{signedPct(mine) || "—"}</dd></div>
        <div data-line="index"><dt>Nifty 50</dt><dd data-dir={direction(index)}>{index == null ? "Unavailable" : signedPct(index)}</dd></div>
        <div className={css.when}><dt>{hover ? "Up to" : "Period"}</dt><dd>{hover ? day(hover.time) : `${day(p.from)} to ${day(p.to)}`}</dd></div>
      </dl>
      <div className={css.canvas}>
        <Suspense fallback={null}>
          <Canvas data={p.series} onHover={setHover} label={`Your current holdings changed ${signedPct(p.change_pct)} from ${day(p.from)} to ${day(p.to)}${p.benchmark_change_pct == null ? "" : `, the Nifty 50 ${signedPct(p.benchmark_change_pct)}`}`} />
        </Suspense>
      </div>
      <p className={css.quiet}>
        Both lines start at 100. This follows what you hold now, in today's quantities. It is not your actual return, because purchase dates aren't stored.
        {p.left_out.length > 0 && ` Left out for lack of price history over the whole period: ${p.left_out.join(", ")}.`}
      </p>
      <div className={css.moversRow}><Movers title="Added most" rows={gains} /><Movers title="Lost most" rows={losses} /></div>
    </>
  );
}

function Risk({ d, rows }: { d: PortfolioPerformance; rows: HoldingRow[] }) {
  const sectors = usePortfolioSectors(true);
  const s = sectors.data && !isUnavailable(sectors.data) ? sectors.data : null;
  const weights = new Map<string, number>();
  if (s) for (const h of rows) {
    const name = s.sectors[baseSymbol(h.symbol)];
    if (h.weight_pct && name) weights.set(name, (weights.get(name) ?? 0) + h.weight_pct);
  }
  const split = [...weights].sort((a, b) => b[1] - a[1]);
  const c = d.concentration, p = d.period;
  return (
    <aside className={css.risk} aria-labelledby="risk">
      <h2 id="risk" className={css.h2}>Risk facts</h2>
      <p className={css.quiet}>Worked out from prices with plain arithmetic. No AI is involved.</p>
      <dl className={css.facts}>
        <div><dt>Largest position</dt><dd>{c ? `${c.largest.symbol}, ${c.largest.pct}%` : "Unavailable"}</dd></div>
        <div><dt>Three largest together</dt><dd>{c ? `${c.top3_pct}%` : "Unavailable"}</dd></div>
        <div>
          <dt>Worst fall in this period</dt>
          <dd>{!p ? "Unavailable" : p.worst_fall ? signedPct(p.worst_fall.pct) : "None"}</dd>
          {p?.worst_fall && <dd className={css.factNote}>{day(p.worst_fall.from)} to {day(p.worst_fall.to)}</dd>}
        </div>
        <div>
          <dt>Yearly volatility</dt>
          <dd>{p?.volatility_pct == null ? "Too little history" : `${p.volatility_pct}%`}</dd>
          <dd className={css.factNote}>How widely daily moves were spread, scaled to a year</dd>
        </div>
      </dl>
      <h3 className={css.h3}>Sectors</h3>
      {sectors.isPending ? <p className={css.quiet}>Loading sectors…</p> : split.length === 0
        ? <p className={css.quiet}>Unavailable. The data source isn't returning company profiles.</p>
        : <>
            <ul className={css.sectors}>{split.map(([name, pct]) => <li key={name}><span>{name}</span><span>{pct.toFixed(1)}%</span><i style={{ width: `${Math.min(pct, 100)}%` }} aria-hidden="true" /></li>)}</ul>
            {s!.unknown.length > 0 && <p className={css.quiet}>Sector not known: {s!.unknown.join(", ")}.</p>}
          </>}
    </aside>
  );
}

export default function Performance({ rows }: { rows: HoldingRow[] }) {
  const [range, setRange] = useState<PerformanceRange>("6mo");
  const q = usePortfolioPerformance(range, true);
  return (
    <div className={css.performance}>
      <section aria-labelledby="against">
        <div className={css.sectionHead}>
          <h2 id="against" className={css.h2}>Against the Nifty 50</h2>
          <Segmented label="Period" options={RANGES} value={range} onChange={setRange} />
        </div>
        <QueryBoundary query={q} what="portfolio history">
          {(d) => (
            <>
              {d.period ? <Period p={d.period} basis={d.basis} /> : <p className={css.quiet}>There isn't enough price history for this period.</p>}
              <Provenance source={d.source} asOf={d.as_of} />
            </>
          )}
        </QueryBoundary>
      </section>
      {q.data && !isUnavailable(q.data) && q.data.status === "ok" && <Risk d={q.data} rows={rows} />}
    </div>
  );
}
