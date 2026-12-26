import { describe, expect, it } from "vitest";
import { keptText, phaseText, shares, sizeText, tidyName, toCompany, versusLastYear, whoGetsIt } from "./words";

const base = { stage: "rhp", opens: "2026-12-28", closes: "2026-12-30" } as const;
describe("IPO wording", () => {
  it("says where the issue stands", () => {
    expect(phaseText({ ...base, phase: "upcoming" }, "2026-12-26")).toBe("Opens in 2 days");
    expect(phaseText({ ...base, phase: "upcoming" }, "2026-12-27")).toBe("Opens tomorrow");
    expect(phaseText({ ...base, phase: "open" }, "2026-12-30")).toBe("Open for bids, closes today");
    expect(phaseText({ ...base, phase: "draft", opens: null, closes: null }, "2026-12-30")).toMatch(/no bidding dates/);
  });
  it("splits the money only when the document allows it", () => {
    expect(toCompany({ mode: "both", fresh_crore: 100, sale_crore: 300 })).toBe(25);
    expect(toCompany({ mode: "both", fresh_crore: 300, sale_shares: 12_736_000 })).toBeNull();
    expect(whoGetsIt({ mode: "both", fresh_crore: 300, sale_shares: 1 })).toBe("Company and existing owners");
    expect(whoGetsIt({ mode: "sale" })).toBe("All to existing owners");
    expect(sizeText({ mode: "both", fresh_crore: 300, sale_shares: 12_736_000 })).toBe("₹300 crore new, plus 1.27 crore shares from owners");
    expect(sizeText({ mode: "fresh" })).toBeNull();
  });
  it("compares results with the year before", () => {
    const years = [2026, 2025, 2024];
    expect(versusLastYear([1346.2, 1359.5, 666.1], years)).toBe("1% lower than in 2025");
    expect(versusLastYear([254.6, 103.9, 39.5], years)).toBe("2.5 times the 2025 figure");
    expect(versusLastYear([10, 0, 1], years)).toBeNull();
    expect(keptText([600, 500], [30, -8])).toBe("₹5.0 kept per ₹100 of revenue, against ₹1.6 lost the year before");
    expect(keptText([0, 500], [30, -8])).toBeNull();
  });
  it("formats shares and names", () => {
    expect(shares(900_000)).toBe("9 lakh shares");
    expect(tidyName("TMC TRANSFORMERS (INDIA) LIMITED")).toBe("TMC Transformers (India) Limited");
    expect(tidyName("Oswal Cables Limited")).toBe("Oswal Cables Limited");
  });
});
