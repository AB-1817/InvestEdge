import { expect, setup, test } from "./fixtures";

const stamp = { source: "test-fixture", as_of: "2026-12-26T06:00:00Z" };
const q = (end: string, revenue: number, profit: number | null) => ({ end, revenue, profit });
const results = {
  symbol: "TCS", currency: "INR", unit: "crore", ...stamp,
  quarters: [q("2026-09", 330_000, 60), q("2026-06", 310_000, -20), q("2026-03", 300_000, 50), q("2025-12", 290_000, 40), q("2025-09", 300_000, null)],
  years: [{ ...q("2026-03", 1200, 120), net_worth: 500, borrowings: 80 }, { ...q("2025-03", 1000, 90), net_worth: 400, borrowings: 90 }],
};
const setupScore = {
  symbol: "TCS", setup_score: 50, base_score: 50, verdict: "Neutral", signals: [], ai_analysis: null, ...stamp,
  metrics: { ret_10d: 1.2, vol_ratio: 1, news_sentiment: "neutral" },
  analyst: { recommendation: "strong_buy", counts: { strong_buy: 5, buy: 33, hold: 2, sell: 0, strong_sell: 0 }, num_analysts: 40, target_mean: 973, target_low: 830, target_high: 1270, price: 860, upside_pct: 13.1, collected_by: "Yahoo Finance" },
  event_study: { event_history: [{ earnings_date: "2026-10-10", reaction_pct: -2.5 }, { earnings_date: "2026-07-10", reaction_pct: 3 }] },
};
const pick = async (page: import("@playwright/test").Page) => {
  await page.goto("/earnings");
  await page.getByRole("combobox").first().fill("TCS");
  await page.keyboard.press("Enter");
};

test("charts reported results by quarter and by year", async ({ page }) => {
  await setup(page, { "/api/earnings/results/TCS": results, "/api/earnings/predict/TCS": setupScore });
  await pick(page);
  await expect(page.getByRole("img", { name: /Revenue: 3.00 in Jul–Sep 2025.*3.30 in Jul–Sep 2026. In ₹ lakh crore/ })).toBeVisible();
  await expect(page.getByText("10% higher than in the same quarter a year earlier")).toBeVisible();
  await expect(page.getByRole("img", { name: /Net profit: no figure in Jul–Sep 2025.*−20.0 in Apr–Jun 2026/ })).toBeVisible();
  await expect(page.getByRole("img", { name: /3.0% in 10 Jul 2026, −2.5% in 10 Oct 2026/ })).toBeVisible();
  await expect(page.getByText("The price rose 1 of 2 times.")).toBeVisible();
  await expect(page.getByText("40 analysts rate TCS")).toBeVisible();
  await expect(page.getByText(/Source: Yahoo Finance.*InvestEdge doesn't rate stocks/)).toBeVisible();
  await expect(page.getByText(/from ₹830 to ₹1,270. The average is 13.1% above the price of ₹860/)).toBeVisible();
  await page.getByRole("button", { name: "Full years" }).click();
  await expect(page.getByRole("img", { name: /Net worth: 400.0 in 2025, 500.0 in 2026. Borrowings: 90.0 in 2025/ })).toBeVisible();
});

test("the setup score still shows when results are unavailable", async ({ page }) => {
  await setup(page, { "/api/earnings/predict/TCS": { ...setupScore, analyst: null } });
  await pick(page);
  await expect(page.getByRole("heading", { name: "The setup now" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Results so far" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Revenue/ })).toHaveCount(0);
  await expect(page.getByText("No analyst ratings are available for TCS")).toBeVisible();
});
