import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderMarkdown } from "./ChatUI";
import { parseHoldings, sortHoldings, toCsv } from "./portfolio/holdings";
import Tick from "./ui/Tick";

describe("parseHoldings", () => {
  it("parses symbol, integer quantity and cost, ignoring junk lines", () => {
    const rows = parseHoldings("reliance 10 ₹2800.5\nnonsense\nTCS 5 3800");
    expect(rows).toEqual([
      { symbol: "RELIANCE", qty: 10, avg_cost: 2800.5 },
      { symbol: "TCS", qty: 5, avg_cost: 3800 },
    ]);
  });
  it("rejects fractional quantities", () => {
    expect(parseHoldings("INFY 1.5 1400")).toEqual([]);
  });
  it("returns nothing for empty input", () => {
    expect(parseHoldings("")).toEqual([]);
  });
  it("reads a Zerodha-style CSV export with quoted, comma-grouped numbers", () => {
    const csv = 'Instrument,Qty.,Avg. cost,LTP,Cur. val\nRELIANCE,10,"2,800.50",2900,29000\nINFY,4,1400,1500,6000\nBAD ROW,x,1,1,1';
    expect(parseHoldings(csv)).toEqual([
      { symbol: "RELIANCE", qty: 10, avg_cost: 2800.5 },
      { symbol: "INFY", qty: 4, avg_cost: 1400 },
    ]);
  });
  it("reads a tab-separated export and strips -EQ series suffixes", () => {
    expect(parseHoldings("Symbol\tQuantity\tAverage Price\nTCS-EQ\t5\t3800")).toEqual([{ symbol: "TCS", qty: 5, avg_cost: 3800 }]);
  });
  it("combines repeated symbols with a quantity-weighted average price", () => {
    expect(parseHoldings("TCS 10 3000\nTCS 30 4000")).toEqual([{ symbol: "TCS", qty: 40, avg_cost: 3750 }]);
  });
});

describe("holdings table", () => {
  const rows = [
    { symbol: "A", qty: 1, avg_cost: 10, current_price: 12, pnl: 2, pnl_pct: 20 },
    { symbol: "B", qty: 2, avg_cost: 10, current_price: null, pnl: null },
    { symbol: "C", qty: 3, avg_cost: 10, current_price: 5, pnl: -15, pnl_pct: -50 },
  ];
  it("keeps holdings without a figure last in both directions", () => {
    expect(sortHoldings(rows, "pnl", true).map((h) => h.symbol)).toEqual(["A", "C", "B"]);
    expect(sortHoldings(rows, "pnl", false).map((h) => h.symbol)).toEqual(["C", "A", "B"]);
  });
  it("exports missing prices as blanks and can be read back in", () => {
    const csv = toCsv(rows, "stub", "2026-01-01");
    expect(csv.split("\r\n")[2]).toBe("B,2,10,,20,,,,,");
    expect(parseHoldings(csv)).toEqual(rows.map(({ symbol, qty, avg_cost }) => ({ symbol, qty, avg_cost })));
  });
  it("never exports text a spreadsheet would run as a formula", () => {
    expect(toCsv([{ symbol: "=HYPERLINK(1)", qty: 1, avg_cost: 1 }])).toContain("'=HYPERLINK(1)");
  });
});

describe("renderMarkdown", () => {
  it("renders bold and bullets", () => {
    render(<div>{renderMarkdown("**Hi** there\n- item")}</div>);
    expect(screen.getByText("Hi").tagName).toBe("STRONG");
    expect(screen.getByText("item")).toBeInTheDocument();
  });
  it("never injects HTML from model output", () => {
    const { container } = render(<div>{renderMarkdown('<img src=x onerror="alert(1)"> <script>bad()</script>')}</div>);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<img");
  });
});

describe("Tick", () => {
  const fmt = (n: number) => n.toFixed(2);

  it("shows the first value as is, then rolls to a new one and marks the direction", async () => {
    const { container, rerender } = render(<Tick value={100} format={fmt} />);
    const el = () => container.querySelector("span")!;
    expect(el().textContent).toBe("100.00");
    expect(el().className).toBe("");

    rerender(<Tick value={90} format={fmt} />);
    expect(el().className).toContain("tick-down");
    await waitFor(() => expect(el().textContent).toBe("90.00"));

    rerender(<Tick value={95} format={fmt} />);
    expect(el().className).toContain("tick-up");
    await waitFor(() => expect(el().textContent).toBe("95.00"));
  });
});
