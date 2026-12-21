import { describe, expect, it } from "vitest";
import { seriesStats } from "./SeriesStats";
import type { Series } from "./types";

const series = {
  indicator: { id: "gdp", unit: "percent" }, countries: ["FRA", "DEU"], transform: "level", lineage: [], coverage: {},
  observations: [
    { country: "FRA", period: "2019", value: 2 }, { country: "FRA", period: "2020", value: -7.5 },
    { country: "FRA", period: "2021", value: 6.9 }, { country: "FRA", period: "2022", value: null },
    { country: "DEU", period: "2020", value: null },
  ],
} as unknown as Series;

describe("seriesStats", () => {
  it("uses observed values only and dates the extremes", () => {
    const [fra, deu] = seriesStats(series);
    expect(fra.latest).toEqual({ country: "FRA", period: "2021", value: 6.9 });
    expect(fra.average).toBeCloseTo(0.4667, 3);
    expect(fra.min?.period).toBe("2020");
    expect(fra.max?.period).toBe("2021");
    expect(deu).toMatchObject({ latest: null, average: null, count: 0 });
  });
  it("limits to the period on screen", () => {
    const [fra] = seriesStats(series, ["2019", "2020"]);
    expect(fra.latest?.period).toBe("2020");
    expect(fra.count).toBe(2);
  });
});
