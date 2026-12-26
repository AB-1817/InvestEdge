import { useState } from "react";
import { formatAsOf } from "../lib/format";
import { useFilings, type Filing, type FilingsResponse } from "../queries";
import s from "./OpportunityRadar.module.css";
import { QueryBoundary } from "./ui/QueryBoundary";
import { Provenance, VisuallyHidden } from "./ui/States";
import Disclaimer from "./Disclaimer";
import SymbolLink from "./ui/SymbolLink";

type DocType = NonNullable<Filing["document_type"]>;
// NSE posts some disclosures only as XBRL data files; a browser shows those as raw XML.
const DOC_LABEL: Record<DocType, string> = {
  pdf: "Read the filing on NSE (PDF)",
  xbrl: "Filing data on NSE (XBRL file, not a document)",
  zip: "Download the filing from NSE (ZIP)",
  page: "Open the filing on NSE",
};
const DOC_HINT: Record<DocType, string> = {
  pdf: "The company's filing as a PDF",
  xbrl: "NSE published this disclosure as structured XBRL data. Your browser will show it as XML markup; the summary above is taken from it.",
  zip: "A ZIP archive of the filing",
  page: "The exchange's page for this filing",
};

function FilingCard({ f }: { f: Filing }) {
  const when = formatAsOf(f.published_at);
  return (
    <li className={s.card}>
      <div className={s.top}>
        <span>
          <span className={s.company}>{f.company}</span>
          {f.symbol && <SymbolLink symbol={f.symbol} className={s.sym} />}
        </span>
        <time className={s.when} dateTime={f.published_at}>{when ?? f.published_at}</time>
      </div>
      <div className={s.text}>
        <span className={s.tag}>{f.category}</span>
        {f.headline}
      </div>
      {f.url && (
        <a
          className={s.src}
          href={f.url}
          target="_blank"
          rel="noopener noreferrer"
          title={DOC_HINT[f.document_type ?? "page"]}
        >
          {DOC_LABEL[f.document_type ?? "page"]}
          <VisuallyHidden> (opens in a new tab)</VisuallyHidden> ↗
        </a>
      )}
    </li>
  );
}

function Results({ data, category, onCategory, onSymbol }: { data: FilingsResponse; category: string; onCategory: (c: string) => void; onSymbol: (s: string) => void }) {
  const failed = Object.values(data.feeds).filter((f) => !f.ok);
  return (
    <>
      <div className={s.chips} role="group" aria-label="Filter by filing type">
        <button type="button" className={`${s.chip} ${category === "" ? s.chipOn : ""}`} aria-pressed={category === ""} onClick={() => onCategory("")}>
          All types
        </button>
        {Object.entries(data.categories).sort((a, b) => b[1] - a[1]).map(([c, n]) => (
          <button key={c} type="button" className={`${s.chip} ${category === c ? s.chipOn : ""}`} aria-pressed={category === c} onClick={() => onCategory(c)}>
            {c} ({n})
          </button>
        ))}
      </div>
      <div className={s.layout}>
        <div>
          {data.items.length === 0 ? (
            <p role="status" className={s.text}>No filings match these filters right now.</p>
          ) : (
            <ul className={s.list} aria-label="Company filings, newest first">
              {data.items.map((f) => <FilingCard key={f.id} f={f} />)}
            </ul>
          )}
          {data.total > data.items.length && <p className={s.when} style={{ marginTop: 12 }}>Showing the newest {data.items.length} of {data.total}. Use the filters to narrow down.</p>}
        </div>
        <aside className={s.side} aria-label="Feed summary">
          <h2>Most filings in this window</h2>
          <ul>
            {data.active_companies.map((c) => (
              <li key={c.company} className={s.row}><span>{c.company}</span><b>{c.filings}</b></li>
            ))}
          </ul>
          <h2>Sources</h2>
          <ul>
            {Object.entries(data.feeds).map(([k, f]) => (
              <li key={k} className={`${s.row} ${f.ok ? "" : s.bad}`}>
                <span>{f.label}</span><span>{f.ok ? f.count : "unavailable"}</span>
              </li>
            ))}
          </ul>
          {failed.length > 0 && <p className={s.bad}>{failed.length} of {Object.keys(data.feeds).length} feeds could not be read, so this list may be incomplete.</p>}
          {data.hidden_fund_notices > 0 && <p>{data.hidden_fund_notices} fund NAV and debt notices are hidden.</p>}
          <button type="button" className={s.chip} onClick={() => onSymbol("")}>Clear company filter</button>
        </aside>
      </div>
      <p style={{ marginTop: 16 }}><Provenance source={data.source} asOf={data.as_of} /></p>
    </>
  );
}

export default function OpportunityRadar() {
  const [symbol, setSymbol] = useState("");
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [includeFunds, setIncludeFunds] = useState(false);
  const query = useFilings({ symbol, category, q, includeFunds });

  return (
    <div className={s.page} data-onboarding="radar">
      <h1 className="page-title">Opportunity Radar</h1>
      <p className={s.lead}>
        What listed companies have just told the exchange: results, board meetings, buybacks, dividends, deals and more. Each item links to the
        filing. The type is a description of the filing, not a view on the stock.
      </p>
      <form className={s.bar} onSubmit={(e) => e.preventDefault()}>
        <div className={s.field}>
          <label className={s.label} htmlFor="radar-symbol">Symbol</label>
          <input id="radar-symbol" className={s.input} placeholder="e.g. TCS" value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase().trim())} />
        </div>
        <div className={s.field}>
          <label className={s.label} htmlFor="radar-q">Company or words</label>
          <input id="radar-q" className={s.input} placeholder="e.g. buyback" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <label className={s.check}>
          <input type="checkbox" checked={includeFunds} onChange={(e) => setIncludeFunds(e.target.checked)} /> Include fund NAV and debt notices
        </label>
      </form>
      <QueryBoundary query={query} what="company filings" empty={{ title: "No filings" }}>
        {(data) => <Results data={data} category={category} onCategory={setCategory} onSymbol={setSymbol} />}
      </QueryBoundary>
      <div style={{ marginTop: 20 }}><Disclaimer /></div>
    </div>
  );
}
