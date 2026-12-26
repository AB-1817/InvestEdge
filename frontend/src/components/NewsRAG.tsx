import { Markdown } from "../lib/markdown";
import { useState } from "react";
import { ApiError, isUnavailable } from "../api";
import { formatAsOf } from "../lib/format";
import { isIndexQuote, useIndices, useNewsFeed, useNewsStream, useSynthesize, type Synthesis } from "../queries";
import Disclaimer from "./Disclaimer";
import LLMMetricsPanel from "./LLMMetricsPanel";
import { QueryBoundary } from "./ui/QueryBoundary";
import { EmptyState, ErrorState, Provenance, UnavailableState } from "./ui/States";
import SymbolLink from "./ui/SymbolLink";

const QUICK_PROMPTS = ["HDFC Bank Q3 risks", "IT sector outlook", "Nifty 50 technicals"];
const card = { background: "var(--bg-elevated)", borderRadius: 12, padding: 24, border: "1px solid var(--border)" } as const;

function SynthesisCard({ s }: { s: Synthesis }) {
  const refused = s.status === "refused";
  return (
    <section style={{ ...card, background: "var(--surface-soft)", border: 0, marginBottom: 32 }} aria-labelledby="syn">
      <h2 id="syn" style={{ fontSize: 13, color: "var(--primary)", fontWeight: 600, marginBottom: 12 }}>{refused ? "No answer" : "AI summary"}</h2>
      {refused ? <p style={{ fontSize: 15, lineHeight: 1.6 }}>{s.refusal_reason || "There was not enough supporting evidence to answer."}</p> : <Markdown text={s.summary ?? ""} />}
      <div style={{ marginTop: 8 }}><Provenance source={s.source} asOf={s.as_of} /></div>
      {!!s.citations?.length && (
        <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
          <h3 style={{ fontSize: 11, color: "var(--primary)", marginBottom: 8 }}>Sources ({s.citations.length})</h3>
          <ul style={{ display: "flex", flexWrap: "wrap", gap: 6, listStyle: "none", padding: 0 }}>
            {s.citations.map((c, i) => (
              <li key={`${c.source}-${i}`}>
                {c.url ? <a href={c.url} target="_blank" rel="noopener noreferrer" style={{ padding: "6px 10px", borderRadius: 6, fontSize: 11, background: "var(--primary-soft)", color: "var(--primary)" }}>[{i + 1}] {c.source}</a>
                  : <span style={{ padding: "6px 10px", fontSize: 11 }}>[{i + 1}] {c.source}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {s.disclaimer && <p style={{ marginTop: 10, fontSize: 11, color: "var(--text-muted)" }}>{s.disclaimer}</p>}
      {s.trace_id && <div style={{ marginTop: 8, fontSize: 10, color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>trace: {s.trace_id}</div>}
    </section>
  );
}

export default function NewsRAG() {
  const [query, setQuery] = useState("");
  const syn = useSynthesize();
  const focus = syn.data?.analyzed_stocks?.[0];
  const feed = useNewsFeed(focus ? { symbol: focus } : syn.variables ? { q: syn.variables } : {});
  const stream = useNewsStream();
  const indices = useIndices();

  return (
    <div style={{ display: "flex", flexWrap: "wrap", minHeight: "100%", background: "var(--bg-base)" }}>
      <div className="page-frame" style={{ flex: "1 1 520px", minWidth: 0 }}>
        <h1 className="page-title">News</h1>
        <Disclaimer style={{ marginBottom: 16 }} />
        <section style={{ ...card, marginBottom: 32 }} aria-labelledby="ret">
          <h2 id="ret" style={{ fontSize: 18, fontWeight: 600, marginBottom: 2 }}>Ask about the news</h2>
          <p className="page-lead" style={{ marginBottom: 16 }}>Ask about markets, sectors or a specific stock. Answers cite the sources they use.</p>
          <form onSubmit={(e) => { e.preventDefault(); if (query.trim()) syn.mutate(query.trim()); }}>
            <label htmlFor="q" style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>Your question</label>
            <textarea id="q" value={query} onChange={(e) => setQuery(e.target.value)} rows={3} maxLength={1000} placeholder="e.g. Summarize recent coverage of HDFC Bank and the main risks mentioned." style={{ width: "100%", padding: 14, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-surface)", color: "var(--text-primary)", fontSize: 14, resize: "vertical", marginBottom: 12 }} />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }} role="group" aria-label="Quick prompts">
                <span style={{ fontSize: 12, color: "var(--text-secondary)" }}>Quick prompts:</span>
                {QUICK_PROMPTS.map((p) => <button key={p} type="button" onClick={() => setQuery(p)} style={{ padding: "6px 12px", minHeight: 36, borderRadius: 6, border: "1px solid var(--border)", background: "var(--bg-elevated)", color: "var(--text-secondary)", fontSize: 12, cursor: "pointer" }}>{p}</button>)}
              </div>
              <button type="submit" disabled={!query.trim() || syn.isPending} style={{ padding: "10px 20px", minHeight: 44, borderRadius: 8, border: "none", background: query.trim() && !syn.isPending ? "var(--primary)" : "var(--text-muted)", color: "#fff", fontSize: 14, fontWeight: 600, cursor: "pointer" }}>{syn.isPending ? "Synthesizing…" : "Synthesize"}</button>
            </div>
          </form>
        </section>

        {syn.isError && (syn.error instanceof ApiError && syn.error.unavailable
          ? <div style={{ marginBottom: 32 }}><UnavailableState info={syn.error.unavailable} what="news synthesis" /></div>
          : <div style={{ marginBottom: 32 }}><ErrorState message={syn.error.message} requestId={syn.error instanceof ApiError ? syn.error.requestId : null} onRetry={() => syn.mutate(query.trim())} /></div>)}
        {syn.data && <SynthesisCard s={syn.data} />}

        <section aria-labelledby="feed">
          <h2 id="feed" style={{ fontSize: 20, fontWeight: 600, marginBottom: 20 }}>Headlines{focus && <> naming <SymbolLink symbol={focus} /></>}</h2>
          <QueryBoundary query={feed} what="headlines" isEmpty={(d) => d.articles.length === 0} empty={{ title: "No headlines found", hint: "Try a different query." }}>
            {(d) => (
              <>
                <ul style={{ display: "grid", gap: 16, listStyle: "none", padding: 0 }}>
                  {d.articles.slice(0, 8).map((a, i) => (
                    <li key={`${a.title}-${i}`} style={{ ...card, padding: 20 }}>
                      <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 8 }}>{a.publisher || a.symbol}{a.time ? ` · ${formatAsOf(a.time)}` : ""}</div>
                      <h3 style={{ fontSize: 15, fontWeight: 600, lineHeight: 1.4 }}>
                        {a.link ? <a href={a.link} target="_blank" rel="noopener noreferrer" style={{ color: "inherit" }}>{a.title}</a> : a.title}
                      </h3>
                    </li>
                  ))}
                </ul>
                <div style={{ marginTop: 8 }}><Provenance source={d.source} asOf={d.as_of} /></div>
              </>
            )}
          </QueryBoundary>
        </section>
      </div>

      <aside style={{ flex: "0 0 320px", maxWidth: "100%", padding: 24, borderLeft: "1px solid var(--border)" }} aria-label="Market context">
        <div style={{ marginBottom: 16 }}><LLMMetricsPanel /></div>
        <section className="band" style={{ background: "var(--dark)", borderRadius: 12, padding: 20, marginBottom: 24, color: "#fff" }} aria-labelledby="stream">
          <h2 id="stream" style={{ fontSize: 16, marginBottom: 12 }}>Market summary</h2>
          <p style={{ fontSize: 13, color: "var(--on-dark-soft)", lineHeight: 1.6 }}>
            {stream.isPending ? "Loading market summary…" : stream.isError || !stream.data || isUnavailable(stream.data) || !stream.data.text ? "Market summary unavailable right now." : stream.data.text}
          </p>
          {stream.data?.as_of && !isUnavailable(stream.data) && <p style={{ fontSize: 11, color: "var(--on-dark-soft)", marginTop: 8 }}>AI summary of headlines · as of {formatAsOf(stream.data.as_of)}</p>}
        </section>
        <section style={{ padding: 16, background: "var(--bg-surface)", borderRadius: 10 }} aria-label="Indices">
          {indices.isPending ? <span style={{ fontSize: 13, color: "var(--text-muted)" }}>Loading indices…</span>
            : indices.isError ? <span role="alert" style={{ fontSize: 13 }}>Indices unavailable.</span>
            : (["nifty", "sensex"] as const).map((k) => {
                const q = indices.data[k];
                return isIndexQuote(q) ? (
                  <div key={k} style={{ marginBottom: 8 }}>
                    <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>{k === "nifty" ? "Nifty 50" : "Sensex"}</div>
                    <div style={{ fontSize: 16, fontWeight: 600, color: q.change_pct >= 0 ? "var(--accent-green)" : "var(--accent-red)" }}>{q.price.toLocaleString("en-IN")} <span style={{ fontSize: 11 }}>{q.change_pct >= 0 ? "+" : ""}{q.change_pct}%</span></div>
                    <Provenance source={q.source} asOf={q.as_of} />
                  </div>
                ) : <div key={k} style={{ fontSize: 12, color: "var(--text-muted)" }}>{k === "nifty" ? "Nifty 50" : "Sensex"}: data unavailable</div>;
              })}
        </section>
        {!feed.data && !feed.isPending && <EmptyState title="" />}
      </aside>
    </div>
  );
}
