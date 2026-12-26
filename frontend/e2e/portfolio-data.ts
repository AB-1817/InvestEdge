/** Made-up holdings and prices for tests only. */
const as_of = "2026-01-01T10:00:00Z", source = "stub";
export const holdings = [{ symbol: "RELIANCE", qty: 50, avg_cost: 2800 }, { symbol: "TCS", qty: 20, avg_cost: 3800 }, { symbol: "INFY", qty: 100, avg_cost: 1420 }, { symbol: "NEWCO", qty: 10, avg_cost: 500 }];
export const portfolio = {
  source, as_of,
  holdings: [
    { ...holdings[0], current_price: 2950, pnl: 7500, pnl_pct: 5.36, weight_pct: 37.7, signal: "neutral" },
    { ...holdings[1], current_price: 3600, pnl: -4000, pnl_pct: -5.26, weight_pct: 18.4, signal: "below_trend" },
    { ...holdings[2], current_price: 1716, pnl: 29600, pnl_pct: 20.85, weight_pct: 43.9, signal: "overbought" },
    { ...holdings[3], current_price: null, pnl: null, pnl_pct: null, signal: null },
  ],
  summary: { total_invested: 358000, total_current: 391100, total_pnl: 33100, total_pnl_pct: 9.25, count: 4, priced_count: 3, unpriced: ["NEWCO"] },
};
const series = Array.from({ length: 126 }, (_, i) => ({
  time: new Date(Date.UTC(2025, 7, 1) + i * 86_400_000).toISOString().slice(0, 10),
  portfolio: 100 + i * 0.09 + Math.sin(i / 9) * 3, benchmark: 100 + i * 0.045 + Math.sin(i / 14) * 2,
}));
export const performance = {
  status: "ok", range: "6mo", basis: "Your current holdings over this period", source, as_of, no_price: ["NEWCO"],
  day: { session: "2026-01-01", change: 2140.5, change_pct: 0.55, holdings: [], left_out: [] },
  period: {
    from: series[0]!.time, to: series[125]!.time, change: 42100, change_pct: 12.06, benchmark_change_pct: 6.61, left_out: ["NEWCO"], series, volatility_pct: 16.4,
    worst_fall: { pct: -5.2, from: "2025-08-15", to: "2025-09-12" },
    holdings: [{ symbol: "INFY", change: 31000, change_pct: 22.05 }, { symbol: "RELIANCE", change: 15100, change_pct: 11.4 }, { symbol: "TCS", change: -4000, change_pct: -5.26 }],
  },
  concentration: { largest: { symbol: "INFY", pct: 43.9 }, top3_pct: 100, count: 3 },
};
export const sectors = { status: "ok", sectors: { RELIANCE: "Energy", TCS: "Technology", INFY: "Technology" }, unknown: ["NEWCO"], source, as_of };
export const updates = {
  holdings: [{ symbol: "TCS", news: [{ title: "Stub headline about TCS", link: "https://example.com", publisher: "Stub Wire", time: as_of, new: true }], filings: [{ headline: "Board meeting", category: "Board meeting", url: null, published_at: as_of, new: false }] }],
  news_source: "Stub Wire", filings: { status: "ok", source: "stub filings", as_of }, last_seen_at: as_of, as_of,
};
export const stubs = {
  "/api/me/portfolio": { holdings, last_seen_at: as_of }, "/api/portfolio": portfolio, "/api/me/portfolio/performance": performance,
  "/api/me/portfolio/sectors": sectors, "/api/me/portfolio/updates": updates,
};
