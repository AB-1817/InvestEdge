import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { apiFetch } from "../api";
import { useTrackDetail, useTrackSignals, useTrackSummary, type TrackSummary } from "../queries";
import Disclaimer from "./Disclaimer";
import { QueryBoundary } from "./ui/QueryBoundary";
import { ErrorState } from "./ui/States";

const HORIZONS = [{ days: 1, label: "+1 trading day" }, { days: 5, label: "+5 trading days" }, { days: 15, label: "+15 trading days" }];
const RESULTS = ["ALL", "SUCCESS", "FAILURE", "NEUTRAL"] as const;
const COLS = "1fr 1fr 1.5fr 1fr 1fr 1fr 1fr 1fr 1fr 0.8fr";
const card = { background: "var(--bg-elevated)", borderRadius: 14, border: "1px solid var(--border)", padding: 20 } as const;
const signed = (n: number | null | undefined) => (n == null ? "—" : `${n >= 0 ? "+" : ""}${n}%`);
const tone = (n: number | null | undefined) => (n == null ? "var(--text-muted)" : n >= 0 ? "#15803d" : "#dc2626");

function Summary({ s }: { s: TrackSummary }) {
  const items = [
    { label: "Hit rate", value: s.win_rate_pct == null ? "—" : `${s.win_rate_pct}%`, sub: `n = ${s.sample_size}` },
    { label: "Average return", value: signed(s.avg_return_pct), color: tone(s.avg_return_pct), sub: `Median: ${s.median_return_pct ?? "—"}%` },
    { label: "Average alpha vs Nifty 50", value: signed(s.avg_alpha_pct), color: tone(s.avg_alpha_pct), sub: "Excess over Nifty 50" },
    { label: "Signals", value: `${s.resolved_signals} resolved`, sub: `${s.pending_signals} pending horizon` },
  ];
  return (
    <>
      <div data-onboarding="signal-track-record" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16, marginBottom: 12 }}>
        {items.map((i) => (
          <div key={i.label} style={card}>
            <div style={{ fontSize: 11, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 6 }}>{i.label}</div>
            <div style={{ fontSize: 26, fontWeight: 800, color: i.color }}>{i.value}</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>{i.sub}</div>
          </div>
        ))}
      </div>
      {s.sample_size < 30 && <p role="note" style={{ fontSize: 12, color: "#b45309", marginBottom: 20 }}>Only {s.sample_size} resolved signal{s.sample_size === 1 ? "" : "s"}: too few to say anything statistically meaningful about hit rate or alpha.</p>}
    </>
  );
}

function DetailDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useTrackDetail(id);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }} onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="dlg" onClick={(e) => e.stopPropagation()} style={{ ...card, padding: 28, width: 560, maxWidth: "92%", maxHeight: "90vh", overflowY: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 20 }}>
          <h2 id="dlg" style={{ fontSize: 18 }}>Signal snapshot</h2>
          <button type="button" onClick={onClose} aria-label="Close" autoFocus style={{ background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", fontSize: 18, minWidth: 44, minHeight: 44 }}>✕</button>
        </div>
        <QueryBoundary query={q} what="signal snapshot">
          {(d) => (
            <>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 20, fontSize: 13 }}>
                <div><b>Symbol:</b> {d.symbol}</div><div><b>Signal ID:</b> {d.signal_id}</div>
                <div><b>Timestamp:</b> {d.signal_timestamp}</div><div><b>Signal price:</b> ₹{d.signal_price}</div>
                <div><b>Market regime:</b> {d.market_regime}</div><div><b>Strategy:</b> {d.strategy_name}</div>
                <div><b>Engine version:</b> {d.engine_version}</div>
              </div>
              <h3 style={{ fontSize: 11, textTransform: "uppercase", color: "var(--text-muted)", marginBottom: 8 }}>Captured indicator snapshot</h3>
              <pre style={{ fontSize: 11, background: "var(--bg-surface)", border: "1px solid var(--border)", borderRadius: 10, padding: 14, marginBottom: 20, whiteSpace: "pre-wrap" }}>{JSON.stringify(d.source_data_snapshot, null, 2)}</pre>
              <h3 style={{ fontSize: 12, textTransform: "uppercase", color: "var(--text-muted)", marginBottom: 8 }}>Outcomes by horizon</h3>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 10 }}>
                {d.outcomes?.map((o) => (
                  <div key={o.horizon_days} style={{ background: "var(--bg-surface)", borderRadius: 8, border: "1px solid var(--border)", padding: 12, textAlign: "center" }}>
                    <div style={{ fontSize: 11, fontWeight: 700 }}>+{o.horizon_days} trading days</div>
                    <div style={{ fontSize: 16, fontWeight: 800, color: tone(o.return_pct) }}>{o.status === "RESOLVED" ? signed(o.return_pct) : "PENDING"}</div>
                    <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>{o.status === "RESOLVED" ? `Alpha: ${o.alpha_pct}%` : "Awaiting session"}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </QueryBoundary>
      </div>
    </div>
  );
}

export default function SignalTrackRecord() {
  const [horizon, setHorizon] = useState(15);
  const [result, setResult] = useState<(typeof RESULTS)[number]>("ALL");
  const [sym, setSym] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const summary = useTrackSummary(horizon);
  const signals = useTrackSignals(horizon, result);
  const qc = useQueryClient();
  const evaluate = useMutation({
    mutationFn: () => apiFetch<unknown>("/api/track-record/evaluate", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["track-summary"] }).then(() => qc.invalidateQueries({ queryKey: ["track-signals"] })),
  });

  return (
    <div style={{ padding: "28px 32px", background: "var(--bg-base)" }}>
      <div style={{ marginBottom: 20, display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div>
          <h1 style={{ fontSize: 26, fontWeight: 700, marginBottom: 6 }}>Signal track record</h1>
          <p style={{ fontSize: 13, color: "var(--text-secondary)" }}>Outcomes of signals InvestEdge recorded at the time, measured over fixed trading-session horizons.</p>
        </div>
        <button type="button" onClick={() => evaluate.mutate()} disabled={evaluate.isPending} style={{ padding: "10px 18px", minHeight: 44, borderRadius: 8, border: "none", background: "#047857", color: "#fff", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>
          {evaluate.isPending ? "Evaluating…" : "Evaluate pending signals"}
        </button>
      </div>
      {evaluate.isError && <div style={{ marginBottom: 16 }}><ErrorState message={`Evaluation failed: ${evaluate.error.message}`} onRetry={() => evaluate.mutate()} /></div>}
      <Disclaimer style={{ marginBottom: 16 }} />
      <p style={{ fontSize: 12, color: "var(--text-secondary)", lineHeight: 1.6, background: "var(--bg-surface)", border: "1px solid var(--border)", borderRadius: 12, padding: 16, marginBottom: 20 }}>
        <strong>Method: </strong>signals are recorded when generated and evaluated later against the close price after the chosen number of trading sessions, net of nothing: no costs or slippage are applied. Alpha is the return minus the Nifty 50 return over the same window. This is a live log, not a backtest, and past results do not predict future ones.
      </p>

      <div role="group" aria-label="Horizon" style={{ display: "flex", gap: 8, marginBottom: 20, flexWrap: "wrap" }}>
        {HORIZONS.map((h) => (
          <button key={h.days} type="button" aria-pressed={horizon === h.days} onClick={() => setHorizon(h.days)} style={{ padding: "8px 16px", minHeight: 40, borderRadius: 20, border: "1px solid var(--border)", background: horizon === h.days ? "#047857" : "var(--bg-elevated)", color: horizon === h.days ? "#fff" : "var(--text-secondary)", fontSize: 12, cursor: "pointer" }}>{h.label}</button>
        ))}
      </div>

      <QueryBoundary query={summary} what="track-record summary">{(s) => <Summary s={s} />}</QueryBoundary>

      <div style={{ ...card, padding: 16, margin: "20px 0", display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
        <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--text-muted)" }}>
          Symbol
          <input value={sym} onChange={(e) => setSym(e.target.value)} placeholder="Filter by symbol" style={{ width: 200, padding: "8px 12px", minHeight: 40, borderRadius: 6, border: "1px solid var(--border)", background: "var(--bg-surface)", color: "var(--text-primary)", fontSize: 13 }} />
        </label>
        <div role="group" aria-label="Result filter" style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <span style={{ fontSize: 12, color: "var(--text-muted)" }}>Result:</span>
          {RESULTS.map((r) => (
            <button key={r} type="button" aria-pressed={result === r} onClick={() => setResult(r)} style={{ padding: "6px 12px", minHeight: 36, borderRadius: 6, border: "1px solid var(--border)", background: result === r ? "#047857" : "var(--bg-surface)", color: result === r ? "#fff" : "var(--text-secondary)", fontSize: 12, cursor: "pointer" }}>{r}</button>
          ))}
        </div>
      </div>

      <QueryBoundary
        query={signals}
        what="signal log"
        isEmpty={(d) => d.signals.filter((s) => !sym.trim() || s.symbol.includes(sym.trim().toUpperCase())).length === 0}
        empty={{ title: "No recorded signals for this filter", hint: "Signals appear here once InvestEdge records them and their horizon has passed." }}
      >
        {(d) => {
          const rows = d.signals.filter((s) => !sym.trim() || s.symbol.includes(sym.trim().toUpperCase()));
          return (
            <div style={{ ...card, padding: 0, overflowX: "auto", marginBottom: 28 }} role="table" aria-label="Signal log">
              <div role="row" data-keep-cols style={{ minWidth: 900, display: "grid", gridTemplateColumns: COLS, padding: "12px 20px", background: "var(--bg-surface)", borderBottom: "1px solid var(--border)" }}>
                {["DATE", "SYMBOL", "SIGNAL TYPE", "SIGNAL PRICE", "EVAL DATE", "OUTCOME", "RETURN %", "ALPHA %", "RESULT", ""].map((h, i) => <div key={i} role="columnheader" style={{ fontSize: 10, fontWeight: 700, color: "var(--text-muted)" }}>{h}</div>)}
              </div>
              {rows.map((s) => {
                const done = s.status === "RESOLVED";
                return (
                  <div key={s.signal_id} role="row" data-keep-cols style={{ minWidth: 900, display: "grid", gridTemplateColumns: COLS, padding: "12px 20px", borderBottom: "1px solid var(--border)", alignItems: "center", fontSize: 13 }}>
                    <div role="cell">{s.signal_timestamp?.slice(0, 10)}</div>
                    <div role="cell" style={{ fontWeight: 700 }}>{s.symbol}</div>
                    <div role="cell" style={{ fontSize: 12 }}>{s.signal_type}</div>
                    <div role="cell">₹{s.signal_price}</div>
                    <div role="cell">{s.evaluation_date || "Pending"}</div>
                    <div role="cell">{s.outcome_price ? `₹${s.outcome_price}` : "Pending"}</div>
                    <div role="cell" style={{ fontWeight: 700, color: done ? tone(s.return_pct) : "var(--text-muted)" }}>{done ? signed(s.return_pct) : "Pending"}</div>
                    <div role="cell" style={{ fontWeight: 600, color: done ? tone(s.alpha_pct) : "var(--text-muted)" }}>{done ? signed(s.alpha_pct) : "Pending"}</div>
                    <div role="cell" style={{ fontSize: 10, fontWeight: 700 }}>{s.status === "PENDING" ? "PENDING" : s.result}</div>
                    <div role="cell"><button type="button" onClick={() => setSelected(s.signal_id)} style={{ padding: "6px 10px", minHeight: 32, borderRadius: 4, border: "1px solid var(--border)", background: "var(--bg-surface)", color: "var(--text-secondary)", fontSize: 11, cursor: "pointer" }}>Snapshot</button></div>
                  </div>
                );
              })}
            </div>
          );
        }}
      </QueryBoundary>
      {selected && <DetailDialog id={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
