import { describe, expect, it } from "vitest";
import { phaseText, shares, sizeText, tidyName, toCompany, whoGetsIt } from "./words";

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
  it("formats shares and names", () => {
    expect(shares(900_000)).toBe("9 lakh shares");
    expect(tidyName("TMC TRANSFORMERS (INDIA) LIMITED")).toBe("TMC Transformers (India) Limited");
    expect(tidyName("Oswal Cables Limited")).toBe("Oswal Cables Limited");
  });
});
