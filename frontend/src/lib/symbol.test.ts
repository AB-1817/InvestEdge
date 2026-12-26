import { beforeEach, describe, expect, it } from "vitest";
import { baseSymbol, companyPath, isSymbol, recentCompanies, rememberCompany } from "./symbol";

describe("symbols", () => {
  it("treats exchange suffixes and case as the same company", () => {
    expect(baseSymbol(" infy.ns ")).toBe("INFY");
    expect(companyPath("m&m.NS")).toBe("/company/M%26M");
  });
  it("rejects text that cannot be a symbol", () => {
    expect(isSymbol("BAJAJ-AUTO")).toBe(true);
    for (const bad of ["", "two words", "../etc", "^NSEI"]) expect(isSymbol(bad)).toBe(false);
  });
});

describe("recently opened companies", () => {
  beforeEach(() => localStorage.clear());
  it("keeps the latest first, once each, and at most eight", () => {
    for (const s of ["A", "B", "C", "D", "E", "F", "G", "H", "I", "B"]) rememberCompany(s);
    expect(recentCompanies()).toEqual(["B", "I", "H", "G", "F", "E", "D", "C"]);
  });
  it("ignores damaged storage", () => {
    localStorage.setItem("investedge_recent_companies", "{oops");
    expect(recentCompanies()).toEqual([]);
  });
});
