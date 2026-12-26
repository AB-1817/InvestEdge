import { expect, setup, test } from "./fixtures";
import { stubs } from "./portfolio-data";

test("shows value, the period against the index, and names what was left out", async ({ page }) => {
  await setup(page, stubs);
  await page.goto("/portfolio");
  await expect(page.getByText("₹3,91,100.00")).toBeVisible();
  await expect(page.getByText(/No price is available for NEWCO/)).toBeVisible();
  await expect(page.getByRole("img", { name: /Your current holdings changed \+12\.06%.*Nifty 50 \+6\.61%/ })).toBeVisible();
  await expect(page.getByText(/not your actual return/)).toBeVisible();
  await expect(page.getByText("INFY, 43.9%")).toBeVisible();
  // Only the content area scrolls; a second, outer scrollbar means something escaped it.
  expect(await page.evaluate(() => document.documentElement.scrollHeight - document.documentElement.clientHeight)).toBeLessThanOrEqual(1);
});

test("the table still works when history and sectors are down", async ({ page }) => {
  await setup(page, { ...stubs, "/api/me/portfolio/performance": { status: "unavailable", source: "stub", as_of: "2026-01-01T00:00:00Z" } });
  await page.goto("/portfolio");
  await expect(page.getByText("Data unavailable: portfolio history")).toBeVisible();
  await page.getByRole("button", { name: "Profit or loss" }).click();
  await expect(page.getByRole("rowheader").first()).toContainText("INFY");
});

test("one holding can be edited or removed without retyping the rest", async ({ page }) => {
  await setup(page, stubs);
  const sent: { symbol: string; qty: number }[][] = [];
  await page.route("http://api.test/api/me/portfolio", (r) => {
    if (r.request().method() !== "PUT") return r.fallback();
    sent.push((r.request().postDataJSON() as { holdings: { symbol: string; qty: number }[] }).holdings);
    return r.fulfill({ json: { holdings: [] } });
  });
  await page.goto("/portfolio");
  await page.getByRole("button", { name: "Edit TCS" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit TCS" });
  await dialog.getByLabel("Quantity").fill("2.5");
  await dialog.getByRole("button", { name: "Save holding" }).click();
  await expect(dialog.getByRole("alert")).toContainText("whole number");
  await dialog.getByLabel("Quantity").fill("25");
  await dialog.getByRole("button", { name: "Save holding" }).click();
  await expect(dialog).toHaveCount(0);
  expect(sent[0]!.map((h) => [h.symbol, h.qty])).toEqual([["RELIANCE", 50], ["TCS", 25], ["INFY", 100], ["NEWCO", 10]]);

  await page.getByRole("button", { name: "Remove INFY" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(sent).toHaveLength(1);
  await page.getByRole("button", { name: "Remove INFY" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect.poll(() => sent[1]?.map((h) => h.symbol)).toEqual(["RELIANCE", "TCS", "NEWCO"]);
});
