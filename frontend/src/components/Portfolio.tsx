import { Markdown } from "../lib/markdown";
import { useState } from "react";
import { ApiError } from "../api";
import { useAnalyzePortfolio, type HoldingInput } from "../queries";
import Disclaimer from "./Disclaimer";
import { ErrorState, Loading, Provenance, UnavailableState } from "./ui/States";

const c = (n: string) => `var(${n})`;

/** Format example only: these are the user's inputs, not market data. */
const SAMPLE = `RELIANCE 50 2800\nHDFCBANK 30 1650\nINFY 100 1420\nTCS 20 3800`;

const Icon = ({ d, size = 16, stroke = "currentColor", strokeWidth = 1.75 }: { d: string; size?: number; stroke?: string; strokeWidth?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={stroke} strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round">
    <path d={d} />
  </svg>
);

const ICONS = {
  wallet:   "M21 12V7a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2M16 12h5M16 12a2 2 0 1 0 4 0 2 2 0 0 0-4 0z",
  trending: "M23 6l-9.5 9.5-5-5L1 18M17 6h6v6",
  pnl:      "M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
  chart:    "M18 20V10M12 20V4M6 20v-6",
  health:   "M22 12h-4l-3 9L9 3l-3 9H2",
  robot:    "M12 2a2 2 0 0 1 2 2v1h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2V4a2 2 0 0 1 2-2zM9 12h6M9 16h4",
  check:    "M20 6L9 17l-5-5",
  back:     "M19 12H5M12 5l-7 7 7 7",
  briefcase:"M20 7H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2zM16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2",
  warn:     "M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01",
  sample:   "M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2M9 5a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2M9 5a2 2 0 0 0 2-2h2a2 2 0 0 0 2 2",
};

export function parseHoldings(raw: string): HoldingInput[] {
  const out: HoldingInput[] = [];
  for (const line of raw.trim().split("\n")) {
    const m = line.match(/^\s*([A-Z0-9&-]+)\s+(\d+)\s+₹?(\d+(?:\.\d+)?)\s*$/i);
    if (m) out.push({ symbol: m[1]!.toUpperCase(), qty: parseInt(m[2]!, 10), avg_cost: parseFloat(m[3]!) });
  }
  return out;
}

function ScoreRing({ score, grade }: { score: number; grade: string }) {
  const color = score >= 85 ? "var(--up)" : score >= 70 ? "var(--warn)" : score >= 55 ? "var(--warn)" : "var(--down)";
  const r = 44, circ = 2 * Math.PI * r;
  const dash = (score / 100) * circ;
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
      <svg width="110" height="110" viewBox="0 0 110 110">
        <circle cx="55" cy="55" r={r} fill="none" stroke={c("--border")} strokeWidth="9" />
        <circle cx="55" cy="55" r={r} fill="none" stroke={color} strokeWidth="9"
          strokeDasharray={`${dash} ${circ}`} strokeDashoffset={circ / 4}
          strokeLinecap="round" style={{ transition: "stroke-dasharray 1s ease" }} />
        <text x="55" y="50" textAnchor="middle" fill={color} fontSize="22" fontWeight="500" fontFamily="Geist Mono Variable, ui-monospace, monospace">{score}</text>
        <text x="55" y="67" textAnchor="middle" fill="var(--text-muted)" fontSize="11" fontFamily="Geist Mono Variable, ui-monospace, monospace">/ 100</text>
      </svg>
      <div style={{ fontSize: 16, fontWeight: 700, color, marginTop: 4 }}>Grade {grade}</div>
    </div>
  );
}

export default function Portfolio() {
  const [raw, setRaw] = useState("");
  const [parseError, setParseError] = useState<string | null>(null);
  const mutation = useAnalyzePortfolio();
  const data = mutation.data?.portfolio;
  const doctor = mutation.data?.doctor;
  const loading = mutation.isPending;
  const summary = data?.summary;
  const inProfit = !!summary && summary.total_pnl >= 0;

  function analyze() {
    const holdings = parseHoldings(raw);
    if (!holdings.length) {
      setParseError("Could not read any holdings. Use one per line: SYMBOL QUANTITY AVERAGE_PRICE (whole-number quantity).");
      return;
    }
    setParseError(null);
    mutation.mutate(holdings);
  }



  return (
    <div className="page-frame" style={{ height: "100%", overflowY: "auto" }}>
      {/* Header */}
      <div data-onboarding="portfolio-doctor" style={{ marginBottom: 28 }}>
        <h1 className="page-title">Portfolio</h1>
        <p className="page-lead">P&L, risk and indicator readings for the holdings you enter, with AI commentary.</p>
      </div>
      <Disclaimer style={{ marginBottom: 16 }} />

      {/* Input */}
      {!data && !loading && (
        <>
          <label htmlFor="holdings" style={{ display: "block", fontSize: 14, fontWeight: 500, marginBottom: 4 }}>Your holdings</label>
          <div id="holdings-help" style={{ fontSize: 14, color: c("--text-muted"), marginBottom: 10 }}>
            One per line: symbol, quantity, average buy price. For example <span className="mono">INFY 100 1420</span>.
          </div>
          <textarea id="holdings" className="input mono" value={raw} onChange={e => setRaw(e.target.value)} rows={6} placeholder={"RELIANCE 50 2800\nINFY 100 1420"} aria-describedby="holdings-help"
            style={{ minHeight: 160, padding: 16, lineHeight: 1.7, resize: "vertical", marginBottom: 16, fontSize: 14 }}
          />
          <div style={{ display: "flex", gap: 12, marginBottom: 32, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-primary" onClick={analyze} disabled={!raw.trim() || loading}>
              {loading ? "Analysing…" : "Analyse portfolio"}
            </button>
            <button type="button" className="btn btn-secondary" onClick={() => setRaw(SAMPLE)}>
              Fill in a sample
            </button>
          </div>
        </>
      )}

      {parseError && <ErrorState message={parseError} />}
      {loading && <Loading label="Fetching prices and running the portfolio analysis" />}
      {mutation.isError && (mutation.error instanceof ApiError && mutation.error.unavailable
        ? <UnavailableState info={mutation.error.unavailable} what="portfolio prices" />
        : <ErrorState message={mutation.error.message} requestId={mutation.error instanceof ApiError ? mutation.error.requestId : null} onRetry={analyze} />)}

      {data && summary && (
        <>
          <div style={{ marginBottom: 12 }}><Provenance source={data.source} asOf={data.as_of} /></div>
          {/* ── Summary Cards ── */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 24 }}>
            {[
              { icon: ICONS.wallet,   label: "Total invested", val: `₹${summary.total_invested?.toLocaleString("en-IN")}`, sub: `Across ${summary.count} holding${summary.count === 1 ? "" : "s"}`, subColor: c("--text-secondary") },
              { icon: ICONS.trending, label: "Current value",  val: `₹${summary.total_current?.toLocaleString("en-IN")}`, sub: `${inProfit ? "↑ +" : "↓ "}₹${Math.abs(summary.total_pnl)?.toLocaleString("en-IN")}`, subColor: inProfit ? "var(--up)" : "var(--down)" },
              { icon: ICONS.pnl,      label: "Total P&L",      val: `${inProfit ? "+" : "−"}₹${Math.abs(summary.total_pnl ?? 0).toLocaleString("en-IN")}`, valColor: inProfit ? "var(--up)" : "var(--down)", sub: "Since you bought", subColor: c("--text-secondary") },
            ].map((s, i) => (
              <div key={i} style={{ background: c("--bg-elevated"), borderRadius: 12, padding: 20, border: `1px solid ${c("--border")}` }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                  <Icon d={s.icon} size={16} stroke={c("--text-muted")} />
                  <span style={{ fontSize: 11, color: c("--text-muted") }}>{s.label}</span>
                </div>
                <div style={{ fontSize: 26, fontWeight: 700, color: s.valColor || c("--text-primary"), marginBottom: 4 }}>{s.val}</div>
                <div style={{ fontSize: 12, color: s.subColor }}>{s.sub}</div>
              </div>
            ))}
            <div className="band" style={{ background: "var(--dark)", borderRadius: 12, padding: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                <Icon d={ICONS.chart} size={16} stroke="#a8acb3" />
                <span style={{ fontSize: 11, color: "var(--on-dark-soft)" }}>Return</span>
              </div>
              <div style={{ fontSize: 32, fontWeight: 700, color: "#fff", marginBottom: 4 }}>{summary.total_pnl_pct}%</div>
              <div style={{ fontSize: 12, color: "var(--on-dark-soft)" }}>Overall portfolio return</div>
            </div>
          </div>

          {/* ── Doctor: Health Score + Sector Allocation + Issues ── */}
          {doctor && (
            <>
              <div style={{ display: "grid", gridTemplateColumns: "220px 1fr", gap: 20, marginBottom: doctor.issues.length > 0 ? 0 : 24 }}>
                {/* Score */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 16, border: `1px solid ${c("--border")}`, padding: 24, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 12 }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), marginBottom: 4, display: "flex", alignItems: "center", gap: 6 }}><Icon d={ICONS.health} size={15} />Health score</div>
                  <ScoreRing score={doctor.score} grade={doctor.grade} />
                  {doctor.issues.length === 0 &&
                    <div style={{ fontSize: 12, color: "var(--up)", textAlign: "center", display: "flex", alignItems: "center", gap: 5 }}><Icon d={ICONS.check} size={13} stroke="#0a7c4a" />No critical issues found</div>
                  }
                </div>

                {/* Sector Allocation */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 16, border: `1px solid ${c("--border")}`, padding: 24 }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), marginBottom: 16 }}>Sector allocation</div>
                  {Object.entries(doctor.sector_allocation).sort((a, b) => b[1] - a[1]).map(([sector, pct], i) => {
                    const colors = ["var(--primary)", "var(--primary)", "var(--primary)", "var(--warn)", "var(--warn)", "var(--down)"];
                    const col = colors[i % colors.length];
                    return (
                      <div key={sector} style={{ marginBottom: 12 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                          <span style={{ fontSize: 13, color: c("--text-primary") }}>{sector}</span>
                          <span style={{ fontSize: 13, fontWeight: 600, color: col }}>{pct}%</span>
                        </div>
                        <div style={{ height: 6, background: c("--border"), borderRadius: 3, overflow: "hidden" }}>
                          <div style={{ width: `${pct}%`, height: "100%", background: col, borderRadius: 3, transition: "width 0.8s ease" }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Issues below sector allocation */}
              {doctor.issues.length > 0 && (
                <div style={{ display: "grid", gridTemplateColumns: `220px 1fr`, gap: 20, marginBottom: 24 }}>
                  <div />
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, paddingTop: 12 }}>
                    {doctor.issues.map((iss, i) => (
                      <div key={i} style={{ display: "flex", alignItems: "flex-start", gap: 8, padding: "10px 14px", background: "var(--down-soft)", borderRadius: 10, borderLeft: "3px solid var(--down)" }}>
                        <Icon d={ICONS.warn} size={14} stroke="#c8202e" />
                        <span style={{ fontSize: 12, color: "var(--down)", lineHeight: 1.5 }}>{iss}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

          {/* ── Holdings Table ── */}
          <div style={{ background: c("--bg-elevated"), borderRadius: 12, border: `1px solid ${c("--border")}`, overflowX: "auto", marginBottom: 24 }}>
            <div style={{ padding: "18px 24px", borderBottom: `1px solid ${c("--border")}` }}>
              <h2 style={{ fontSize: 16, fontWeight: 600, color: c("--text-primary"), marginBottom: 2 }}>Holdings</h2>
              <p style={{ fontSize: 14, color: "var(--body)" }}>Latest prices and indicator readings for each holding</p>
            </div>
            <div data-keep-cols style={{ minWidth: 680, display: "grid", gridTemplateColumns: "2fr 1fr 1.5fr 1.5fr 1.5fr 1fr", padding: "10px 24px", background: c("--bg-surface"), borderBottom: `1px solid ${c("--border")}` }}>
              {["Symbol", "Qty", "Avg cost", "Price", "P&L", "Indicator"].map(h => (
                <div key={h} style={{ fontSize: 11, fontWeight: 600, color: c("--text-muted") }}>{h}</div>
              ))}
            </div>
            {data.holdings?.map((h, i) => {
              if (h.error) return (
                <div key={i} style={{ padding: "14px 24px", borderBottom: i < data.holdings.length - 1 ? `1px solid ${c("--border")}` : "none", color: "var(--down)", fontSize: 13 }}>
                  {h.symbol} — {h.error}
                </div>
              );
              const pos = (h.pnl ?? 0) >= 0;
              const sigMap = {
                accumulate: { bg: "var(--up-soft)", text: "var(--up)", label: "Oversold reading" },
                hold:       { bg: "var(--primary-soft)", text: "var(--primary)", label: "No strong reading" },
                review:     { bg: "var(--down-soft)",  text: "var(--down)", label: "Weak / overbought" },
              };
              const sig = sigMap[(h.signal ?? "hold") as keyof typeof sigMap] ?? sigMap.hold;
              return (
                <div key={i} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1.5fr 1.5fr 1.5fr 1fr", padding: "14px 24px", borderBottom: i < data.holdings.length - 1 ? `1px solid ${c("--border")}` : "none", alignItems: "center" }}>
                  <div>
                    <div style={{ fontSize: 14, fontWeight: 600, color: c("--text-primary"), marginBottom: 2 }}>{h.symbol}</div>
                    {h.weight_pct && <div style={{ fontSize: 11, color: c("--text-muted") }}>{h.weight_pct}% of portfolio</div>}
                  </div>
                  <div style={{ fontSize: 13, color: c("--text-primary") }}>{h.qty}</div>
                  <div style={{ fontSize: 13, color: c("--text-primary") }}>₹{h.avg_cost?.toLocaleString("en-IN")}</div>
                  <div style={{ fontSize: 13, color: c("--text-primary") }}>₹{h.current_price?.toLocaleString("en-IN")}</div>
                  <div>
                    <div style={{ fontSize: 14, fontWeight: 600, color: pos ? "var(--up)" : "var(--down)" }}>{pos ? "+" : "−"}₹{Math.abs(h.pnl ?? 0).toLocaleString("en-IN")}</div>
                    <div style={{ fontSize: 12, color: pos ? "var(--up)" : "var(--down)" }}>{pos ? "+" : ""}{h.pnl_pct}%</div>
                  </div>
                  <div>
                    <span title={h.signal_reason} style={{ padding: "4px 10px", borderRadius: 6, background: sig.bg, color: sig.text, fontSize: 11, fontWeight: 600 }}>{sig.label}</span>
                  </div>
                </div>
              );
            })}
          </div>

          {/* ── Multi-Agent Orchestrated Intelligence & Advice ── */}
          {doctor && (
            <div style={{ marginBottom: 24, display: "flex", flexDirection: "column", gap: 20 }}>
              {/* Orchestrator Hero Synthesis */}
              <div className="band" style={{
                background: "var(--dark)",
                borderRadius: 16, padding: "26px 28px", color: "#fff",
                border: "1px solid rgba(255,255,255,0.12)",
              }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14, flexWrap: "wrap", gap: 10 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <div style={{ width: 32, height: 32, borderRadius: 8, background: "rgba(255,255,255,0.2)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                      <Icon d={ICONS.robot} size={18} stroke="#fff" />
                    </div>
                    <div>
                      <div style={{ fontSize: 16, fontWeight: 700, letterSpacing: "-0.01em" }}>Multi-agent summary</div>
                      <div style={{ fontSize: 11, color: "var(--on-dark-soft)" }}>Combines the market regime, recent news, risk checks and the health score</div>
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span style={{ fontSize: 10, fontWeight: 600, padding: "4px 8px", borderRadius: 20, background: "rgba(255,255,255,0.18)", color: "#fff", display: "flex", alignItems: "center", gap: 4 }}>
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>
                      Regime: {doctor.regime?.regime || "unavailable"}
                    </span>
                    <span style={{ fontSize: 10, fontWeight: 600, padding: "4px 8px", borderRadius: 20, background: "rgba(255,255,255,0.18)", color: "#fff", display: "flex", alignItems: "center", gap: 4 }}>
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2z"/></svg>
                      News: {doctor.relevant_news?.length || 0} feeds
                    </span>
                    <span style={{ fontSize: 10, fontWeight: 600, padding: "4px 8px", borderRadius: 20, background: "rgba(255,255,255,0.18)", color: "#fff", display: "flex", alignItems: "center", gap: 4 }}>
                      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>
                      Grade {doctor.grade}
                    </span>
                  </div>
                </div>
                <div>
                  <Markdown tone="band" text={doctor.synthesized_advice || doctor.ai_advice || "AI commentary unavailable."} />
                </div>
              </div>

              {/* 4 Multi-Agent Attribution Cards */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 16 }}>
                {/* 1. Market Regime Agent */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: "18px 20px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), display: "flex", alignItems: "center", gap: 6 }}>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#1652f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>
                      Market Regime
                    </div>
                    <span style={{ fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 6, background: "var(--primary-soft)", color: "var(--primary)" }}>
                      from Regime Agent
                    </span>
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 600, color: doctor.regime?.color || "var(--primary)", marginBottom: 4 }}>
                    {doctor.regime?.regime || "Unavailable"}
                  </div>
                  <div style={{ fontSize: 12, color: c("--text-secondary"), lineHeight: 1.5 }}>
                    {doctor.regime?.description || (doctor.regime?.status === "unavailable" ? `Data unavailable (${doctor.regime.source})` : "")}
                  </div>
                </div>

                {/* 2. News RAG Agent */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: "18px 20px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), display: "flex", alignItems: "center", gap: 6 }}>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#1652f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2z"/><line x1="8" y1="10" x2="16" y2="10"/><line x1="8" y1="14" x2="16" y2="14"/></svg>
                      Recent news
                    </div>
                    <span style={{ fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 6, background: "rgba(3,105,161,0.1)", color: "var(--primary)" }}>
                      from News Agent
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: c("--text-primary"), fontWeight: 500, marginBottom: 4 }}>
                    {doctor.relevant_news?.[0]?.title ? `"${doctor.relevant_news[0].title}"` : "No headlines found for these tickers"}
                  </div>
                  <div style={{ fontSize: 11, color: c("--text-muted") }}>
                    {doctor.relevant_news?.length ? `Cross-referenced ${doctor.relevant_news.length} recent articles across portfolio tickers.` : "No headlines returned."}
                  </div>
                </div>

                {/* 3. Risk Agent */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: "18px 20px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), display: "flex", alignItems: "center", gap: 6 }}>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#9a5800" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
                      Risk and allocation
                    </div>
                    <span style={{ fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 6, background: "rgba(234,88,12,0.1)", color: "var(--warn)" }}>
                      from Risk Agent
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: c("--text-secondary"), lineHeight: 1.5 }}>
                    {doctor.allocation_summary ? `Allocation: ${doctor.allocation_summary}` : "No allocation summary available."}
                  </div>
                </div>

                {/* 4. Portfolio Doctor */}
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: "18px 20px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), display: "flex", alignItems: "center", gap: 6 }}>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#1652f0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>
                      Health checks
                    </div>
                    <span style={{ fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 6, background: "rgba(124,58,237,0.1)", color: "var(--primary)" }}>
                      from Portfolio Doctor
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: c("--text-secondary"), lineHeight: 1.5 }}>
                    Grade {doctor.grade} ({doctor.score}/100) — {doctor.issues?.length ? `${doctor.issues.length} flagged items.` : "No flagged items."}
                  </div>
                </div>
              </div>

              {/* Cross-Referenced Risk Flags */}
              {doctor.risk_flags?.length > 0 && (
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: 20 }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), marginBottom: 12, display: "flex", alignItems: "center", gap: 7 }}>
                    <Icon d={ICONS.warn} size={15} stroke="#c8202e" />
                    Risk flags
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {doctor.risk_flags.map((rf, idx) => (
                      <div key={idx} style={{
                        display: "flex", alignItems: "flex-start", justifyContent: "space-between",
                        padding: "10px 14px", borderRadius: 8,
                        background: rf.severity === "high" ? "var(--down-soft)" : "var(--warn-soft)",
                        borderLeft: `3px solid ${rf.severity === "high" ? "var(--down)" : "var(--warn)"}`,
                      }}>
                        <div>
                          <div style={{ fontSize: 12, fontWeight: 700, color: rf.severity === "high" ? "var(--down)" : "var(--warn)", marginBottom: 2 }}>
                            {rf.flag}
                          </div>
                          <div style={{ fontSize: 12, color: c("--text-secondary") }}>{rf.detail}</div>
                        </div>
                        <span style={{ fontSize: 10, fontWeight: 600, padding: "2px 8px", borderRadius: 4, background: c("--bg-surface"), color: c("--text-muted"), whiteSpace: "nowrap", marginLeft: 12 }}>
                          {rf.agent}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Action Items */}
              {doctor.suggestions?.length > 0 && (
                <div style={{ background: c("--bg-elevated"), borderRadius: 14, border: `1px solid ${c("--border")}`, padding: 20 }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: c("--text-primary"), marginBottom: 12, display: "flex", alignItems: "center", gap: 7 }}>
                    <Icon d={ICONS.check} size={15} stroke="#1652f0" />
                    Items flagged for review
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    {doctor.suggestions.map((s, i) => (
                      <div key={i} style={{ padding: "10px 14px", background: "var(--primary-soft)", borderRadius: 8, borderLeft: "3px solid var(--primary)", fontSize: 12, color: c("--text-primary"), lineHeight: 1.5 }}>
                        {s}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <button onClick={() => mutation.reset()}
            style={{ padding: "10px 20px", borderRadius: 8, border: `1px solid ${c("--border")}`, background: c("--bg-elevated"), color: c("--text-secondary"), fontSize: 14, cursor: "pointer", display: "flex", alignItems: "center", gap: 7 }}>
            <Icon d={ICONS.back} size={15} />Analyse another portfolio
          </button>
        </>
      )}
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </div>
  );
}
