/** Made-up prices for tests only. */
const stamp = { source: "stub", as_of: "2026-01-01T10:00:00Z" };
const start = Date.UTC(2025, 5, 2);
export const candles = Array.from({ length: 128 }, (_, i) => {
  const mid = 3000 + i * 3 + Math.sin(i / 6) * 90;
  const open = Math.round(mid - Math.cos(i * 1.7) * 18), close = Math.round(mid + Math.cos(i * 1.7) * 18);
  return { time: new Date(start + i * 86_400_000).toISOString().slice(0, 10), open, close, high: Math.max(open, close) + 14, low: Math.min(open, close) - 16, volume: 1_500_000 + Math.round(Math.abs(Math.sin(i)) * 900_000), ema20: mid - 12, ema50: mid - 60, ema200: i > 40 ? mid - 190 : null };
});
const last = candles[candles.length - 1]!;
export const patterns = {
  ...stamp, display: "TCS", name: "Tata Consultancy Services Limited",
  price: { current: last.close, change_pct: 1.24, ema20: last.ema20, ema50: last.ema50, ema200: last.ema200, rsi: 58.3, atr: 41.2, "52w_high": 3600, "52w_low": 2850 },
  signals: [{ type: "MACD crossover", direction: "bullish", detail: "MACD line crossed above its signal line." }],
  chart_data: candles,
};
export const fundamentals = {
  ...stamp, display: "TCS", name: "Tata Consultancy Services Limited", sector: "Technology", current_price: last.close, market_cap: "₹12.4L Cr",
  analyst: { target_mean: 3700, upside_pct: 7.5, num_analysts: 38, collected_by: "Yahoo Finance" },
  fundamentals: { pe: 27.4, roe: "46.2%", revenue_growth: "5.1%", debt_equity: null, dividend_yield: "1.7%" },
  signals: [{ category: "Profitability", headline: "Return on equity is 46.2%", detail: "Above the 20% level this check looks for.", sentiment: "positive" }],
};
export const headlines = { ...stamp, articles: [{ title: "Stub headline naming TCS", publisher: "Stub Wire", link: "https://example.com/a", time: "2026-01-01T08:00:00Z" }] };
export const explanation = { ...stamp, net_signal: "Mixed readings", synthesis: "Stub commentary.", agreement: { agents_agreeing: 2, of: 4 }, agent_contributions: { chart_agent: { highlight: "RSI 58.3" } } };
