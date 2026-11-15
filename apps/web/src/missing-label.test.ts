import { describe, expect, it } from "vitest";
import { missingLabel } from "./types";

describe("missingLabel", () => {
  it("names the reason a value is missing", () => {
    expect(missingLabel({ country: "FRA", period: "2020", value: null, missing_reason: "interior_gap" })).toBe(
      "Missing: gap in the source series",
    );
    expect(
      missingLabel({ country: "USA", period: "2025", value: null, missing_reason: "after_latest_observation" }),
    ).toBe("Missing: after the latest published value");
  });

  it("falls back when the server sends no reason", () => {
    expect(missingLabel({ country: "FRA", period: "2020", value: null })).toBe("Missing observation");
  });
});
