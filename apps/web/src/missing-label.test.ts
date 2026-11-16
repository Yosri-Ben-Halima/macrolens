import { describe, expect, it } from "vitest";
import { missingLabel, statusLabel } from "./types";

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

describe("statusLabel", () => {
  it("names flagged values and keeps provider statuses", () => {
    expect(statusLabel({ country: "VEN", period: "1995", value: 0, quality_flag: "provider_placeholder" })).toBe(
      "Flagged: provider placeholder, not a measurement",
    );
    expect(statusLabel({ country: "GRC", period: "1990", value: 0, quality_flag: "carried_forward" })).toBe(
      "Flagged: copied from the previous year",
    );
    expect(statusLabel({ country: "FRA", period: "2024-01", value: 3.1, status: "E" })).toBe("E");
    expect(statusLabel({ country: "FRA", period: "2020", value: 1.2 })).toBe("Observed");
    expect(statusLabel({ country: "FRA", period: "2021", value: null, missing_reason: "interior_gap" })).toBe(
      "Missing: gap in the source series",
    );
  });
});
