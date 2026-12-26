import { Markdown } from "../lib/markdown";
import { useState } from "react";
import { useEarningsSetup, type EarningsSetup } from "../queries";
import Disclaimer from "./Disclaimer";
import css from "./Earnings.module.css";
import EarningsResults, { PastReactions } from "./EarningsResults";
import { QueryBoundary } from "./ui/QueryBoundary";
import { EmptyState, Provenance } from "./ui/States";
import SymbolLink from "./ui/SymbolLink";
import SymbolSearch from "./ui/SymbolSearch";

const POPULAR = ["RELIANCE", "HDFCBANK", "INFY", "TCS", "SBIN", "BAJFINANCE", "ICICIBANK", "WIPRO", "LT", "AXISBANK", "MARUTI"] as const;
const card = { background: "var(--bg-elevated)", borderRadius: 16, border: "1px solid var(--border)", padding: 24 } as const;
const pct = (n: number | null | undefined) => (n == null ? "—" : `${n >= 0 ? "+" : ""}${n}%`);

function Result({ d }: { d: EarningsSetup }) {
  const rows: { label: string; val: string; color?: string }[] = [
    { label: "10-day return", val: pct(d.metrics.ret_10d), color: d.metrics.ret_10d >= 0 ? "var(--up)" : "var(--down)" },
    { label: "Volume ratio", val: `${d.metrics.vol_ratio}x` },
    { label: "Headline keyword tone", val: d.metrics.news_sentiment },
    { label: "Analyst consensus (Yahoo)", val: d.metrics.rec?.replace("_", " ") || "Not available" },
    { label: "Analysts' target against price", val: d.metrics.upside == null ? "Not available" : pct(d.metrics.upside), color: d.metrics.upside == null ? undefined : d.metrics.upside >= 0 ? "var(--up)" : "var(--down)" },
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 24 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <section style={card} aria-labelledby="score">
          <h2 id="score" style={{ fontSize: 20, marginBottom: 4 }}><SymbolLink symbol={d.symbol} /></h2>
          <p style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 16 }}>Setup score (uncalibrated heuristic, not a probability)</p>
          <div role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={d.setup_score} aria-label="Setup score" style={{ height: 12, background: "var(--border)", borderRadius: 6, overflow: "hidden" }}>
            <div style={{ width: `${d.setup_score}%`, height: "100%", background: "var(--primary)" }} />
          </div>
          <div style={{ textAlign: "center", marginTop: 8, fontSize: 32, fontWeight: 800 }}>{d.setup_score}<span style={{ fontSize: 14, fontWeight: 500, color: "var(--text-muted)" }}> / 100</span></div>
          <div style={{ textAlign: "center", marginTop: 8, fontWeight: 700 }}>{d.verdict}</div>
          <p style={{ marginTop: 12, fontSize: 11, color: "var(--text-muted)", textAlign: "center" }}>
            Starts at {d.base_score}; adjusted by the factors listed. <Provenance source={d.source} asOf={d.as_of} />
          </p>
        </section>
        <section style={{ ...card, padding: 20 }} aria-labelledby="km">
          <h2 id="km" style={{ fontSize: 13, marginBottom: 12 }}>Key metrics</h2>
          {rows.map((m) => (
            <div key={m.label} style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
              <span style={{ fontSize: 12, color: "var(--text-muted)" }}>{m.label}</span>
              <span style={{ fontSize: 13, fontWeight: 600, color: m.color }}>{m.val}</span>
            </div>
          ))}
        </section>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <section style={card} aria-labelledby="factors">
          <h2 id="factors" style={{ fontSize: 15, marginBottom: 16 }}>Scoring factors</h2>
          {d.signals.length === 0 ? <EmptyState title="No scoring factors applied" /> : (
            <ul style={{ display: "flex", flexDirection: "column", gap: 10, listStyle: "none", padding: 0 }}>
              {d.signals.map((f) => {
                const pos = String(f.pts).startsWith("+");
                return (
                  <li key={f.factor} style={{ display: "flex", gap: 14, padding: "12px 16px", borderRadius: 10, background: pos ? "var(--up-soft)" : "var(--down-soft)", borderLeft: `3px solid ${pos ? "var(--up)" : "var(--down)"}` }}>
                    <b style={{ minWidth: 32, color: pos ? "var(--up)" : "var(--down)" }}>{f.pts}</b>
                    <div><div style={{ fontSize: 13, fontWeight: 600 }}>{f.factor}</div><div style={{ fontSize: 12, color: "var(--text-muted)" }}>{f.desc}</div></div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
        <section className="band" style={{ ...card, background: "var(--dark)", color: "var(--on-dark-soft)" }} aria-labelledby="ai">
          <h2 id="ai" style={{ fontSize: 15, color: "#fff", marginBottom: 12 }}>AI commentary</h2>
          <Markdown tone="band" text={d.ai_analysis || "Commentary unavailable."} />
        </section>
      </div>
    </div>
  );
}

export default function EarningsPredictor() {
  const [symbol, setSymbol] = useState<string | null>(null);
  const q = useEarningsSetup(symbol);
  return (
    <div className="page-frame">
      <h1 className="page-title">Earnings setup</h1>
      <p className="page-lead" style={{ marginBottom: 16 }}>What a company has reported, how its price moved when it did, and a rule-based score of the setup now. Not a prediction of results.</p>
      <Disclaimer style={{ marginBottom: 16 }} />
      <div data-onboarding="earnings-study"><SymbolSearch onSubmit={setSymbol} busy={q.isFetching} picks={POPULAR} /></div>
      {!symbol ? (
        <EmptyState title="Pick a company to see its results" hint="Try one of the quick picks above." />
      ) : (
        <>
          <EarningsResults key={symbol} symbol={symbol} />
          <QueryBoundary query={q} what={`${symbol} earnings setup`} loadingLabel="Analyzing earnings signals">
            {(d) => (
              <>
                <PastReactions events={d.event_study?.event_history ?? []} />
                <h2 className={css.h2} style={{ marginBottom: 20 }}>The setup now</h2>
                <Result d={d} />
              </>
            )}
          </QueryBoundary>
        </>
      )}
    </div>
  );
}
