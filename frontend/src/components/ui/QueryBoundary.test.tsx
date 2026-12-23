import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "../../api";
import { QueryBoundary } from "./QueryBoundary";

function Harness({ fn, isEmpty }: { fn: () => Promise<unknown>; isEmpty?: (d: unknown) => boolean }) {
  const query = useQuery({ queryKey: ["t"], queryFn: fn, retry: false });
  return (
    <QueryBoundary query={query} what="prices" isEmpty={isEmpty} empty={{ title: "No rows" }}>
      {(d) => <div>data:{JSON.stringify(d)}</div>}
    </QueryBoundary>
  );
}
const renderWith = (fn: () => Promise<unknown>, isEmpty?: (d: unknown) => boolean) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Harness fn={fn} isEmpty={isEmpty} />
    </QueryClientProvider>,
  );

describe("QueryBoundary", () => {
  it("shows loading first, then data", async () => {
    renderWith(() => Promise.resolve({ a: 1 }));
    expect(screen.getByRole("status")).toHaveTextContent("Loading prices");
    expect(await screen.findByText('data:{"a":1}')).toBeInTheDocument();
  });

  it("shows an error with a reference id", async () => {
    renderWith(() => Promise.reject(new ApiError(500, "boom", null, "req-9")));
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
    expect(screen.getByText(/req-9/)).toBeInTheDocument();
  });

  it("shows 'Data unavailable' with source for an unavailable error", async () => {
    const info = { status: "unavailable" as const, as_of: "2026-01-01T00:00:00Z", source: "yfinance" };
    renderWith(() => Promise.reject(new ApiError(503, "x", info)));
    const el = await screen.findByTestId("unavailable");
    expect(el).toHaveTextContent("Data unavailable");
    expect(el).toHaveTextContent("yfinance");
  });

  it("shows 'Data unavailable' for an unavailable 200 payload instead of rendering numbers", async () => {
    renderWith(() => Promise.resolve({ status: "unavailable", as_of: "2026-01-01T00:00:00Z", source: "nse" }));
    expect(await screen.findByTestId("unavailable")).toBeInTheDocument();
    expect(screen.queryByText(/data:/)).toBeNull();
  });

  it("shows the empty state", async () => {
    renderWith(() => Promise.resolve([]), (d) => Array.isArray(d) && d.length === 0);
    expect(await screen.findByTestId("empty")).toHaveTextContent("No rows");
  });
});
