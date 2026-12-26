import { lazy, Suspense, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import Disclaimer from "../Disclaimer";
import { day, direction, inr, signedInr, signedPct } from "../portfolio/money";
import p from "../Portfolio.module.css";
import { QueryBoundary } from "../ui/QueryBoundary";
import Segmented from "../ui/Segmented";
import { EmptyState, Provenance } from "../ui/States";
import { savedList, useFund, useFundHistory, useMyFunds, useRankings, useSaveFunds, type FundDetail, type FundHistory, type HistoryRange, type NavPoint, type Period } from "./api";
import FundDialog from "./FundDialog";
import css from "./funds.module.css";
import FundSearch from "./FundSearch";
import PeerPlot from "./PeerPlot";
import { fundPath, inSentence, PERIODS, pct, planName, standingText, YEARS } from "./words";

const Canvas = lazy(() => import("./NavCanvas"));
const RANGES = [{ id: "1y", label: "1Y" }, { id: "3y", label: "3Y" }, { id: "5y", label: "5Y" }, { id: "max", label: "All" }] as const;

function Mine({ d }: { d: FundDetail }) {
  const mine = useMyFunds();
  const save = useSaveFunds();
  const [open, setOpen] = useState(false);
  const held = mine.data?.funds?.find((f) => f.code === d.code);
  if (held) {
    return (
      <p className={css.heldLine}>
        You hold {held.units.toLocaleString("en-IN", { maximumFractionDigits: 3 })} units worth {inr(held.value)}, <span data-dir={direction(held.gain)}>{signedInr(held.gain)}</span> since you invested. <Link to="/funds">See your funds</Link>
      </p>
    );
  }
  return (
    <>
      {/* Saving replaces the whole list, so it waits until the current list is known. */}
      <button type="button" className="btn btn-secondary" disabled={!mine.data?.funds} onClick={() => { save.reset(); setOpen(true); }}>Add to my funds</button>
      {open && mine.data && (
        <FundDialog code={d.code} saved={savedList(mine.data)} busy={save.isPending} error={save.isError ? `Couldn't save. ${save.error.message}` : null}
          onSave={(next) => save.mutate(next, { onSuccess: () => setOpen(false) })} onClose={() => setOpen(false)} />
      )}
    </>
  );
}

function Head({ d }: { d: FundDetail }) {
  const navigate = useNavigate();
  return (
    <header className={css.head}>
      <div>
        <h1 className={css.name}>{d.name}</h1>
        <p className={css.kind}><Link to={`/funds?${new URLSearchParams({ category: d.category })}`}>{d.category}</Link>, from {d.house}</p>
        <div className={css.pick}>
          <label>
            <span className={css.srOnly}>Plan and option</span>
            <select className="input" value={d.code} onChange={(e) => navigate(fundPath(Number(e.target.value)), { replace: true })}>
              {d.variants.map((v) => <option key={v.code} value={v.code}>{planName(v)}</option>)}
            </select>
          </label>
          <Mine d={d} />
        </div>
      </div>
      <div className={css.quote}>
        <p className={css.nav}>{inr(d.nav, 4)}</p>
        <p className={css.change}><span data-dir={direction(d.change_pct)}>{signedPct(d.change_pct)}</span> NAV on {day(d.nav_date)}</p>
        <Provenance source={d.source} />
      </div>
    </header>
  );
}

function Chart({ h, range, setRange }: { h: FundHistory; range: HistoryRange; setRange: (r: HistoryRange) => void }) {
  const [hover, setHover] = useState<NavPoint | null>(null);
  const first = h.series[0]!, last = h.series[h.series.length - 1]!;
  const change = (last.nav / first.nav - 1) * 100;
  const at = hover ?? last;
  return (
    <section className={css.section} aria-labelledby="nav-title">
      <div className={p.sectionHead}>
        <h2 id="nav-title" className={css.h2}>NAV over time</h2>
        <Segmented label="Period" options={RANGES} value={range} onChange={setRange} />
      </div>
      <dl className={p.legend}>
        <div><dt>{day(at.time)}</dt><dd>{inr(at.nav, 4)}</dd></div>
        <div><dt>{day(h.from)} to {day(h.to)}</dt><dd data-dir={direction(change)}>{signedPct(change)}</dd></div>
      </dl>
      <div className={p.canvas}>
        <Suspense fallback={null}><Canvas data={h.series} onHover={setHover} label={`NAV from ${day(h.from)} to ${day(h.to)}, ${signedPct(change)} in all`} /></Suspense>
      </div>
      {h.payouts_excluded && <p className={css.quiet}>This option pays money out, and its NAV drops each time it does. The chart shows only the NAV, so it understates what holders received. The growth option shows the fund's full return.</p>}
      <Provenance source={h.source} asOf={h.as_of} />
    </section>
  );
}

function Peers({ d }: { d: FundDetail }) {
  const has = PERIODS.filter((x) => d.standing[x.id]);
  const [chosen, setPeriod] = useState<Period>("5y");
  const period = has.find((x) => x.id === chosen)?.id ?? has[has.length - 1]?.id;
  const q = useRankings(d.category, d.plan ?? "direct", period ?? "1y", !!period);
  const s = period ? d.standing[period] : undefined;
  if (!period || !s) {
    const why = d.option === "idcw" ? "Payout options aren't compared, because their NAV leaves out what was paid. Choose the growth option above."
      : !d.rankable ? `Funds under “${d.category}” differ too much in what they follow for a ranking to mean anything.`
        : "There isn't enough history, or there are too few similar funds, to compare this one fairly.";
    return <section className={css.section}><h2 className={css.h2}>Against its category</h2><p className={css.lead}>{why}</p>
      {PERIODS.some((x) => d.returns[x.id] != null) && <dl className={p.legend}>{PERIODS.map((x) => d.returns[x.id] != null && <div key={x.id}><dt>Yearly, over {x.label}</dt><dd>{pct(d.returns[x.id])}</dd></div>)}</dl>}
    </section>;
  }
  return (
    <section className={css.section} aria-labelledby="peers-title">
      <div className={p.sectionHead}>
        <h2 id="peers-title" className={css.h2}>{standingText(s, d.category, period)}</h2>
        {has.length > 1 && <Segmented label="Compare over" options={has} value={period} onChange={setPeriod} />}
      </div>
      <div className={css.peers}>
        <QueryBoundary query={q} what="the category" loadingLabel="Loading the category">
          {(r) => <PeerPlot funds={r.funds} code={d.code} period={r.period} median={d.standing[r.period]?.median ?? s.median} label={`${standingText(s, d.category, period)}: ${pct(d.returns[period])} a year against a median of ${pct(s.median)}`} />}
        </QueryBoundary>
        <table className={css.compare}>
          <thead><tr><th scope="col">Return a year</th><th scope="col">This fund</th><th scope="col">Median</th><th scope="col">Place</th></tr></thead>
          <tbody>{PERIODS.map((x) => { const st = d.standing[x.id]; return <tr key={x.id}><th scope="row">{x.label}</th><td>{pct(d.returns[x.id])}</td><td>{pct(st?.median)}</td><td>{st ? `${st.rank} of ${st.of}` : "—"}</td></tr>; })}</tbody>
        </table>
      </div>
      <p className={css.footnote}>Compared with {d.plan === "regular" ? "Regular" : "Direct"} growth plans only. <Link to={`/funds?${new URLSearchParams({ category: d.category, plan: d.plan ?? "direct", period })}`}>See all {inSentence(d.category)} funds</Link></p>
    </section>
  );
}

function Experience({ h }: { h: FundHistory }) {
  const r = h.rolling, w = h.worst_fall;
  return (
    <section className={css.section} aria-labelledby="held-title">
      <h2 id="held-title" className={css.h2}>What holding it was like</h2>
      <div className={css.split}>
        <dl className={p.facts}>
          {r && <div><dt>Any {r.years} years, worst to best</dt><dd>{pct(r.worst)} to {pct(r.best)}</dd>
            <dd className={p.factNote}>Yearly return for every {r.years}-year stretch since {day(h.first)}. The middle one was {pct(r.middle)}, and {r.loss_share === 0 ? "none" : `${r.loss_share}%`} lost money.</dd></div>}
          <div><dt>Deepest fall in the period charted</dt><dd>{w ? pct(w.pct) : "None"}</dd>
            {w && <dd className={p.factNote}>From {day(w.from)} to {day(w.to)}. {w.recovered ? `Back to its old level on ${day(w.recovered)}.` : "It hasn't returned to that level yet."}</dd>}</div>
          {h.volatility_pct != null && <div><dt>How much it swings</dt><dd>{pct(h.volatility_pct)}</dd><dd className={p.factNote}>Yearly volatility of its daily moves in the period charted. Higher means a bumpier ride.</dd></div>}
        </dl>
        <div>
          <h3 className={p.h3}>If you had put in ₹10,000 every month</h3>
          {h.sip.length ? (
            <table className={css.compare}>
              <thead><tr><th scope="col">For the last</th><th scope="col">Invested</th><th scope="col">Worth now</th><th scope="col">A year</th></tr></thead>
              <tbody>{h.sip.map((s) => <tr key={s.years}><th scope="row">{s.years} year{s.years === 1 ? "" : "s"}</th><td>{inr(s.invested, 0)}</td><td>{inr(s.value, 0)}</td><td>{pct(s.yearly_pct)}</td></tr>)}</tbody>
            </table>
          ) : <p className={css.quiet}>The fund is less than a year old.</p>}
          <p className={css.footnote}>Worked out from past NAVs, before exit load, stamp duty and tax.</p>
        </div>
      </div>
    </section>
  );
}

function Costs({ d }: { d: FundDetail }) {
  const g = d.plan_gap;
  const years = g ? `${YEARS[g.period]} year${g.period === "1y" ? "" : "s"}` : "";
  return (
    <section className={css.section} aria-labelledby="cost-title">
      <h2 id="cost-title" className={css.h2}>What the Regular plan costs</h2>
      {g ? (
        <>
          <p className={css.lead}>Both plans hold the same investments. The Regular plan also pays a distributor out of the fund, so its return is lower. Over {years} the difference was {Math.abs(g.gap).toFixed(2)} points a year.</p>
          <dl className={p.legend}>
            <div><dt>{d.code === g.direct_code ? "Direct" : <Link to={fundPath(g.direct_code)}>Direct</Link>}</dt><dd>{pct(g.direct_pct)}</dd></div>
            <div><dt>{d.code === g.regular_code ? "Regular" : <Link to={fundPath(g.regular_code)}>Regular</Link>}</dt><dd>{pct(g.regular_pct)}</dd></div>
          </dl>
        </>
      ) : <p className={css.lead}>There aren't two growth plans with a shared history to compare here.</p>}
      <p className={css.footnote}>
        InvestEdge doesn't have this fund's expense ratio, risk level or list of holdings yet. AMFI publishes the <a href="https://www.amfiindia.com/ter-of-mf-schemes" target="_blank" rel="noreferrer">expense ratio of every scheme</a>, and the fund house's factsheet has the rest.
      </p>
    </section>
  );
}

export default function Fund() {
  const code = Number(useParams().code);
  const navigate = useNavigate();
  const valid = Number.isInteger(code) && code > 0;
  const fund = useFund(valid ? code : null);
  const [range, setRange] = useState<HistoryRange>("3y");
  return (
    <div className="page-frame">
      <FundSearch onPick={(f) => navigate(fundPath(f.code))} />
      {!valid ? <EmptyState title="No fund has this address" hint="Search for it by name above." /> : (
        <QueryBoundary query={fund} what="this fund" loadingLabel="Loading the fund">
          {(d) => <><Head d={d} /><Body key={d.code} d={d} range={range} setRange={setRange} /></>}
        </QueryBoundary>
      )}
      <Disclaimer />
    </div>
  );
}

function Body({ d, range, setRange }: { d: FundDetail; range: HistoryRange; setRange: (r: HistoryRange) => void }) {
  const history = useFundHistory(d.code, range);
  return (
    <>
      <QueryBoundary query={history} what="NAV history" loadingLabel="Loading NAV history">{(h) => <Chart h={h} range={range} setRange={setRange} />}</QueryBoundary>
      <Peers d={d} />
      {history.data?.series && !history.data.payouts_excluded && <Experience h={history.data} />}
      <Costs d={d} />
    </>
  );
}
