import { Markdown } from "../lib/markdown";
import { useState } from "react";
import { useExplanation, useOpportunity, type Explanation, type Opportunity } from "../queries";
import Disclaimer from "./Disclaimer";
import s from "./StocksAnalysis.module.css";
import { QueryBoundary } from "./ui/QueryBoundary";
import { EmptyState, Provenance } from "./ui/States";
import SymbolSearch from "./ui/SymbolSearch";

const TABS = ["DLF", "RELIANCE", "INFY", "HDFCBANK", "TCS", "WIPRO", "BAJFINANCE"] as const;
const na = (v: string | number | null | undefined, fmt?: (n: number) => string) => (v == null || v === "" ? "N/A" : typeof v === "number" && fmt ? fmt(v) : String(v));

function Agents({ x }: { x: Explanation }) {
  const a = x.agent_contributions ?? {};
  const cards: { title: string; card?: NonNullable<typeof a.chart_agent>; extra?: string }[] = [
    { title: "Chart pattern agent", card: a.chart_agent, extra: a.chart_agent?.backtest },
    { title: "Fundamental agent", card: a.fundamental_agent, extra: a.fundamental_agent?.recommendation ? `Analyst consensus: ${a.fundamental_agent.recommendation.replace("_", " ")}` : undefined },
    { title: "News agent", card: a.news_agent, extra: a.news_agent?.headlines?.[0] ? `“${a.news_agent.headlines[0]}”` : undefined },
    { title: "Market regime agent", card: a.regime_agent },
  ];
  return (
    <div className={s.agents}>
      {cards.map(({ title, card, extra }) => (
        <section key={title} className={s.agent} aria-label={title}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8, gap: 8 }}>
            <b style={{ fontSize: 13 }}>{title}</b>
            {card?.badge && <span className={s.badge}>{card.badge}</span>}
          </div>
          <div style={{ fontSize: 12, fontWeight: 500 }}>{card?.highlight || "No reading available"}</div>
          {extra && <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>{extra}</div>}
        </section>
      ))}
    </div>
  );
}

function Explain({ symbol }: { symbol: string }) {
  const [open, setOpen] = useState(true);
  const q = useExplanation(symbol);
  return (
    <section className={s.panel} aria-labelledby="why">
      <div className={s.panelHead}>
        <div>
          <h2 id="why" style={{ fontSize: 15 }}>Why this reading? Cross-reference of four rule-based agents</h2>
          <p style={{ fontSize: 12, color: "var(--text-secondary)" }}>Chart, fundamentals, news and market regime. Indicator readings, not recommendations.</p>
        </div>
        <button type="button" className={s.btn} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? "Collapse" : "Expand"}
        </button>
      </div>
      {open && (
        <QueryBoundary query={q} what="cross-agent analysis" loadingLabel={`Synthesizing agent readings for ${symbol}`}>
          {(x) => (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div className={`${s.dark} band`}>
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
                  <span><small style={{ color: "var(--muted)" }}>Indicator reading </small><b style={{ background: x.signal_color || "var(--primary)", padding: "3px 12px", borderRadius: 6 }}>{x.net_signal}</b></span>
                  {x.agreement && <span style={{ fontSize: 12 }}>{x.agreement.agents_agreeing}/{x.agreement.of} agents agree · score {x.agreement.total_weighted_score > 0 ? "+" : ""}{x.agreement.total_weighted_score}</span>}
                </div>
                <Markdown tone="band" text={x.synthesis || "AI commentary unavailable."} />
                <div style={{ marginTop: 8, color: "var(--muted)" }}><Provenance source={x.source} asOf={x.as_of} /></div>
              </div>
              <Agents x={x} />
              {!!x.risk_factors?.length && (
                <div style={{ padding: "12px 16px", background: "var(--down-soft)", borderRadius: 10, borderLeft: "3px solid var(--down)" }}>
                  <b style={{ fontSize: 12, color: "var(--down)" }}>Cross-agent risk factors</b>
                  <ul style={{ margin: "6px 0 0 16px", fontSize: 12 }}>{x.risk_factors.map((r) => <li key={r}>{r}</li>)}</ul>
                </div>
              )}
            </div>
          )}
        </QueryBoundary>
      )}
    </section>
  );
}

function SignalList({ title, items, kind }: { title: string; items: Opportunity["signals"]; kind: "pos" | "cau" }) {
  if (!items?.length) return null;
  return (
    <section className={s.sigCard} aria-label={title}>
      <h3 className={s.sigHead}>{title} <span style={{ marginLeft: "auto" }}>{items.length}</span></h3>
      <ul className={s.sigList}>
        {items.map((g) => (
          <li key={`${g.category}-${g.headline}`} className={`${s.sig} ${kind === "pos" ? s.pos : s.cau}`}><b>{g.headline}</b>{g.detail}</li>
        ))}
      </ul>
    </section>
  );
}

function Result({ d }: { d: Opportunity }) {
  const pos = d.signals?.filter((g) => g.sentiment === "positive") ?? [];
  const cau = d.signals?.filter((g) => g.sentiment === "caution") ?? [];
  const f = d.fundamentals ?? {};
  const an = d.analyst ?? {};
  const metrics: [string, string, string][] = [
    ["P/E ratio", f.pe ? `${f.pe}x` : "N/A", "Trailing P/E"],
    ["ROE", na(f.roe), "Quality factor"],
    ["Revenue growth", na(f.revenue_growth), "YoY"],
    ["Debt / equity", na(f.debt_equity), "Balance sheet"],
    ["Dividend yield", na(f.dividend_yield), "Payout"],
  ];
  return (
    <>
      <div className={s.top}>
        <section className={`${s.hero} band`} aria-label="Company">
          <div className={s.sym}>{d.display}</div>
          <div style={{ fontSize: 13, opacity: 0.85 }}>{d.name || `${d.display}.NS`}</div>
          {d.sector && <div style={{ fontSize: 12, opacity: 0.75, marginTop: 4 }}>{d.sector} · {d.industry}</div>}
          <div className={s.price}>{d.current_price != null ? `₹${d.current_price.toFixed(2)}` : "—"}</div>
          {d.market_cap && <div style={{ fontSize: 12, opacity: 0.8 }}>{d.market_cap}</div>}
        </section>
        <section className={s.grey} aria-label="Indicator summary">
          <div style={{ fontSize: 13, opacity: 0.8 }}>Indicator summary</div>
          <div style={{ fontSize: 22, fontWeight: 700, margin: "6px 0" }}>{pos.length} positive · {cau.length} caution</div>
          <div style={{ fontSize: 12, opacity: 0.75 }}>Counted from {d.signals?.length ?? 0} rule-based fundamental checks</div>
          <div className={s.kv}>
            <div><div className={s.k}>Analyst target (mean)</div><div className={s.v}>{an.target_mean ? `₹${an.target_mean.toFixed(1)}` : "N/A"}</div></div>
            <div><div className={s.k}>Implied vs price</div><div className={s.v}>{an.upside_pct != null ? `${an.upside_pct > 0 ? "+" : ""}${an.upside_pct.toFixed(1)}%` : "N/A"}</div></div>
            <div><div className={s.k}>Recommendation</div><div className={s.v} style={{ fontSize: 14, textTransform: "capitalize" }}>{an.recommendation?.replace("_", " ") || "N/A"}</div></div>
            <div><div className={s.k}>Analysts</div><div className={s.v} style={{ fontSize: 14 }}>{an.num_analysts || "N/A"}</div></div>
          </div>
        </section>
      </div>
      <div style={{ marginBottom: 12 }}><Provenance source={d.source} asOf={d.as_of} /></div>
      <div className={s.strip}>
        {metrics.map(([label, value, sub]) => (
          <div key={label} className={s.metric}><div className={s.mLabel}>{label}</div><div className={s.mValue}>{value}</div><div className={s.mLabel} style={{ marginTop: 4, textTransform: "none" }}>{sub}</div></div>
        ))}
      </div>
      <Explain symbol={d.display} />
      <div className={s.sig2}>
        <SignalList title="Positive signals" items={pos} kind="pos" />
        <SignalList title="Caution signals" items={cau} kind="cau" />
      </div>
      {d.signals?.length === 0 && <EmptyState title={`No fundamental signals for ${d.display}`} hint="Data may be limited for this stock." />}
    </>
  );
}

export default function StocksAnalysis() {
  const [symbol, setSymbol] = useState<string>("DLF");
  const q = useOpportunity(symbol);
  return (
    <div className={s.page}>
      <h1 className={s.h1}>Stocks</h1>
      <p className={s.lead}>Rule-based indicators and fundamentals, with AI commentary.</p>
      <Disclaimer style={{ marginBottom: 16 }} />
      <div data-onboarding="stocks">
        <SymbolSearch onSubmit={setSymbol} busy={q.isFetching} picks={TABS} submitLabel="Scout" placeholder="Search stock… (e.g. TATAMOTORS)" />
      </div>
      <QueryBoundary query={q} what={`${symbol} analysis`} loadingLabel={`Analyzing ${symbol}`}>
        {(d) => <Result d={d} />}
      </QueryBoundary>
    </div>
  );
}
