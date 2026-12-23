import { useState } from "react";
import { usePatterns, type PatternResult } from "../queries";
import CandleChart from "./CandleChart";
import Disclaimer from "./Disclaimer";
import { QueryBoundary } from "./ui/QueryBoundary";
import { EmptyState, Provenance } from "./ui/States";
import SymbolSearch from "./ui/SymbolSearch";

const QUICK = ["RELIANCE", "HDFCBANK", "INFY", "TCS", "BAJFINANCE", "SBIN", "ICICIBANK"] as const;
const PERIODS = [{ label: "3M", value: "3mo" }, { label: "6M", value: "6mo" }, { label: "1Y", value: "1y" }] as const;
type Period = (typeof PERIODS)[number]["value"];

const fmt0 = (n: number) => n.toLocaleString("en-IN", { maximumFractionDigits: 0 });

interface Tile { label: string; value: string; sub: string; subColor: string; bar?: number; barColor?: string }

function tiles(p: PatternResult["price"]): Tile[] {
  const out: Tile[] = [];
  if (p.rsi != null) {
    out.push({ label: "RSI (14)", value: p.rsi.toFixed(1), sub: p.rsi < 35 ? "Below 35" : p.rsi > 65 ? "Above 65" : "Between 35 and 65", subColor: p.rsi < 35 ? "#15803d" : p.rsi > 65 ? "#dc2626" : "#6b7280", bar: p.rsi / 100, barColor: "#047857" });
  }
  if (p.ema200 != null) {
    const above = p.current > p.ema200;
    out.push({ label: "EMA 200", value: `₹${fmt0(p.ema200)}`, sub: above ? "Price above EMA 200" : "Price below EMA 200", subColor: above ? "#15803d" : "#dc2626" });
  }
  if (p.ema20 != null && p.ema50 != null) {
    out.push({ label: "EMA 20 − EMA 50", value: (p.ema20 - p.ema50).toFixed(1), sub: p.ema20 > p.ema50 ? "EMA 20 above EMA 50" : "EMA 20 below EMA 50", subColor: p.ema20 > p.ema50 ? "#15803d" : "#dc2626" });
  }
  if (p.atr != null && p.current) {
    const r = p.atr / p.current;
    out.push({ label: "ATR % of price", value: `${(r * 100).toFixed(1)}%`, sub: r > 0.025 ? "Wide daily range" : r > 0.015 ? "Moderate daily range" : "Narrow daily range", subColor: "#b45309", bar: Math.min(1, r / 0.04), barColor: "#d97706" });
  }
  const hi = p["52w_high"], lo = p["52w_low"];
  if (hi != null) out.push({ label: "52W high", value: `₹${fmt0(hi)}`, sub: `${(((hi - p.current) / hi) * 100).toFixed(1)}% below high`, subColor: "#6b7280" });
  if (lo != null) out.push({ label: "52W low", value: `₹${fmt0(lo)}`, sub: `${(((p.current - lo) / lo) * 100).toFixed(1)}% above low`, subColor: "#6b7280" });
  return out;
}

function Result({ d, onNav }: { d: PatternResult; onNav?: (id: string) => void }) {
  const p = d.price;
  const biasColor = d.bias === "bullish" ? "#16a34a" : d.bias === "bearish" ? "#dc2626" : "#6b7280";
  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 16, marginBottom: 20 }}>
        <div>
          <div style={{ fontSize: 13, color: "var(--text-secondary)" }}>{d.display} · NSE</div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
            <span style={{ fontSize: 36, fontWeight: 700 }}>₹{p.current.toLocaleString("en-IN")}</span>
            {p.change_pct != null && <span style={{ fontSize: 16, fontWeight: 600, color: p.change_pct >= 0 ? "#15803d" : "#dc2626" }}>{p.change_pct >= 0 ? "▲" : "▼"} {Math.abs(p.change_pct)}%</span>}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>O ₹{p.open} · H ₹{p.high} · L ₹{p.low}</div>
          <Provenance source={d.source} asOf={d.as_of} />
        </div>
        <div style={{ padding: "10px 20px", borderRadius: 10, border: "1px solid var(--border)", background: "var(--bg-elevated)", textAlign: "center" }}>
          <div style={{ fontSize: 11, color: "var(--text-muted)", letterSpacing: "0.05em" }}>INDICATOR BIAS</div>
          <div style={{ fontSize: 18, fontWeight: 700, color: biasColor, textTransform: "uppercase" }}>{d.bias}</div>
          <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{d.bias_counts?.bullish ?? 0} bullish · {d.bias_counts?.bearish ?? 0} bearish</div>
        </div>
      </div>

      {d.chart_data?.length > 0 ? (
        <div style={{ marginBottom: 24 }}><CandleChart data={d.chart_data} symbol={d.display} signals={d.signals ?? []} /></div>
      ) : <EmptyState title="No chart data returned" />}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 12, marginBottom: 28 }}>
        {tiles(p).map((m) => (
          <div key={m.label} style={{ padding: 16, background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 12 }}>
            <div style={{ fontSize: 10, color: "var(--text-muted)", fontWeight: 500, letterSpacing: "0.06em", textTransform: "uppercase", marginBottom: 6 }}>{m.label}</div>
            <div style={{ fontSize: 22, fontWeight: 700 }}>{m.value}</div>
            <div style={{ fontSize: 11, color: m.subColor, fontWeight: 500 }}>{m.sub}</div>
            {m.bar != null && <div style={{ marginTop: 8, height: 3, background: "var(--border)", borderRadius: 2 }}><div style={{ width: `${Math.round(m.bar * 100)}%`, height: "100%", background: m.barColor, borderRadius: 2 }} /></div>}
          </div>
        ))}
      </div>

      {d.signals?.length > 0 ? (
        <section style={{ marginBottom: 24 }} aria-labelledby="sigs">
          <h2 id="sigs" style={{ fontSize: 14, fontWeight: 600, marginBottom: 14 }}>Detected signals <span style={{ marginLeft: 8, fontSize: 11, color: "#fff", background: "#047857", borderRadius: 20, padding: "2px 8px" }}>{d.signals.length}</span></h2>
          <ul style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 10, listStyle: "none", padding: 0 }}>
            {d.signals.map((g) => {
              const accent = g.direction === "bullish" ? "#16a34a" : g.direction === "bearish" ? "#dc2626" : "#6b7280";
              return (
                <li key={`${g.type}-${g.detail}`} style={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderLeft: `3px solid ${accent}`, borderRadius: 12, padding: "14px 16px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                    <b style={{ fontSize: 12, color: accent }}>{g.type.toUpperCase()}</b>
                    <span style={{ fontSize: 10, color: "var(--text-muted)" }}>{g.strength}</span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)", lineHeight: 1.6 }}>{g.detail}</div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : <EmptyState title="No signals detected in this window" />}

      {d.backtest && (
        <section style={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 12, overflow: "hidden" }} aria-labelledby="ev">
          <div style={{ padding: "10px 16px", background: "rgba(124,58,237,0.08)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 id="ev" style={{ fontSize: 11, color: "#7c3aed", letterSpacing: "0.06em", textTransform: "uppercase" }}>Historical signal evidence</h2>
            {onNav && <button type="button" onClick={() => onNav("backtest")} style={{ padding: "6px 12px", minHeight: 36, borderRadius: 6, border: "none", background: "#7c3aed", color: "#fff", fontSize: 11, fontWeight: 600, cursor: "pointer" }}>Run full backtest →</button>}
          </div>
          <p style={{ padding: "14px 16px", fontSize: 13, color: "var(--text-secondary)", lineHeight: 1.7 }}>{d.backtest}</p>
        </section>
      )}
    </div>
  );
}

export default function ChartIntelligence({ onNav }: { onNav?: (id: string) => void }) {
  const [symbol, setSymbol] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>("6mo");
  const q = usePatterns(symbol, period);
  return (
    <div style={{ padding: "24px 32px", background: "var(--bg-base)" }}>
      <h1 style={{ fontSize: 26, fontWeight: 700, marginBottom: 6 }}>Chart intelligence</h1>
      <p style={{ fontSize: 13, color: "var(--text-secondary)", marginBottom: 12 }}>RSI, MACD, EMA, Bollinger and volume signals for an NSE symbol.</p>
      <Disclaimer style={{ marginBottom: 16 }} />
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 360px" }}><SymbolSearch onSubmit={setSymbol} busy={q.isFetching} picks={QUICK} placeholder="RELIANCE, TCS, HDFCBANK…" /></div>
        <div role="group" aria-label="Period" style={{ display: "flex", background: "var(--bg-surface)", borderRadius: 8, padding: 3, gap: 2 }}>
          {PERIODS.map((p) => (
            <button key={p.value} type="button" aria-pressed={period === p.value} onClick={() => setPeriod(p.value)} style={{ padding: "8px 14px", minHeight: 40, borderRadius: 6, border: "none", cursor: "pointer", background: period === p.value ? "var(--bg-elevated)" : "transparent", color: period === p.value ? "var(--text-primary)" : "var(--text-muted)", fontSize: 13, fontWeight: period === p.value ? 600 : 400 }}>{p.label}</button>
          ))}
        </div>
      </div>
      {!symbol ? (
        <EmptyState title="Enter a symbol to run the analysis" hint="Pick a quick symbol or type any NSE ticker." />
      ) : (
        <QueryBoundary query={q} what={`${symbol} chart analysis`} loadingLabel={`Running technical analysis on ${symbol}`}>
          {(d) => <Result d={d} onNav={onNav} />}
        </QueryBoundary>
      )}
    </div>
  );
}
