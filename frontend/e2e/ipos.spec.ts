import { expect, setup, test } from "./fixtures";

const stamp = { source: "SEBI", as_of: "2026-12-26T06:00:00Z", today: "2026-12-26" };
const cables = {
  slug: "sample-cables", company: "SAMPLE CABLES LIMITED", phase: "upcoming", stage: "rhp", filed_on: "2026-12-21", opens: "2026-12-28", closes: "2026-12-30",
  size: { mode: "both", fresh_crore: 100, sale_crore: 300, total_crore: 400 }, reading: "read", updates: 1,
};
const draft = { ...cables, slug: "later-foods", company: "Later Foods Limited", phase: "draft", stage: "draft", opens: null, closes: null, size: null, reading: "none", updates: 0 };
const detail = {
  ...cables, ...stamp,
  facts: {
    dates: { opens: "2026-12-28", closes: "2026-12-30", anchor: "2026-12-24" }, size: cables.size, face_value: 5, exchanges: ["NSE", "BSE"], registrar: "KFin Technologies",
    business: "We make conductors and cables.", objects: [{ name: "Repayment of borrowings", crore: 70 }, { name: "General corporate purposes", crore: null }],
    financials: { years: [2026, 2025, 2024], unit: "crore", rows: { revenue: [600, 500, 400], profit: [30, 20, -8] } },
    risks: ["One.", "Two.", "Three.", "Four.", "Five."], auditor: "There are no qualifications.",
  },
  read_from: { title: "x", url: "https://www.sebi.gov.in/a.pdf", stage: "rhp", filed_on: "2026-12-21" },
  filings: [{ title: "Sample Cables Limited - Corrigendum to RHP", stage: "rhp", kind: "update", url: "https://www.sebi.gov.in/b.html", short_url: null, filed_on: "2026-12-22" }],
};
const stubs = { "/api/ipos": { ipos: [draft, cables], ...stamp }, "/api/ipos/sample-cables": detail };

test("lists issues by stage and opens one", async ({ page }) => {
  await setup(page, stubs);
  await page.goto("/ipos");
  await expect(page.getByText("No main-board issue is taking bids today.")).toBeVisible();
  await expect(page.getByRole("link", { name: /Later Foods.*Draft filed/ })).toBeVisible();
  await page.getByRole("searchbox", { name: "Filter by company" }).fill("cables");
  await expect(page.getByRole("link", { name: /Later Foods/ })).toHaveCount(0);
  await page.getByRole("link", { name: /Sample Cables Limited.*Opens in 2 days.*25% to the company/ }).click();
  await expect(page).toHaveURL(/\/ipos\/sample-cables$/);
  await expect(page.getByRole("img", { name: "25% of the issue goes to the company and 75% to existing owners" })).toBeVisible();
  await expect(page.getByText(/corrected or added to this document/)).toBeVisible();
  await expect(page.getByRole("img", { name: /Profit after tax: −8.0 in 2024, 20.0 in 2025, 30.0 in 2026/ })).toBeVisible();
  await expect(page.getByText("20% higher than in 2025")).toBeVisible();
  await page.getByText("See these as a table").click();
  await expect(page.getByRole("row", { name: /Profit after tax 30.0 20.0 −8.0/ })).toBeVisible();
  await page.getByRole("button", { name: "Show all 5" }).click();
  await expect(page.getByText("Five.")).toBeVisible();
});

test("waits for a document that is still being read", async ({ page }) => {
  await setup(page, stubs);
  let calls = 0;
  await page.route("http://api.test/api/ipos/sample-cables", (r) => r.fulfill({ json: ++calls === 1 ? { ...detail, facts: null, reading: "pending" } : detail }));
  await page.goto("/ipos/sample-cables");
  await expect(page.getByText(/Reading the short prospectus/)).toBeVisible();
  await expect(page.getByText("We make conductors and cables.")).toBeVisible({ timeout: 10_000 });
});

test("an unreadable document still links to the filings", async ({ page }) => {
  await setup(page, { ...stubs, "/api/ipos/sample-cables": { ...detail, facts: null, reading: "unreadable" } });
  await page.goto("/ipos/sample-cables");
  await expect(page.getByText(/couldn't be read automatically/)).toBeVisible();
  await expect(page.getByRole("link", { name: /Corrigendum/ })).toHaveAttribute("href", "https://www.sebi.gov.in/b.html");
});
