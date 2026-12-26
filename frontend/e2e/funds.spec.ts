import { expect, setup, test } from "./fixtures";
import { stubs } from "./funds-data";

test("ranks a category and opens a fund from it", async ({ page }) => {
  await setup(page, stubs);
  await page.goto("/funds");
  const table = page.getByRole("table", { name: /Flexi cap funds, direct plans/ });
  await expect(table.getByRole("row")).toHaveCount(11);
  await page.getByRole("button", { name: "Show all 12" }).click();
  await expect(table.getByRole("row")).toHaveCount(13);
  await expect(page.getByText(/2 funds are not placed/)).toBeVisible();
  await table.getByRole("link", { name: "Gamma Flexi Cap Fund" }).click();
  await expect(page).toHaveURL(/\/funds\/103$/);
  await expect(page.getByRole("heading", { name: "3rd of 12 flexi cap funds by 5-year return" })).toBeVisible();
  await expect(page.getByText(/difference was 0.90 points a year/)).toBeVisible();
  await expect(page.getByText(/You hold 100 units/)).toBeVisible();
});

test("a fund page still works when NAV history is down", async ({ page }) => {
  await setup(page, { ...stubs, "/api/funds/103/history": { status: "unavailable", source: "mfapi.in", as_of: "2026-12-24T00:00:00Z" } });
  await page.goto("/funds/103");
  await expect(page.getByText("Data unavailable: NAV history")).toBeVisible();
  await expect(page.getByRole("heading", { name: /3rd of 12/ })).toBeVisible();
});

test("adding a fund keeps the ones already saved", async ({ page }) => {
  const other = { ...stubs["/api/funds/103"], code: 104, name: "Delta Flexi Cap Fund", variants: [{ ...stubs["/api/funds/103"].variants[0], code: 104 }, { ...stubs["/api/funds/103"].variants[1], code: 204 }] };
  await setup(page, { ...stubs, "/api/funds/104": other, "/api/funds/204": { ...other, code: 204 }, "/api/funds/search": { results: [{ ...other }] } });
  let sent: { code: number; units: number; avg_nav: number }[] = [];
  await page.route("http://api.test/api/me/funds", (r) => {
    if (r.request().method() !== "PUT") return r.fallback();
    sent = (r.request().postDataJSON() as { funds: typeof sent }).funds;
    return r.fulfill({ json: { funds: sent } });
  });
  await page.goto("/funds");
  await page.getByRole("button", { name: "Add a fund" }).click();
  const dialog = page.getByRole("dialog", { name: "Add a fund you hold" });
  await dialog.getByRole("combobox", { name: "Fund name" }).fill("delta");
  await dialog.getByRole("option", { name: /Delta/ }).click();
  await dialog.getByLabel(/Plan and option/).selectOption({ label: "Regular, Growth" });
  await dialog.getByLabel("Units").fill("12.5");
  await dialog.getByLabel(/amount invested/).fill("0");
  await dialog.getByRole("button", { name: "Save fund" }).click();
  await expect(dialog.getByRole("alert")).toContainText("above zero");
  await dialog.getByLabel(/amount invested/).fill("₹1,250");
  await dialog.getByRole("button", { name: "Save fund" }).click();
  await expect(dialog).toHaveCount(0);
  expect(sent).toEqual([{ code: 103, units: 100, avg_nav: 80 }, { code: 999, units: 5, avg_nav: 10 }, { code: 204, units: 12.5, avg_nav: 100 }]);
});

test("the search palette finds funds", async ({ page }) => {
  await setup(page, stubs);
  await page.goto("/funds");
  await expect(page.getByRole("heading", { name: "Mutual funds" })).toBeVisible();
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Search companies, funds and pages" }).fill("gamma");
  await page.getByRole("option", { name: /Gamma Flexi Cap Fund/ }).click();
  await expect(page).toHaveURL(/\/funds\/103$/);
});
