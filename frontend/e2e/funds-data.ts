const stamp = { source: "AMFI", as_of: "2026-12-24" };
const fund = (code: number, name: string, returns: Record<string, number>, plan = "direct") => ({
  code, name, house: `${name.split(" ")[0]} Mutual Fund`, plan, option: "growth", option_label: "Growth", category: "Flexi cap", group: "Equity", nav: 100.5, nav_date: "2026-12-24", returns,
});
const names = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa", "Lambda", "Mu"];
export const ranked = names.map((n, i) => ({ ...fund(101 + i, `${n} Flexi Cap Fund`, { "1y": 5 + i, "3y": 14 - i * 0.5, "5y": 20 - i }), rank: i + 1 }));
const direct = ranked[2]!, regular = fund(203, "Gamma Flexi Cap Fund", { "5y": 17.1 }, "regular");
const category = { group: "Equity", name: "Flexi cap", rankable: true, funds: 14 };

export const stubs = {
  "/api/funds/categories": { categories: [category, { group: "Other", name: "Index funds", rankable: false, funds: 300 }], schemes: 9000, ...stamp },
  "/api/funds/search": { query: "gam", results: [direct], ...stamp },
  "/api/funds/rankings": { status: "ok", category, plan: "direct", period: "5y", funds: ranked, without_history: 2, ...stamp },
  "/api/funds/103": {
    ...direct, isin: "INF1", rankable: true, change_pct: -0.42, standing: { "5y": { rank: 3, of: 12, median: 14.5 } },
    plan_gap: { period: "5y", direct_code: 103, regular_code: 203, direct_pct: 18, regular_pct: 17.1, gap: 0.9 }, variants: [direct, regular], ...stamp,
  },
  "/api/funds/103/history": {
    code: 103, range: "3y", from: "2023-12-22", to: "2026-12-24", first: "2015-01-01", payouts_excluded: false,
    series: [{ time: "2023-12-22", nav: 80 }, { time: "2025-03-04", nav: 70 }, { time: "2026-12-24", nav: 100.5 }],
    worst_fall: { pct: -12.5, from: "2023-12-22", to: "2025-03-04", recovered: null }, volatility_pct: 13.2,
    rolling: { years: 3, periods: 2000, worst: -1.2, middle: 13, best: 27.5, loss_share: 0.4 },
    sip: [{ years: 1, monthly: 10000, invested: 120000, value: 124000, yearly_pct: 6.3 }], source: "mfapi.in", as_of: "2026-12-24",
  },
  "/api/me/funds": {
    status: "ok", no_nav: [{ code: 999, units: 5, avg_nav: 10 }],
    funds: [{ ...direct, units: 100, avg_nav: 80, value: 10050, invested: 8000, gain: 2050, gain_pct: 25.63, day_change: -42, weight_pct: 100, standing: { period: "5y", rank: 3, of: 12, median: 14.5 }, plan_gap: null }],
    summary: { value: 10050, invested: 8000, gain: 2050, gain_pct: 25.63, day_change: -42, count: 2 },
    mix: { group: [{ name: "Equity", pct: 100 }], category: [{ name: "Flexi cap", pct: 100 }], house: [{ name: "Gamma Mutual Fund", pct: 100 }] }, ...stamp,
  },
};
