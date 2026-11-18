// Regression: ISSUE-002 — a mistyped or wrong-frequency index base surfaced the API's regex error
// Found by /qa on 2026-11-19
// Report: .gstack/qa-reports/qa-report-localhost-2026-11-19.md
import { describe, expect, it } from "vitest";
import { validBase } from "./types";

describe("validBase", () => {
  it("accepts a base written in the variable's own frequency", () => {
    expect(validBase("A", "2015")).toBe(true);
    expect(validBase("Q", "2015-Q4")).toBe(true);
    expect(validBase("M", "2015-01")).toBe(true);
  });

  it("rejects typos and bases in another frequency", () => {
    expect(validBase("M", "abc")).toBe(false);
    expect(validBase("M", "2010")).toBe(false);
    expect(validBase("A", "2010-01")).toBe(false);
    expect(validBase("Q", "2015-Q5")).toBe(false);
    expect(validBase("M", "2015-13")).toBe(false);
    expect(validBase("X", "2015")).toBe(false);
  });
});
