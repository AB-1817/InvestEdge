import { useEffect, useRef, useState } from "react";
import { type BacktestResult, useBacktestStrategies, useRunBacktest } from "../queries";
import { ErrorState, Loading, Provenance } from "./ui/States";
import { useTheme } from "../theme";
import s from "./BacktestEngine.module.css";

const POPULAR_SYMBOLS = ["RELIANCE", "HDFCBANK", "INFY", "TCS", "SBIN", "TATAMOTORS", "ICICIBANK", "BAJFINANCE"];
const sign = (n: number) => (n >= 0 ? "+" : "");
const tone = (n: number) => (n >= 0 ? s.pos : s.neg);
const num = (v: string, fallback: number) => {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n : fallback;
};

function drawEquity(canvas: HTMLCanvasElement, data: BacktestResult["equity_curve"]) {
  const ctx = canvas.getContext("2d");
  if (!ctx || data.length < 2) return;
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#0a0f1e";
  ctx.fillRect(0, 0, W, H);
  const pL = 60, pR = 30, pT = 30, pB = 40;
  const cw = W - pL - pR, ch = H - pT - pB;
  const all = data.flatMap((d) => [d.strategy_equity, d.benchmark_equity]);
  const minV = Math.min(...all) * 0.95;
  const maxV = Math.max(...all) * 1.05;
  const span = maxV - minV || 1;
  const X = (i: number) => pL + (i / (data.length - 1)) * cw;
  const Y = (v: number) => pT + (1 - (v - minV) / span) * ch;

  ctx.strokeStyle = "rgba(148,163,184,0.15)";
  ctx.fillStyle = "#94a3b8";
  ctx.font = "10px Inter, sans-serif";
  ctx.textAlign = "right";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const v = minV + (span * i) / 4;
    const y = Y(v);
    ctx.beginPath(); ctx.moveTo(pL, y); ctx.lineTo(W - pR, y); ctx.stroke();
    ctx.fillText(`₹${Math.round(v).toLocaleString("en-IN")}`, pL - 8, y + 4);
  }
  const line = (key: "strategy_equity" | "benchmark_equity") => {
    ctx.beginPath();
    data.forEach((pt, i) => (i === 0 ? ctx.moveTo(X(i), Y(pt[key])) : ctx.lineTo(X(i), Y(pt[key]))));
  };
  ctx.strokeStyle = "#3b82f6"; ctx.lineWidth = 1.5; ctx.setLineDash([4, 4]);
  line("benchmark_equity"); ctx.stroke(); ctx.setLineDash([]);
  ctx.strokeStyle = "#22c55e"; ctx.lineWidth = 2.5;
  line("strategy_equity"); ctx.stroke();

  ctx.fillStyle = "#94a3b8"; ctx.textAlign = "center";
  const step = Math.max(1, Math.floor(data.length / 5));
  for (let i = 0; i < data.length; i += step) ctx.fillText(data[i]!.date, X(i), H - 15);
}

function Field({ id, label, value, set, small = true }: { id: string; label: string; value: string; set: (v: string) => void; small?: boolean }) {
  return (
    <div>
      <label htmlFor={id} className={s.label}>{label}</label>
      <input id={id} inputMode="decimal" className={`${s.input} ${small ? s.small : ""}`} value={value} onChange={(e) => set(e.target.value)} />
    </div>
  );
}

function Results({ result }: { result: BacktestResult }) {
  const [tab, setTab] = useState<"equity" | "trades">("equity");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const m = result.summary;
  useEffect(() => {
    if (tab === "equity" && canvasRef.current) drawEquity(canvasRef.current, result.equity_curve);
  }, [tab, result]);

  const metrics: [string, string | number][] = [
    ["Total trades", m.total_trades],
    ["Avg trade return", `${sign(m.avg_trade_return_pct)}${m.avg_trade_return_pct}%`],
    ["Sharpe ratio", m.sharpe_ratio ?? "Unavailable"],
    ["Sortino ratio", m.sortino_ratio ?? "Unavailable"],
    ["Best / worst trade", `${sign(m.best_trade_pct)}${m.best_trade_pct}% / ${m.worst_trade_pct}%`],
  ];

  return (
    <>
      <div className={s.cards}>
        <div className={s.card}>
          <div className={s.cap}>Strategy return</div>
          <div className={`${s.big} ${tone(m.total_return_pct)}`}>{sign(m.total_return_pct)}{m.total_return_pct}%</div>
          <div className={s.sub}>CAGR: {m.cagr_pct != null ? `${m.cagr_pct}%` : "Unavailable"}</div>
        </div>
        <div className={s.card}>
          <div className={s.cap}>Benchmark (Nifty 50)</div>
          <div className={s.big}>{sign(m.benchmark_return_pct)}{m.benchmark_return_pct}%</div>
          <div className={`${s.sub} ${tone(m.alpha_pct)}`}>Excess return: {sign(m.alpha_pct)}{m.alpha_pct}%</div>
        </div>
        <div className={s.card}>
          <div className={s.cap}>Win rate</div>
          <div className={s.big}>{m.win_rate_pct}%</div>
          <div className={s.sub}>{m.winning_trades} wins / {m.losing_trades} losses{m.total_trades < 30 ? " · small sample, interpret with caution" : ""}</div>
        </div>
        <div className={s.card}>
          <div className={s.cap}>Max drawdown</div>
          <div className={`${s.big} ${s.neg}`}>-{m.max_drawdown_pct}%</div>
          <div className={s.sub}>Profit factor: {m.profit_factor}</div>
        </div>
      </div>

      <div className={s.metrics}>
        {metrics.map(([label, val]) => (
          <div key={label} className={s.metric}>
            <div className={s.cap}>{label}</div>
            <div className={s.mval}>{val}</div>
          </div>
        ))}
      </div>

      <div className={s.tabs} role="tablist" aria-label="Backtest views">
        {(["equity", "trades"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={`${s.tab} ${tab === t ? s.tabOn : ""}`} onClick={() => setTab(t)}>
            {t === "equity" ? "Equity curve" : `Trade log (${result.trades.length})`}
          </button>
        ))}
      </div>

      {tab === "equity" ? (
        <div className={s.panel}>
          <div style={{ fontWeight: 700, marginBottom: 12, color: "var(--text-primary)" }}>
            Portfolio growth vs benchmark <span style={{ fontSize: 12, fontWeight: 500, color: "#22c55e" }}>— Strategy</span>{" "}
            <span style={{ fontSize: 12, fontWeight: 500, color: "#3b82f6" }}>-- Nifty 50</span>
          </div>
          <canvas
            ref={canvasRef}
            width={900}
            height={360}
            className={s.canvas}
            role="img"
            aria-label={`Equity curve for ${result.symbol}: strategy ${sign(m.total_return_pct)}${m.total_return_pct}% versus Nifty 50 ${sign(m.benchmark_return_pct)}${m.benchmark_return_pct}% over ${result.period}.`}
          />
        </div>
      ) : (
        <div className={s.tableWrap}>
          {result.trades.length === 0 ? (
            <div style={{ padding: 40, textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>No trades were generated for this strategy and window.</div>
          ) : (
            <table className={s.table}>
              <thead>
                <tr>{["#", "Entry date", "Entry price", "Exit date", "Exit price", "Holding", "Net return", "Exit reason"].map((h) => <th key={h} scope="col">{h}</th>)}</tr>
              </thead>
              <tbody>
                {result.trades.map((t) => (
                  <tr key={t.trade_id}>
                    <td>{t.trade_id}</td><td>{t.entry_date}</td><td>₹{t.entry_price}</td><td>{t.exit_date}</td><td>₹{t.exit_price}</td><td>{t.holding_days}d</td>
                    <td className={tone(t.net_return_pct)} style={{ fontWeight: 700 }}>{sign(t.net_return_pct)}{t.net_return_pct}% (₹{sign(t.pnl_amount)}{t.pnl_amount})</td>
                    <td>{t.exit_reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      <section className={s.honesty} aria-label="Methodology and limitations">
        <strong style={{ color: "var(--text-primary)" }}>Methodology and limitations. </strong>
        {result.disclosure}
        {result.limitations.length > 0 && <ul>{result.limitations.map((l) => <li key={l}>{l}</li>)}</ul>}
        <div className={s.badges}>
          {Object.entries(result.parameters).map(([k, v]) => <span key={k} className={s.badge}>{k}: {String(v)}</span>)}
        </div>
        <div style={{ marginTop: 10 }}><Provenance source="InvestEdge backtest engine (historical exchange candles)" asOf={result.generated_at} /></div>
      </section>
    </>
  );
}

export default function BacktestEngine() {
  useTheme();
  const strategies = useBacktestStrategies();
  const run = useRunBacktest();
  const [symbol, setSymbol] = useState("RELIANCE");
  const [strategy, setStrategy] = useState("rsi_reversion");
  const [period, setPeriod] = useState("3y");
  const [capital, setCapital] = useState("100000");
  const [fee, setFee] = useState("0.10");
  const [slip, setSlip] = useState("0.05");
  const [sl, setSl] = useState("5.0");
  const [tp, setTp] = useState("10.0");
  const [rf, setRf] = useState("6.0");

  function go(sym?: string) {
    const target = (sym ?? symbol).trim().toUpperCase();
    if (!target) return;
    run.mutate({
      symbol: target,
      period,
      strategy_name: strategy,
      initial_capital: num(capital, 100000),
      fee_pct: num(fee, 0.1),
      slippage_pct: num(slip, 0.05),
      stop_loss_pct: sl.trim() ? num(sl, 5) : null,
      take_profit_pct: tp.trim() ? num(tp, 10) : null,
      risk_free_rate_pct: num(rf, 6),
      execution_mode: "next_open",
      holding_days: 15,
    });
  }

  const list = strategies.data?.strategies ?? [];
  const chosen = list.find((x) => x.id === strategy);

  return (
    <div className={s.page}>
      <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--text-primary)", marginBottom: 6 }}>Strategy backtester</h1>
      <p style={{ fontSize: 13, color: "var(--text-secondary)", marginBottom: 24 }}>
        Historical simulation with entry at the next session's open and flat fee/slippage assumptions. Past results do not indicate future returns.
      </p>

      <form className={s.panel} data-onboarding="backtester" onSubmit={(e) => { e.preventDefault(); go(); }}>
        <div className={s.row4}>
          <div>
            <label htmlFor="bt-symbol" className={s.label}>Stock symbol</label>
            <input id="bt-symbol" className={s.input} value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} placeholder="e.g. RELIANCE" />
          </div>
          <div>
            <label htmlFor="bt-strategy" className={s.label}>Strategy</label>
            <select id="bt-strategy" className={s.input} value={strategy} onChange={(e) => setStrategy(e.target.value)} disabled={!list.length}>
              {list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="bt-period" className={s.label}>Historical window</label>
            <select id="bt-period" className={s.input} value={period} onChange={(e) => setPeriod(e.target.value)}>
              {["1y", "3y", "5y", "10y"].map((p) => <option key={p} value={p}>{p.replace("y", " year")}{p === "1y" ? "" : "s"}</option>)}
            </select>
          </div>
          <Field id="bt-capital" label="Initial capital (₹)" value={capital} set={setCapital} small={false} />
        </div>
        {strategies.isError && <ErrorState message="Could not load the strategy list." onRetry={() => void strategies.refetch()} />}
        {chosen && <p style={{ fontSize: 12, color: "var(--text-secondary)", margin: "0 0 12px" }}>{chosen.description}</p>}

        <div className={s.row5}>
          <Field id="bt-fee" label="Fee % per side" value={fee} set={setFee} />
          <Field id="bt-slip" label="Slippage % per side" value={slip} set={setSlip} />
          <Field id="bt-sl" label="Stop-loss %" value={sl} set={setSl} />
          <Field id="bt-tp" label="Take-profit %" value={tp} set={setTp} />
          <Field id="bt-rf" label="Risk-free rate % (annual)" value={rf} set={setRf} />
        </div>

        <div className={s.actions}>
          <div className={s.chips}>
            <span>Quick symbols:</span>
            {POPULAR_SYMBOLS.map((p) => (
              <button type="button" key={p} className={s.chip} onClick={() => { setSymbol(p); go(p); }}>{p}</button>
            ))}
          </div>
          <button type="submit" className={s.run} disabled={!symbol.trim() || !list.length || run.isPending}>
            {run.isPending ? "Simulating…" : "Run backtest"}
          </button>
        </div>
      </form>

      {run.isPending && <Loading label="Running simulation" />}
      {run.isError && <ErrorState message={run.error.message} onRetry={() => go()} />}
      {run.data && !run.isPending && <Results result={run.data} />}
    </div>
  );
}
