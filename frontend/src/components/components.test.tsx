import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderMarkdown } from "./ChatUI";
import { parseHoldings } from "./Portfolio";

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
