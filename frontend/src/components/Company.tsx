import { useEffect, useState, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { isUnavailable } from "../api";
import { formatAsOf } from "../lib/format";
import { Markdown } from "../lib/markdown";
import { baseSymbol, companyPath, isSymbol, recentCompanies, rememberCompany } from "../lib/symbol";
import { useExplanation, useFilings, useNewsFeed, useOpportunity, usePatterns, useSavedPortfolio, type Explanation, type Opportunity, type PatternResult, type PatternSignal } from "../queries";
import Disclaimer from "./Disclaimer";
import css from "./Company.module.css";
import PriceChart from "./PriceChart";
import { QueryBoundary } from "./ui/QueryBoundary";
import Segmented from "./ui/Segmented";
import { EmptyState, Provenance } from "./ui/States";
import SymbolSearch from "./ui/SymbolSearch";
import Tick from "./ui/Tick";

const POPULAR = ["RELIANCE", "HDFCBANK", "TCS", "INFY", "ICICIBANK", "SBIN", "ITC", "LT"] as const;
const PERIODS = [{ id: "3mo", label: "3M" }, { id: "6mo", label: "6M" }, { id: "1y", label: "1Y" }] as const;
type Period = (typeof PERIODS)[number]["id"];

const inr = (n: number) => n.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signed = (n: number, digits = 2) => `${n >= 0 ? "+" : "−"}${Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
const tone = (n: number | null | undefined) => (n == null ? "" : n >= 0 ? css.up : css.down);

function Section({ id, title, note, children }: { id: string; title: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className={css.section} aria-labelledby={id}>
      <div className={css.sectionHead}>
        <h2 id={id} className={css.h2}>{title}</h2>
        {note && <p className={css.note}>{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Position({ symbol, price }: { symbol: string; price: number | null }) {
  const saved = useSavedPortfolio();
  const h = saved.data?.holdings?.find((x) => baseSymbol(x.symbol) === symbol);
  if (!h) return null;
  const invested = h.qty * h.avg_cost;
  const value = price == null ? null : h.qty * price;
  const pnl = value == null ? null : value - invested;
  return (
    <section className={`${css.position} band`} aria-label={`Your ${symbol} position`}>
      <h2 className={css.positionTitle}>You hold {h.qty.toLocaleString("en-IN")} share{h.qty === 1 ? "" : "s"}</h2>
      <dl className={css.positionFacts}>
        <div><dt>Average cost</dt><dd>₹{inr(h.avg_cost)}</dd></div>
        <div><dt>Invested</dt><dd>₹{inr(invested)}</dd></div>
        <div><dt>Value now</dt><dd>{value == null ? "Price unavailable" : `₹${inr(value)}`}</dd></div>
        <div>
          <dt>Profit or loss</dt>
          <dd className={tone(pnl)}>{pnl == null ? "Not counted" : `${pnl >= 0 ? "+" : "−"}₹${inr(Math.abs(pnl))} (${signed((pnl / invested) * 100)}%)`}</dd>
        </div>
      </dl>
      <Link to="/portfolio" className={css.positionLink}>Open portfolio</Link>
    </section>
  );
}

function YearRange({ p }: { p: PatternResult["price"] }) {
  const lo = p["52w_low"], hi = p["52w_high"];
  if (lo == null || hi == null || hi <= lo) return null;
  const at = Math.min(100, Math.max(0, ((p.current - lo) / (hi - lo)) * 100));
  return (
    <div className={css.range}>
      <div className={css.rangeHead}><span>52-week range</span><span>{(((hi - p.current) / hi) * 100).toFixed(1)}% below the high</span></div>
      <div className={css.track}><span style={{ left: `${at}%` }} /></div>
      <div className={css.rangeEnds}><span>₹{inr(lo)}</span><span>₹{inr(hi)}</span></div>
    </div>
  );
}

function readings(p: PatternResult["price"]): { label: string; value: string; meaning: string }[] {
  const out = [];
  if (p.rsi != null) out.push({ label: "RSI (14)", value: p.rsi.toFixed(1), meaning: p.rsi > 70 ? "Above 70, called overbought" : p.rsi < 30 ? "Below 30, called oversold" : "Between 30 and 70" });
  for (const [label, v] of [["EMA 20", p.ema20], ["EMA 50", p.ema50], ["EMA 200", p.ema200]] as const) {
    if (v != null) out.push({ label, value: `₹${inr(v)}`, meaning: `Price is ${Math.abs((p.current / v - 1) * 100).toFixed(1)}% ${p.current >= v ? "above" : "below"}` });
  }
  if (p.atr != null && p.current) out.push({ label: "ATR (14)", value: `₹${inr(p.atr)}`, meaning: `A typical day spans ${((p.atr / p.current) * 100).toFixed(1)}% of the price` });
  return out;
}

const DIRECTION: Record<string, string> = { bullish: "Positive", bearish: "Negative", neutral: "Neutral" };

function Rules({ signals }: { signals: PatternSignal[] }) {
  if (!signals.length) return <p className={css.quiet}>None of the rules crossed a threshold in the latest session.</p>;
  return (
    <ul className={css.rules}>
      {signals.map((g) => (
        <li key={`${g.type}-${g.detail}`} data-dir={g.direction}>
          <span className={css.dir}>{DIRECTION[g.direction] ?? g.direction}</span>
          <span><b>{g.type}</b>{g.detail}</span>
        </li>
      ))}
    </ul>
  );
}

function Technicals({ d }: { d: PatternResult }) {
  return (
    <div className={css.split}>
      <div>
        <dl className={css.table}>
          {readings(d.price).map((r) => <div key={r.label}><dt>{r.label}</dt><dd>{r.value}</dd><dd className={css.meaning}>{r.meaning}</dd></div>)}
        </dl>
      </div>
      <div>
        <YearRange p={d.price} />
        <h3 className={css.h3}>Rules that fired</h3>
        <Rules signals={d.signals ?? []} />
        {d.backtest && <p className={css.evidence}>{d.backtest} Past results on overlapping dates, before costs. <Link to="/backtest">Test a rule properly</Link></p>}
      </div>
    </div>
  );
}

function Fundamentals({ d }: { d: Opportunity }) {
  const f = d.fundamentals ?? {}, an = d.analyst ?? {};
  const rows: [string, string | null | undefined][] = [
    ["Market value", d.market_cap],
    ["P/E, trailing", f.pe != null ? `${f.pe}x` : null],
    ["Return on equity", f.roe],
    ["Revenue growth, year on year", f.revenue_growth],
    ["Debt to equity", f.debt_equity],
    ["Dividend yield", f.dividend_yield],
    ["Analysts' mean target", an.target_mean != null ? `₹${inr(an.target_mean)}${an.upside_pct != null ? ` (${signed(an.upside_pct, 1)}% from price)` : ""}` : null],
    ["Analysts counted", an.num_analysts ? String(an.num_analysts) : null],
  ];
  return (
    <>
      <div className={css.split}>
        <dl className={css.table}>
          {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className={v ? "" : css.missing}>{v ?? "Not available"}</dd></div>)}
        </dl>
        <div>
          <h3 className={css.h3}>What stands out</h3>
          {d.signals?.length
            ? <ul className={css.rules}>{d.signals.map((g) => <li key={g.headline} data-dir={g.sentiment === "positive" ? "bullish" : "caution"}><span className={css.dir}>{g.category}</span><span><b>{g.headline}</b>{g.detail}</span></li>)}</ul>
            : <p className={css.quiet}>No figure crossed a threshold these checks look for.</p>}
        </div>
      </div>
      <p className={css.source}><Provenance source={d.source} asOf={d.as_of} /></p>
    </>
  );
}

function News({ symbol }: { symbol: string }) {
  const q = useNewsFeed({ symbol });
  return (
    <Section id="news" title="Headlines">
      <QueryBoundary query={q} what="headlines" isEmpty={(d) => d.articles.length === 0} empty={{ title: `No recent headlines name ${symbol}` }}>
        {(d) => (
          <>
            <ul className={css.items}>
              {d.articles.slice(0, 6).map((a, i) => (
                <li key={`${a.title}-${i}`}>
                  {a.link ? <a href={a.link} target="_blank" rel="noopener noreferrer">{a.title}</a> : a.title}
                  <span>{[a.publisher, formatAsOf(a.time)].filter(Boolean).join(", ")}</span>
                </li>
              ))}
            </ul>
            <p className={css.source}><Provenance source={d.source} asOf={d.as_of} /></p>
          </>
        )}
      </QueryBoundary>
    </Section>
  );
}

function Filings({ symbol }: { symbol: string }) {
  const q = useFilings({ symbol, category: "", q: "", includeFunds: false });
  return (
    <Section id="filings" title="NSE filings">
      <QueryBoundary query={q} what="NSE filings" isEmpty={(d) => d.items.length === 0} empty={{ title: `No filings from ${symbol} in NSE's recent feeds` }}>
        {(d) => (
          <>
            <ul className={css.items}>
              {d.items.slice(0, 6).map((f) => (
                <li key={f.id}>
                  {f.url ? <a href={f.url} target="_blank" rel="noopener noreferrer">{f.headline}</a> : f.headline}
                  <span>{[f.category, formatAsOf(f.published_at)].filter(Boolean).join(", ")}</span>
                </li>
              ))}
            </ul>
            <p className={css.source}><Provenance source={d.source} asOf={d.as_of} /></p>
          </>
        )}
      </QueryBoundary>
    </Section>
  );
}

function ExplanationBody({ x }: { x: Explanation }) {
  const a = x.agent_contributions ?? {};
  const inputs = ([["Chart", a.chart_agent], ["Fundamentals", a.fundamental_agent], ["News", a.news_agent], ["Market regime", a.regime_agent]] as const).filter(([, card]) => card?.highlight);
  return (
    <div className={css.explain}>
      <p className={css.net}>{x.net_signal}{x.agreement && <span>{x.agreement.agents_agreeing} of {x.agreement.of} readings point the same way</span>}</p>
      <Markdown text={x.synthesis || "AI commentary is unavailable right now. The readings it would have used are below."} />
      <dl className={css.inputs}>{inputs.map(([k, card]) => <div key={k}><dt>{k}</dt><dd>{card?.highlight}</dd></div>)}</dl>
      <Provenance source={x.source} asOf={x.as_of} />
    </div>
  );
}

function Explain({ symbol }: { symbol: string }) {
  const [asked, setAsked] = useState(false);
  const q = useExplanation(symbol, asked);
  return (
    <Section id="explain" title="How the readings fit together" note="AI-written commentary on the chart, fundamentals, headlines and market regime above. It can be wrong, and it is not a recommendation.">
      {asked
        ? <QueryBoundary query={q} what="AI commentary" loadingLabel={`Reading the data for ${symbol}`}>{(x) => <ExplanationBody x={x} />}</QueryBoundary>
        : <button type="button" className="btn btn-secondary" onClick={() => setAsked(true)}>Explain these readings</button>}
    </Section>
  );
}

function CompanyView({ symbol }: { symbol: string }) {
  const [period, setPeriod] = useState<Period>("6mo");
  const q = usePatterns(symbol, period);
  const fundamentals = useOpportunity(symbol);
  const holdings = useSavedPortfolio().data?.holdings;
  const avgCost = holdings?.find((h) => baseSymbol(h.symbol) === symbol)?.avg_cost;
  const d = q.data && !isUnavailable(q.data) ? q.data : null;
  const info = fundamentals.data && !isUnavailable(fundamentals.data) ? fundamentals.data : null;
  const price = d?.price.current ?? null;

  useEffect(() => { if (d) rememberCompany(symbol); }, [d, symbol]);
  useEffect(() => {
    const before = document.title;
    document.title = `${symbol} | InvestEdge`;
    return () => { document.title = before; };
  }, [symbol]);

  return (
    <>
      <header className={css.header}>
        <div className={css.identity}>
          <h1 className={css.symbol}>{symbol}</h1>
          <p className={css.name}>{[d?.name ?? info?.name, info?.sector].filter(Boolean).join(", ") || "Listed on NSE"}</p>
        </div>
        {d && price != null && (
          <div className={css.quote}>
            <div className={css.price}>₹<Tick value={price} format={inr} /></div>
            {d.price.change_pct != null && <div className={`${css.change} ${tone(d.price.change_pct)}`}>{signed(d.price.change_pct)}% <span>from the previous close</span></div>}
            <Provenance source={d.source} asOf={d.as_of} />
          </div>
        )}
      </header>

      <QueryBoundary query={q} what={`${symbol} prices`} loadingLabel={`Loading ${symbol} prices`}>
        {(x) => x.chart_data?.length > 0
          ? <PriceChart data={x.chart_data} symbol={symbol} avgCost={avgCost} controls={<Segmented label="Period" options={PERIODS} value={period} onChange={setPeriod} />} />
          : <EmptyState title="No price history returned" />}
      </QueryBoundary>

      <Position symbol={symbol} price={price} />

      <Section id="technicals" title="Indicator readings" note="Arithmetic on past prices. They describe what the price has done, not what it will do.">
        <QueryBoundary query={q} what="indicator readings">{(x) => <Technicals d={x} />}</QueryBoundary>
      </Section>
      <Section id="fundamentals" title="Fundamentals">
        <QueryBoundary query={fundamentals} what="fundamentals">{(x) => <Fundamentals d={x} />}</QueryBoundary>
      </Section>
      <div className={css.feeds}><News symbol={symbol} /><Filings symbol={symbol} /></div>
      <Explain symbol={symbol} />
      <Disclaimer />
    </>
  );
}

export function CompanyIndex() {
  const navigate = useNavigate();
  const [recent] = useState(recentCompanies);
  return (
    <div className="page-frame">
      <h1 className="page-title">Companies</h1>
      <p className="page-lead" style={{ marginBottom: 28 }}>Price, indicators, fundamentals, headlines and filings for any NSE-listed company, on one page.</p>
      <div className={css.finder} data-onboarding="company">
        <SymbolSearch onSubmit={(v) => navigate(companyPath(v))} submitLabel="Open" picks={POPULAR} picksLabel="Widely held companies" />
      </div>
      {recent.length > 0 && (
        <section aria-labelledby="recent" className={css.recent}>
          <h2 id="recent" className={css.h3}>Recently opened</h2>
          <ul>{recent.map((r) => <li key={r}><Link to={companyPath(r)}>{r}</Link></li>)}</ul>
        </section>
      )}
      <Disclaimer />
    </div>
  );
}

export default function Company() {
  const raw = useParams().symbol ?? "";
  const symbol = baseSymbol(raw);
  const navigate = useNavigate();
  if (!isSymbol(symbol)) return <Navigate to="/company" replace />;
  if (raw !== symbol) return <Navigate to={companyPath(symbol)} replace />;
  return (
    <div className="page-frame">
      <div className={css.finder}><SymbolSearch key={symbol} onSubmit={(v) => navigate(companyPath(v))} submitLabel="Open" placeholder="Open another company" /></div>
      <CompanyView key={symbol} symbol={symbol} />
    </div>
  );
}
