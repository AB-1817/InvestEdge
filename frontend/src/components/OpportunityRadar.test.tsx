import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import OpportunityRadar from "./OpportunityRadar";

const body = {
  status: "ok", total: 2, hidden_fund_notices: 3, note: "n", source: "NSE corporate filings (RSS)", as_of: "2026-12-23T12:00:00+00:00",
  categories: { Buyback: 1, Dividend: 1 }, all_categories: ["Buyback", "Dividend"],
  active_companies: [{ company: "Tata Consultancy Services Limited", filings: 1 }],
  feeds: { announcements: { label: "Announcements", ok: true, count: 2 }, results: { label: "Financial results", ok: false, count: 0, error: "ConnectError" } },
  items: [
    { id: "1", company: "Tata Consultancy Services Limited", symbol: "TCS", category: "Buyback", headline: "Buyback of equity shares", published_at: "2026-12-23T12:06:56+00:00", url: "https://nsearchives.nseindia.com/a.pdf", document_type: "pdf", feed: "announcements" },
    { id: "3", company: "Mastek Limited", symbol: "MASTEK", category: "Management change", headline: "Change in Directors/KMP", published_at: "2026-12-23T12:03:23+00:00", url: "https://nsearchives.nseindia.in/corporate/xbrl/x.xml", document_type: "xbrl", feed: "announcements" },
    { id: "2", company: "Mystery Co Limited", symbol: null, category: "Dividend", headline: "Dividend declared", published_at: "2026-12-23T11:00:00+00:00", url: null, feed: "announcements" },
  ],
};

function mount(res: () => Response) {
  const fn = vi.fn().mockImplementation(() => Promise.resolve(res()));
  vi.stubGlobal("fetch", fn);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter><OpportunityRadar /></MemoryRouter>
    </QueryClientProvider>,
  );
  return fn;
}

afterEach(() => vi.restoreAllMocks());

describe("OpportunityRadar", () => {
  it("shows filings with source links, tickers only when known, and provenance", async () => {
    mount(() => new Response(JSON.stringify(body)));
    expect(await screen.findByText("TCS")).toBeInTheDocument();
    expect(screen.getAllByText(/Read the filing on NSE \(PDF\)/)).toHaveLength(1); // the item without a url has no link
    expect(screen.getByText(/XBRL file, not a document/)).toBeInTheDocument();     // raw XML links are labelled as data
    expect(screen.getByText(/Source: NSE corporate filings/)).toBeInTheDocument();
    expect(screen.getByText(/3 fund NAV and debt notices are hidden/)).toBeInTheDocument();
  });

  it("says when a feed failed, so the list is not presented as complete", async () => {
    mount(() => new Response(JSON.stringify(body)));
    expect(await screen.findByText(/1 of 2 feeds could not be read/)).toBeInTheDocument();
  });

  it("never shows scores or buy/sell wording", async () => {
    mount(() => new Response(JSON.stringify(body)));
    await screen.findByText("TCS");
    expect(document.body.textContent).not.toMatch(/\b(strong buy|sell|bullish|bearish|score)\b/i);
  });

  it("filters by category through the API", async () => {
    const fn = mount(() => new Response(JSON.stringify(body)));
    await screen.findByText("TCS");
    fireEvent.click(screen.getByRole("button", { name: /Buyback \(1\)/ }));
    await waitFor(() => expect(String(fn.mock.calls.at(-1)![0])).toContain("category=Buyback"));
  });

  it("shows 'Data unavailable' when NSE cannot be reached", async () => {
    const detail = { status: "unavailable", as_of: "2026-12-23T12:00:00Z", source: "NSE corporate filings (RSS)", reason: "no filings could be retrieved from NSE" };
    mount(() => new Response(JSON.stringify({ detail }), { status: 503 }));
    expect(await screen.findByTestId("unavailable")).toHaveTextContent("Data unavailable");
  });
});
