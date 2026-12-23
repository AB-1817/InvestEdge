import { useRegime, type RegimeResult } from "../queries";
import Disclaimer from "./Disclaimer";
import s from "./MarketRegime.module.css";
import { QueryBoundary } from "./ui/QueryBoundary";
import { Provenance } from "./ui/States";

const THEMES: Record<string, string> = {
  "Bull Run": "linear-gradient(135deg, #065f46 0%, #047857 100%)",
  "Bear Phase": "linear-gradient(135deg, #7f1d1d 0%, #b91c1c 100%)",
  "Sideways Chop": "linear-gradient(135deg, #78350f 0%, #b45309 100%)",
  "High Volatility": "linear-gradient(135deg, #1e1b4b 0%, #6d28d9 100%)",
};
const NEUTRAL_THEME = "linear-gradient(135deg, #334155 0%, #475569 100%)";

const fmt = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString("en-IN"));
const signed = (n: number | null) => (n == null ? "—" : `${n >= 0 ? "+" : ""}${n}%`);

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className={s.metric}>
      <div className={s.metricLabel}>{label}</div>
      <div className={s.metricValue}>{value}</div>
    </div>
  );
}

function Body({ d }: { d: RegimeResult }) {
  const m = d.metrics;
  const above = m.nifty != null && m.ema20 != null ? m.nifty > m.ema20 : null;
  return (
    <>
      <section className={s.hero} style={{ background: THEMES[d.regime] ?? NEUTRAL_THEME }} aria-label="Current regime">
        <div className={s.regime}>{d.regime}</div>
        <p className={s.desc}>{d.description}</p>
        <div className={s.metrics}>
          <Metric label="Nifty 50" value={fmt(m.nifty)} />
          <Metric label="RSI" value={fmt(m.rsi)} />
          <Metric label="20-day return" value={signed(m.ret_20d)} />
          <Metric label="ATR %" value={m.atr_pct == null ? "—" : `${m.atr_pct}%`} />
        </div>
      </section>

      <div className={s.two}>
        <section className={s.panel} aria-labelledby="ema">
          <h2 id="ema" className={s.panelTitle}>EMA structure</h2>
          <div className={s.row}><span>Nifty 50 close</span><b>{fmt(m.nifty)}</b></div>
          <div className={s.row}><span>EMA 20</span><b>{fmt(m.ema20)}</b></div>
          <div className={s.row}><span>EMA 50</span><b>{fmt(m.ema50)}</b></div>
          {above !== null && <div className={s.note}>{above ? "Close above EMA 20 (short-term trend up)" : "Close below EMA 20 (short-term trend down)"}</div>}
        </section>
        <section className={s.panel} aria-labelledby="perf">
          <h2 id="perf" className={s.panelTitle}>Performance</h2>
          {([["20-day return", m.ret_20d], ["60-day return", m.ret_60d]] as const).map(([label, v]) => (
            <div key={label}>
              <div className={s.row} style={{ borderBottom: 0 }}><span>{label}</span><b style={{ color: (v ?? 0) >= 0 ? "#15803d" : "#dc2626" }}>{signed(v)}</b></div>
              <div className={s.bar} role="presentation"><div className={s.fill} style={{ width: `${Math.min(Math.abs(v ?? 0) * 5, 100)}%`, background: (v ?? 0) >= 0 ? "#16a34a" : "#ef4444" }} /></div>
            </div>
          ))}
          <div className={s.note}>RSI {fmt(m.rsi)}{m.rsi == null ? "" : m.rsi > 70 ? " — above 70" : m.rsi < 30 ? " — below 30" : " — between 30 and 70"}</div>
        </section>
      </div>

      <section className={s.panel} aria-labelledby="ai">
        <h2 id="ai" className={s.panelTitle}>AI commentary</h2>
        <p style={{ fontSize: 14, color: "var(--text-secondary)", lineHeight: 1.8 }}>{d.ai_insight || "AI commentary is unavailable right now."}</p>
      </section>
      <div style={{ textAlign: "right", marginTop: 8 }}><Provenance source={d.source} asOf={d.as_of} /></div>
    </>
  );
}

export default function MarketRegime() {
  const q = useRegime();
  return (
    <div className={s.page}>
      <div className={s.head}>
        <div>
          <h1 className={s.h1}>Market regime</h1>
          <p className={s.lead}>Rule-based classification of the Nifty 50 phase from EMA, RSI and ATR on daily closes</p>
        </div>
        <button type="button" className={s.btn} onClick={() => void q.refetch()} disabled={q.isFetching}>
          {q.isFetching ? "Refreshing…" : "Refresh"}
        </button>
      </div>
      <Disclaimer style={{ marginBottom: 16 }} />
      <QueryBoundary query={q} what="market regime" loadingLabel="Detecting market regime">
        {(d) => <Body d={d} />}
      </QueryBoundary>
    </div>
  );
}
