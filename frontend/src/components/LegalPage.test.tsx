import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import LegalPage, { fillLegal } from "./LegalPage";

describe("fillLegal", () => {
  it("substitutes configured values and reports missing ones", () => {
    const r = fillLegal("Hi {{A}} and {{B}}", { A: "x" });
    expect(r.text).toBe("Hi x and [B not configured]");
    expect(r.missing).toEqual(["B"]);
  });
});

describe("LegalPage", () => {
  it.each(["terms", "privacy", "ai-disclosure"] as const)("renders %s and flags unconfigured operator details", (file) => {
    render(<MemoryRouter><LegalPage file={file} /></MemoryRouter>);
    expect(screen.getByRole("alert")).toHaveTextContent("incomplete");
  });
  it("states that the product is not investment advice", () => {
    render(<MemoryRouter><LegalPage file="terms" /></MemoryRouter>);
    expect(screen.getAllByText(/not investment advice/i).length).toBeGreaterThan(0);
  });
});
