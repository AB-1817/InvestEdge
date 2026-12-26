import { expect, setup, test } from "./fixtures";

test.describe("shell", () => {
  test.beforeEach(async ({ page }) => setup(page));

  test("dashboard says data is unavailable instead of inventing numbers", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText(/data unavailable/i).first()).toBeVisible();
    await expect(page.locator("body")).not.toContainText("NaN");
  });

  test("skip link and main landmark exist", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("main, [role=main]").first()).toBeVisible();
    await expect(page.getByRole("link", { name: /skip to/i })).toHaveCount(1);
  });

  test("unknown routes redirect home", async ({ page }) => {
    await page.goto("/does-not-exist");
    await expect(page).toHaveURL(/\/$/);
  });

  test("navigates to the backtester and shows its strategies", async ({ page }) => {
    await page.route("http://api.test/api/backtest/strategies", (r) =>
      r.fulfill({ json: { strategies: [{ id: "rsi_reversion", name: "RSI Mean Reversion", description: "d" }] } }),
    );
    await page.goto("/backtest");
    await expect(page.getByRole("heading", { name: /backtester/i })).toBeVisible();
    await expect(page.getByLabel("Strategy")).toContainText("RSI Mean Reversion");
  });

  test("opportunity radar lists filings with a link to the source and no recommendations", async ({ page }) => {
    await page.route("http://api.test/api/radar/filings*", (r) =>
      r.fulfill({
        json: {
          status: "ok", total: 1, hidden_fund_notices: 0, note: "n", source: "NSE corporate filings (RSS)", as_of: "2026-12-23T12:00:00+00:00",
          categories: { Buyback: 1 }, all_categories: ["Buyback"], active_companies: [{ company: "Tata Consultancy Services Limited", filings: 1 }],
          feeds: { announcements: { label: "Announcements", ok: true, count: 1 } },
          items: [{ id: "1", company: "Tata Consultancy Services Limited", symbol: "TCS", category: "Buyback", headline: "Buyback of equity shares",
                    published_at: "2026-12-23T12:06:56+00:00", url: "https://nsearchives.nseindia.com/a.pdf", document_type: "pdf", feed: "announcements" }],
        },
      }),
    );
    await page.goto("/radar");
    await expect(page.getByRole("heading", { name: "Opportunity Radar" })).toBeVisible();
    await expect(page.getByRole("link", { name: /Read the filing on NSE/ })).toHaveAttribute("href", /nseindia\.com/);
    await expect(page.locator("body")).not.toContainText(/strong buy|bullish|bearish/i);
  });

  test("portfolio starts with an empty input", async ({ page }) => {
    await page.goto("/portfolio");
    await expect(page.getByRole("textbox").first()).toHaveValue("");
  });
});

test("a saved portfolio opens with each holding's headlines and filings", async ({ page }) => {
  const recent = new Date(Date.now() - 30 * 60_000).toISOString();
  await setup(page, {
    // "hold" is a signal this version doesn't know: the page must survive a backend of a different age.
    "/api/me/portfolio": { holdings: [{ symbol: "TCS", qty: 5, avg_cost: 3800, updated_at: recent }], last_seen_at: recent },
    "/api/portfolio": {
      holdings: [{ symbol: "TCS", qty: 5, avg_cost: 3800, current_price: 4000, pnl: 1000, pnl_pct: 5.26, weight_pct: 100, signal: "hold" }],
      summary: { total_invested: 19000, total_current: 20000, total_pnl: 1000, total_pnl_pct: 5.26, count: 1 },
      source: "stub-provider", as_of: recent,
    },
    "/api/me/portfolio/updates": {
      holdings: [{
        symbol: "TCS",
        news: [{ title: "TCS signs a cloud deal", link: "https://example.test/tcs", publisher: "ET Markets", time: recent, new: true }],
        filings: [{ headline: "Board meeting intimation", category: "Board meeting", url: "https://nsearchives.nseindia.com/x.pdf", published_at: recent, new: false }],
      }],
      news_source: "Headlines from ET Markets", filings: { status: "ok", source: "NSE corporate filings RSS", as_of: recent },
      last_seen_at: recent, as_of: recent,
    },
  });
  const doctorCalls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/api/portfolio/doctor")) doctorCalls.push(r.url()); });
  await page.goto("/portfolio");
  await expect(page.getByText("Your saved portfolio · 1 holding")).toBeVisible();
  await expect(page.getByText("1 new since your last visit")).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "TCS signs a cloud deal" })).toHaveAttribute("href", "https://example.test/tcs");
  await expect(page.getByRole("link", { name: "Board meeting intimation" })).toHaveAttribute("href", /nseindia\.com/);
  await expect(page.getByRole("button", { name: "Get AI commentary" })).toBeVisible();
  expect(doctorCalls).toHaveLength(0);   // holdings reach the AI provider only on request
  await page.getByRole("button", { name: "Edit holdings" }).click();
  await expect(page.getByRole("textbox")).toHaveValue("TCS 5 3800");
});

test("signed-out visitors see the landing page, then the sign-in form, not the app", async ({ page }) => {
  await page.route("http://supabase.test/**", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "{}" }));
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /sources showing/i })).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/₹\s?\d/);
  await page.getByRole("link", { name: "Create an account" }).first().click();
  await expect(page).toHaveURL(/\/signup$/);
  await expect(page.getByRole("button", { name: /create account|sign up/i }).first()).toBeVisible();
  await page.goto("/company/TCS");
  await expect(page.getByRole("button", { name: /sign in|log in|continue/i }).first()).toBeVisible();
});

test("top navigation opens a group and reaches a tool", async ({ page, isMobile }) => {
  test.skip(!!isMobile, "desktop navigation");
  await setup(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Research" }).click();
  await page.getByRole("link", { name: /Opportunity Radar/ }).first().click();
  await expect(page).toHaveURL(/\/radar$/);
  await expect(page.getByRole("button", { name: "Research" })).toHaveAttribute("aria-expanded", "false");
});

test("mobile menu lists every section", async ({ page, isMobile }) => {
  test.skip(!isMobile, "mobile project only");
  await setup(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("navigation", { name: "All sections" }).getByRole("link", { name: "Track record" }).click();
  await expect(page).toHaveURL(/\/track-record$/);
});

test("no horizontal overflow on small screens", async ({ page, isMobile }) => {
  test.skip(!isMobile, "mobile project only");
  await setup(page);
  await page.goto("/");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test("legal pages are readable without signing in", async ({ page }) => {
  await page.goto("/privacy");
  await expect(page.getByRole("heading", { name: /privacy notice/i })).toBeVisible();
  await page.goto("/ai-disclosure");
  await expect(page.getByRole("heading", { name: /ai use disclosure/i })).toBeVisible();
});

test.describe("landing Nifty 50 card", () => {
  const stubSupabase = (page: import("@playwright/test").Page) =>
    page.route("http://supabase.test/**", (r) => r.fulfill({ status: 200, contentType: "application/json", body: "{}" }));

  test("shows the provider's closes with source and time", async ({ page }) => {
    await stubSupabase(page);
    const points = Array.from({ length: 22 }, (_, i) => ({ date: `2026-12-${String(i + 1).padStart(2, "0")}`, close: 1000 + i * 3 }));
    await page.route("http://api.test/api/market/nifty-history*", (r) =>
      r.fulfill({ json: { symbol: "NIFTY 50", range: "1mo", points, last_close: 1063, day_change_pct: 0.28, range_change_pct: 6.3, source: "stub-provider", as_of: "2026-12-22T10:00:00Z" } }),
    );
    await page.goto("/");
    await expect(page.getByText("1,063.00")).toBeVisible();
    await expect(page.getByText(/source: stub-provider · close of 22 Dec 2026/)).toBeVisible();
    await expect(page.getByRole("img", { name: /Nifty 50 daily closes/ })).toBeVisible();
  });

  test("says data is unavailable instead of drawing a chart", async ({ page }) => {
    await stubSupabase(page);
    await page.route("http://api.test/api/market/nifty-history*", (r) =>
      r.fulfill({ json: { status: "unavailable", source: "market-data providers", as_of: "2026-12-22T10:00:00Z", range: "1mo", points: [] } }),
    );
    await page.goto("/");
    await expect(page.getByText("Data unavailable", { exact: true })).toBeVisible();
    await expect(page.getByRole("img", { name: /Nifty 50 daily closes/ })).toHaveCount(0);
  });
});
