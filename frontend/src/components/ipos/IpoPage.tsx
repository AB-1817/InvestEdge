import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import Disclaimer from "../Disclaimer";
import fund from "../funds/funds.module.css";
import { day } from "../portfolio/money";
import { QueryBoundary } from "../ui/QueryBoundary";
import { Provenance } from "../ui/States";
import { useIpo, type Facts, type Financials, type IpoDetail, type Size } from "./api";
import css from "./ipos.module.css";
import { crore, phaseText, shares, shortDay, sizeText, STAGES, tidyName, toCompany } from "./words";

function Head({ d }: { d: IpoDetail }) {
  const dates = d.facts?.dates;
  return (
    <header className={css.head}>
      <h1 className={css.name}>{tidyName(d.company)}</h1>
      <p className={css.phase} data-phase={d.phase}>{phaseText(d, d.today)}</p>
      {dates?.opens && dates.closes && (
        <ol className={css.dates}>
          {dates.anchor && <li data-past={dates.anchor < d.today}><b>{shortDay(dates.anchor)}</b><span>Large investors bid first</span></li>}
          <li data-past={dates.opens < d.today}><b>{shortDay(dates.opens)}</b><span>Bidding opens</span></li>
          <li data-past={dates.closes < d.today}><b>{shortDay(dates.closes)}</b><span>Bidding closes</span></li>
        </ol>
      )}
      {d.updates > 0 && <p className={css.notice}>The company has corrected or added to this document since. Dates and figures here may have changed: see the filings below.</p>}
    </header>
  );
}

const amount = (money?: number, count?: number) => (money != null ? crore(money) : count != null ? shares(count) : "See the document");

function Money({ s, objects }: { s: Size; objects: Facts["objects"] }) {
  const p = toCompany(s);
  return (
    <section className={css.section} aria-labelledby="money-title">
      <h2 id="money-title" className={css.h2}>Where the money goes</h2>
      <div className={css.split}>
        <div>
          {p != null && <div className={css.bar} role="img" aria-label={`${p}% of the issue goes to the company and ${100 - p}% to existing owners`}>{p > 0 && <i style={{ flexGrow: p }} />}{p < 100 && <i style={{ flexGrow: 100 - p }} data-owners="" />}</div>}
          <dl className={css.money}>
            {s.mode !== "sale" && <div><dt>To the company, for new shares{p != null && p < 100 ? `, ${p}%` : ""}</dt><dd>{s.mode === "fresh" ? amount(s.total_crore, s.total_shares) : amount(s.fresh_crore, s.fresh_shares)}</dd></div>}
            {s.mode !== "fresh" && <div data-owners=""><dt>To existing owners selling theirs{p != null && p > 0 ? `, ${100 - p}%` : ""}</dt><dd>{s.mode === "sale" ? amount(s.total_crore, s.total_shares) : amount(s.sale_crore, s.sale_shares)}</dd></div>}
          </dl>
          {s.mode === "both" && sizeText(s) && (s.total_crore ?? s.total_shares) != null && <p className={css.quiet}>{sizeText(s)} in all.</p>}
        </div>
        <div>
          <h3 className={css.h3}>What the company will use its share for</h3>
          {objects.length ? <ul className={css.uses}>{objects.map((o) => <li key={o.name}><span>{o.name}</span><b>{o.crore != null ? crore(o.crore) : "Amount not fixed"}</b></li>)}</ul>
            : <p className={css.quiet}>{s.mode === "sale" ? "Nothing: the company receives no money from this issue." : "This couldn't be read reliably. It is under “Objects of the Offer” in the document."}</p>}
        </div>
      </div>
    </section>
  );
}

const LINES = [["revenue", "Revenue"], ["profit", "Profit after tax"], ["net_worth", "Net worth"], ["borrowings", "Borrowings"]] as const;
const plain = (n: number) => `${n < 0 ? "−" : ""}${Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}`;

function Results({ f }: { f: Financials }) {
  const { revenue, profit } = f.rows;
  return (
    <section className={css.section} aria-labelledby="results-title">
      <h2 id="results-title" className={css.h2}>Last three full years</h2>
      <table className={`${fund.compare} ${css.results}`}>
        <caption className={css.srOnly}>Restated figures in crore rupees</caption>
        <thead><tr><th scope="col">₹ crore, year to March</th>{f.years.map((y) => <th key={y} scope="col">{y}</th>)}</tr></thead>
        <tbody>
          {LINES.map(([k, label]) => f.rows[k] && <tr key={k}><th scope="row">{label}</th>{f.rows[k]!.map((v, i) => <td key={f.years[i]}>{plain(v)}</td>)}</tr>)}
          {revenue && profit && <tr><th scope="row">Profit per ₹100 of revenue</th>{revenue.map((r, i) => <td key={f.years[i]}>{r > 0 ? `₹${plain((profit[i]! / r) * 100)}` : "—"}</td>)}</tr>}
        </tbody>
      </table>
      <p className={css.footnote}>Full years only. The document also has figures for the months since the last year ended.</p>
    </section>
  );
}

function Risks({ items }: { items: string[] }) {
  const [all, setAll] = useState(false);
  return (
    <section className={css.section} aria-labelledby="risks-title">
      <h2 id="risks-title" className={css.h2}>Risks the company lists first</h2>
      <ol className={css.risks}>{(all ? items : items.slice(0, 4)).map((r) => <li key={r}>{r}</li>)}</ol>
      {items.length > 4 && <button type="button" className="btn btn-secondary" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${items.length}`}</button>}
    </section>
  );
}

function Document({ d }: { d: IpoDetail }) {
  const f = d.facts;
  if (!f) {
    const why = { pending: "Reading the short prospectus. This takes a few seconds.", failed: "SEBI's copy of the prospectus didn't download. InvestEdge will try again in a few minutes.", unreadable: "This prospectus couldn't be read automatically. Open it from the filings below.", none: "SEBI has no short version of this prospectus to read. The full document is below.", read: "" }[d.reading];
    return <p className={css.waiting} role="status">{why}</p>;
  }
  return (
    <>
      {f.business && <section className={css.section}><h2 className={css.h2}>What it does</h2><blockquote className={css.quote}>{f.business}</blockquote></section>}
      {f.size.mode && <Money s={f.size} objects={f.objects} />}
      {f.financials && <Results f={f.financials} />}
      {f.risks.length > 0
        ? <Risks items={f.risks} />
        : <section className={css.section}><h2 className={css.h2}>Risks the company lists first</h2><p className={css.quiet}>These couldn't be read reliably. They are under “Risk Factors” in the document.</p></section>}
      <section className={css.section}>
        <div className={css.split}>
          <div>
            <h2 className={css.h2}>What the auditors said</h2>
            {f.auditor ? <blockquote className={css.quote}>{f.auditor}</blockquote> : <p className={css.quiet}>This couldn't be read. It is under “Auditor Qualifications” in the document.</p>}
          </div>
          <div>
            <h2 className={css.h2}>Issue details</h2>
            <dl className={css.facts}>
              <div><dt>Will list on</dt><dd>{f.exchanges.length ? f.exchanges.join(" and ") : "Not read"}</dd></div>
              <div><dt>Face value</dt><dd>{f.face_value != null ? `₹${f.face_value} a share` : "Not read"}</dd></div>
              <div><dt>Registrar, for allotment status</dt><dd>{f.registrar ?? "Not read"}</dd></div>
            </dl>
          </div>
        </div>
      </section>
      <p className={css.footnote}>
        Read by software from the <a href={d.read_from.url} target="_blank" rel="noreferrer">short version of the {STAGES[d.read_from.stage].toLowerCase()}</a> filed on {day(d.read_from.filed_on)}. Quoted text is the company's own. Anything that didn't pass a check is left out, so rely on the document itself before deciding.
      </p>
    </>
  );
}

function Filings({ d }: { d: IpoDetail }) {
  return (
    <section className={css.section} aria-labelledby="filings-title">
      <h2 id="filings-title" className={css.h2}>Filings</h2>
      <ul className={css.filings}>
        {d.filings.map((x) => (
          <li key={x.url}>
            <span>{day(x.filed_on)}</span>
            <span><a href={x.url} target="_blank" rel="noreferrer">{x.kind === "update" ? x.title : STAGES[x.stage]}</a>{x.short_url && <> (<a href={x.short_url} target="_blank" rel="noreferrer">short version</a>)</>}</span>
          </li>
        ))}
      </ul>
      <Provenance source={d.source} asOf={d.as_of} />
      <p className={css.footnote}>
        The price band, lot size and live subscription aren't in these filings, so they aren't shown. Your broker or the exchange has them. Grey-market premiums are left out because they come from unofficial trades that nobody verifies. SEBI's clearance means the disclosures are in order, not that the issue is a good one.
      </p>
    </section>
  );
}

export default function IpoPage() {
  const q = useIpo(useParams().slug ?? "");
  return (
    <div className="page-frame">
      <p className={css.back}><Link to="/ipos">All IPOs</Link></p>
      <QueryBoundary query={q} what="this IPO" loadingLabel="Loading the filings">{(d) => <><Head d={d} /><Document d={d} /><Filings d={d} /></>}</QueryBoundary>
      <Disclaimer />
    </div>
  );
}
