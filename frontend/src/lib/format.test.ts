import { describe, expect, it } from "vitest";
import { formatAsOf, formatNumber } from "./format";

describe("format", () => {
  it("returns null for a missing or invalid timestamp", () => {
    expect(formatAsOf(null)).toBeNull();
    expect(formatAsOf("not a date")).toBeNull();
  });
  it("formats a valid timestamp", () => {
    expect(formatAsOf("2026-01-01T10:00:00Z")).toBeTruthy();
  });
  it("shows a dash-like placeholder rather than NaN", () => {
    expect(formatNumber(undefined)).not.toContain("NaN");
    expect(formatNumber(null)).not.toContain("NaN");
  });
});
