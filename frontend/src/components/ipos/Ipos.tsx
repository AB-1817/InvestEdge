import { useState } from "react";
import { Link } from "react-router-dom";
import Disclaimer from "../Disclaimer";
import { day } from "../portfolio/money";
import { QueryBoundary } from "../ui/QueryBoundary";
import { Provenance } from "../ui/States";
import { useIpos, type Ipo, type IpoList } from "./api";
import css from "./ipos.module.css";
import { ipoPath, phaseText, shortDay, sizeText, tidyName, whoGetsIt } from "./words";

const FIRST = 8;

function Row({ i, today }: { i: Ipo; today: string }) {
  return (
    <li>
      <Link to={ipoPath(i.slug)} className={css.row}>
        <span className={css.rowName}>{tidyName(i.company)}<small>{phaseText(i, today)}</small></span>
        <span className={css.rowDates}>{i.opens && i.closes ? `${shortDay(i.opens)} to ${shortDay(i.closes)}` : `Filed ${day(i.filed_on)}`}</span>
        <span className={css.rowSize}>{sizeText(i.size) ?? (i.reading === "pending" ? "Not read yet" : "Size: see the document")}<small>{whoGetsIt(i.size)}</small></span>
      </Link>
    </li>
  );
}

function Group({ title, note, items, today, empty }: { title: string; note?: string; items: Ipo[]; today: string; empty?: string }) {
  const [all, setAll] = useState(false);
  if (!items.length && !empty) return null;
  return (
    <section className={css.section}>
      <h2 className={css.h2}>{title}</h2>
      {note && <p className={css.lead}>{note}</p>}
      {items.length ? <ul className={css.list}>{(all ? items : items.slice(0, FIRST)).map((i) => <Row key={i.slug} i={i} today={today} />)}</ul> : <p className={css.lead}>{empty}</p>}
      {items.length > FIRST && <button type="button" className="btn btn-secondary" onClick={() => setAll(!all)}>{all ? `Show the first ${FIRST}` : `Show all ${items.length}`}</button>}
    </section>
  );
}

function Lists({ d }: { d: IpoList }) {
  const [text, setText] = useState("");
  const q = text.trim().toLowerCase();
  const items = q ? d.ipos.filter((i) => i.company.toLowerCase().includes(q)) : d.ipos;
  const of = (...phases: Ipo["phase"][]) => items.filter((i) => phases.includes(i.phase));
  const soonest = (a: Ipo, b: Ipo) => (a.opens ?? "9").localeCompare(b.opens ?? "9");
  return (
    <>
      <label className={css.filter}>
        <span className={css.srOnly}>Filter by company</span>
        <input className="input" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Filter by company" autoComplete="off" />
      </label>
      {q && !items.length && <p className={css.lead} role="status">No filing seen so far matches “{text.trim()}”.</p>}
      <Group title="Open now" items={of("open")} today={d.today} empty={q ? undefined : "No main-board issue is taking bids today."} />
      <Group title="Opening next" items={of("upcoming", "dates_unknown").sort(soonest)} today={d.today} empty={q ? undefined : "No issue has announced its dates."} />
      <Group title="Recently closed" items={of("closed").sort((a, b) => (b.closes ?? b.filed_on).localeCompare(a.closes ?? a.filed_on))} today={d.today} />
      <Group title="Drafts" note="These companies have asked SEBI to clear an issue. Many take months to open, and some never do." items={of("draft")} today={d.today} />
      <p className={css.source}><Provenance source={d.source} asOf={d.as_of} /></p>
      <p className={css.footnote}>These are main-board issues. Smaller SME issues file with the exchanges, so they aren't listed here. Older filings appear only if InvestEdge has seen them.</p>
    </>
  );
}

export default function Ipos() {
  const q = useIpos();
  return (
    <div className="page-frame">
      <h1 className="page-title">IPOs</h1>
      <p className="page-lead">What each company told SEBI: when bidding opens, who gets the money, how the business has done and what could go wrong.</p>
      <QueryBoundary query={q} what="IPO filings" loadingLabel="Reading SEBI's filings">{(d) => <Lists d={d} />}</QueryBoundary>
      <Disclaimer />
    </div>
  );
}
