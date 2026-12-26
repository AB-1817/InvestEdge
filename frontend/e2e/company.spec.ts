import { expect, setup, test } from "./fixtures";
import { candles, explanation, fundamentals, headlines, patterns } from "./company-data";

const matches = { query: "tata cons", results: [{ symbol: "TCS", name: "Tata Consultancy Services Limited" }, { symbol: "TATACONSUM", name: "Tata Consumer Products Limited" }], source: "stub", as_of: "2026-01-01T00:00:00Z" };
const base = {
  "/api/symbols/search": matches,
  "/api/patterns": patterns,
  "/api/opportunity": fundamentals,
  "/api/news": headlines,
};

test("searching by name opens the company page, and one failed source leaves the rest standing", async ({ page }) => {
  await setup(page, { ...base, "/api/opportunity": { status: "unavailable", as_of: "2026-01-01T00:00:00Z", source: "stub" } });
  await page.goto("/company");
  const box = page.getByRole("combobox", { name: "Company name or NSE symbol" });
  await box.fill("tata cons");
  await expect(page.getByRole("option").first()).toContainText("Tata Consultancy");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/company\/TCS$/);
  await expect(page.getByRole("heading", { level: 1, name: "TCS" })).toBeVisible();
  await expect(page.getByRole("img", { name: /TCS daily prices/ })).toBeVisible();
  await expect(page.getByText("RSI (14)")).toBeVisible();
  await expect(page.getByText(/unavailable/i).first()).toBeVisible();
});

test("the company page shows a saved position and asks for AI commentary only on request", async ({ page }) => {
  let asked = 0;
  await setup(page, { ...base, "/api/me/portfolio": { holdings: [{ symbol: "TCS.NS", qty: 10, avg_cost: 3000 }], updated_at: "2026-01-01T00:00:00Z" } });
  await page.route("**/api/orchestrate/explain/TCS", (r) => { asked += 1; return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(explanation) }); });
  await page.goto("/company/tcs");
  await expect(page).toHaveURL(/\/company\/TCS$/);
  await expect(page.getByRole("heading", { name: "You hold 10 shares" })).toBeVisible();
  const last = candles[candles.length - 1]!.close;
  await expect(page.getByText(`₹${(last * 10).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`)).toBeVisible();
  expect(asked).toBe(0);
  await page.getByRole("button", { name: "Explain these readings" }).click();
  await expect(page.getByText("Stub commentary.")).toBeVisible();
});

test("old stock and chart links lead to companies, and a bad symbol does too", async ({ page }) => {
  await setup(page);
  for (const old of ["/stocks", "/chart", "/company/not%20a%20symbol"]) {
    await page.goto(old);
    await expect(page).toHaveURL(/\/company$/);
  }
});

test("Ctrl+K jumps to a company or a page", async ({ page, isMobile }) => {
  test.skip(!!isMobile, "keyboard shortcut");
  await setup(page, base);
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Search companies, funds and pages" })).toBeVisible();
  await page.keyboard.press("Control+k");
  const box = page.getByRole("combobox", { name: "Search companies, funds and pages" });
  await box.fill("track rec");
  await box.press("Enter");
  await expect(page).toHaveURL(/\/track-record$/);
  await page.keyboard.press("Control+k");
  await box.fill("TCS");
  await box.press("Enter"); // before the list has caught up with the typing
  await expect(page).toHaveURL(/\/company\/TCS$/);
});
