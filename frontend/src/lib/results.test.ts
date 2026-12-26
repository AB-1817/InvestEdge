import { describe, expect, it } from "vitest";
import { changeText, keptText, margin, quarterName, scaleFor, yearBefore } from "./results";

describe("reported results", () => {
  it("compares with an earlier period only when that means something", () => {
    expect(changeText(1346.2, 1359.5, "in 2025")).toBe("1% lower than in 2025");
    expect(changeText(254.6, 103.9, "in 2025")).toBe("2.5 times as much as in 2025");
    for (const [a, b] of [[10, 0], [10, -5], [-1, 5], [null, 5], [5, undefined]] as const) expect(changeText(a, b, "x")).toBeNull();
  });
  it("says what was kept from revenue", () => {
    expect(keptText([600, 500], [30, -8])).toBe("₹5.0 kept per ₹100 of revenue, against ₹1.6 lost the year before");
    expect(keptText([0, 500], [30, -8])).toBeNull();
    expect(margin(100, null)).toBeNull();
  });
  it("never puts rupees on figures reported in another currency", () => {
    expect(scaleFor([5145], "USD", "million").unit).toBe("US$ million");
    expect(scaleFor([999_999], "USD", "million").by).toBe(1);
    expect(scaleFor([332_861, null], "INR", "crore")).toEqual({ unit: "₹ lakh crore", by: 100_000, places: 2 });
    expect(scaleFor([25_548], "INR", "crore").unit).toBe("₹ crore");
  });
  it("names quarters by the months they cover", () => {
    expect(quarterName("2026-09")).toBe("Jul–Sep 2026");
    expect(quarterName("2026-03")).toBe("Jan–Mar 2026");
    expect(yearBefore("2026-09")).toBe("2025-09");
  });
});
