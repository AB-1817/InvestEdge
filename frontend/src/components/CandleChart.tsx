import { useEffect, useRef } from "react";
import type { Candle, PatternSignal } from "../queries";

export default function CandleChart({ data, symbol, signals }: { data: Candle[]; symbol: string; signals: PatternSignal[] }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!data?.length || !ref.current) return;
    const canvas = ref.current;
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.offsetWidth, H = canvas.offsetHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);

    const pad = { t: 24, r: 72, b: 40, l: 16 };
    const cW = W - pad.l - pad.r, cH = H - pad.t - pad.b;

    // Background
    ctx.fillStyle = "#0f1117"; ctx.fillRect(0, 0, W, H);

    const prices = data.flatMap(d => [d.high, d.low]).filter((p): p is number => Boolean(p));
    const minP = Math.min(...prices) * 0.998;
    const maxP = Math.max(...prices) * 1.002;
    const xS = (i: number) => pad.l + (i / (data.length - 1)) * cW;
    const yS = (p: number) => pad.t + cH - ((p - minP) / (maxP - minP)) * cH;

    // Grid lines
    for (let i = 0; i <= 5; i++) {
      const y = pad.t + (i / 5) * cH;
      ctx.strokeStyle = "rgba(255,255,255,0.05)"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
      const price = maxP - (i / 5) * (maxP - minP);
      ctx.fillStyle = "#4b5563"; ctx.font = "10px 'Inter', sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(`₹${price >= 1000 ? price.toFixed(0) : price.toFixed(1)}`, W - pad.r + 8, y + 4);
    }

    // Vertical grid
    const step = Math.floor(data.length / 6);
    data.forEach((d, i) => {
      if (i % step === 0) {
        const x = xS(i);
        ctx.strokeStyle = "rgba(255,255,255,0.04)"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t + cH); ctx.stroke();
        if (d.time) {
          ctx.fillStyle = "#4b5563"; ctx.font = "10px 'Inter', sans-serif";
          ctx.textAlign = "center";
          ctx.fillText(d.time.slice(5), x, H - 10);
        }
      }
    });

    // EMA lines
    const drawLine = (pts: [number, number][], color: string, dash: number[] = []) => {
      if (pts.length < 2) return;
      ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.setLineDash(dash);
      ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]);
      pts.slice(1).forEach(p => ctx.lineTo(p[0], p[1]));
      ctx.stroke(); ctx.setLineDash([]);
    };
    drawLine(data.flatMap((d, i): [number, number][] => (d.ema20 ? [[xS(i), yS(d.ema20)]] : [])), "#3b82f6");
    drawLine(data.flatMap((d, i): [number, number][] => (d.ema50 ? [[xS(i), yS(d.ema50)]] : [])), "#f97316");

    // Candles
    const cw = Math.max(2, Math.floor(cW / data.length) - 1);
    data.forEach((d, i) => {
      if (!d.open || !d.close || !d.high || !d.low) return;
      const x = xS(i);
      const up = d.close >= d.open;
      const col = up ? "#22c55e" : "#ef4444";
      ctx.strokeStyle = col; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, yS(d.high)); ctx.lineTo(x, yS(d.low)); ctx.stroke();
      const bT = yS(Math.max(d.open, d.close));
      const bH = Math.max(1, yS(Math.min(d.open, d.close)) - bT);
      ctx.fillStyle = up ? "#22c55e" : "#ef4444";
      ctx.fillRect(x - cw / 2, bT, cw, bH);
    });

    // Last price line
    const last = data[data.length - 1];
    if (last?.close) {
      const y = yS(last.close);
      ctx.strokeStyle = "rgba(234,179,8,0.6)"; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#eab308"; ctx.font = "bold 10px 'Inter', sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(`₹${last.close >= 1000 ? last.close.toFixed(0) : last.close.toFixed(1)}`, W - pad.r + 8, y + 4);
    }
  }, [data, symbol]);

  const bull = signals.filter(s => s.direction === "bullish").length;
  const bear = signals.filter(s => s.direction === "bearish").length;

  return (
    <div style={{ borderRadius: 12, overflow: "hidden", border: "1px solid #1f2937", background: "#0f1117" }}>
      {/* Chart legend */}
      <div style={{ padding: "10px 16px", display: "flex", alignItems: "center", gap: 20, borderBottom: "1px solid #1f2937" }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: "#f9fafb", fontFamily: "Inter, sans-serif" }}>{symbol}</span>
        <span style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: "#3b82f6", fontFamily: "Inter, sans-serif" }}>
          <span style={{ width: 16, height: 2, background: "#3b82f6", display: "inline-block", borderRadius: 1 }} /> EMA 20
        </span>
        <span style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 11, color: "#f97316", fontFamily: "Inter, sans-serif" }}>
          <span style={{ width: 16, height: 2, background: "#f97316", display: "inline-block", borderRadius: 1 }} /> EMA 50
        </span>
        <span style={{ marginLeft: "auto", fontSize: 11, color: "#6b7280", fontFamily: "Inter, sans-serif", display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ color: "#22c55e", display: "inline-flex", alignItems: "center", gap: 3 }}>
            <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><polyline points="18 15 12 9 6 15"/></svg>
            {bull} bullish
          </span>
          <span style={{ margin: "0 4px", color: "#374151" }}>·</span>
          <span style={{ color: "#ef4444", display: "inline-flex", alignItems: "center", gap: 3 }}>
            <svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><polyline points="6 9 12 15 18 9"/></svg>
            {bear} bearish
          </span>
        </span>
      </div>
      <canvas ref={ref} role="img" aria-label={`${symbol} candlestick chart with 20 and 50 day moving averages: ${bull} bullish and ${bear} bearish signals detected`} style={{ width: "100%", height: 320, display: "block" }} />
      {/* Signal pills */}
      {signals.length > 0 && (
        <div style={{ padding: "10px 14px", display: "flex", flexWrap: "wrap", gap: 6, borderTop: "1px solid #1f2937" }}>
          {signals.map((s, i) => (
            <span key={i} style={{
              fontSize: 10, padding: "3px 9px", borderRadius: 4,
              fontFamily: "Inter, sans-serif", fontWeight: 500,
              background: s.direction === "bullish" ? "rgba(34,197,94,0.12)" : s.direction === "bearish" ? "rgba(239,68,68,0.12)" : "rgba(107,114,128,0.12)",
              color: s.direction === "bullish" ? "#22c55e" : s.direction === "bearish" ? "#ef4444" : "#9ca3af",
              border: `1px solid ${s.direction === "bullish" ? "rgba(34,197,94,0.25)" : s.direction === "bearish" ? "rgba(239,68,68,0.25)" : "rgba(107,114,128,0.2)"}`,
            }}>{s.type}</span>
          ))}
        </div>
      )}
    </div>
  );
}
