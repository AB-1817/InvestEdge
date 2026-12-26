import { describe, expect, it } from "vitest";
import { inSentence, ordinal, standingText } from "./words";

describe("fund wording", () => {
  it("writes places the way people say them", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22, 101, 111].map(ordinal)).toEqual(["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "101st", "111th"]);
  });
  it("keeps acronyms in category names", () => {
    expect(inSentence("ELSS tax saver")).toBe("ELSS tax saver");
    expect(standingText({ rank: 3, of: 38, median: 12 }, "Flexi cap", "5y")).toBe("3rd of 38 flexi cap funds by 5-year return");
  });
});
