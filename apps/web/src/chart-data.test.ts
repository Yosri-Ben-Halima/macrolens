import { describe, expect, it } from "vitest";
import { displayWarnings, exportSourceLines, periodToTime, prepareChartData } from "./chart-data";
import { series } from "./test-fixtures";

describe("chart observations", () => {
  it("maps annual and monthly periods to the first UTC calendar day", () => {
    expect(periodToTime("2020")).toBe(Date.UTC(2020, 0, 1) / 1000);
    expect(periodToTime("2020-03")).toBe(Date.UTC(2020, 2, 1) / 1000);
    expect(() => periodToTime("2020-13")).toThrow("Invalid observation period");
  });

  it("splits line segments around explicit nulls instead of joining across them", () => {
    const prepared = prepareChartData(series());
    expect(prepared.countries[0].segments).toEqual([
      [{ time: periodToTime("2020"), value: 100 }],
      [{ time: periodToTime("2022"), value: 110 }],
    ]);
    expect(prepared.countries[0].data[1]).toEqual({
      time: periodToTime("2021"),
    });
  });

  it("inserts missing calendar years and separates otherwise adjacent input rows", () => {
    const input = series();
    input.observations = [
      { country: "FRA", period: "2023", value: 8 },
      { country: "FRA", period: "2020", value: 5 },
      { country: "FRA", period: "2021", value: 6 },
    ];
    const prepared = prepareChartData(input);
    expect(prepared.timeline.map((p) => p.period)).toEqual([
      "2020",
      "2021",
      "2022",
      "2023",
    ]);
    expect(
      prepared.countries[0].segments.map((segment) => segment.length),
    ).toEqual([2, 1]);
    expect(prepared.countries[0].data[2]).toEqual({
      time: periodToTime("2022"),
    });
  });

  it("preserves monthly gaps across a year boundary and real zero values", () => {
    const input = series("hicp_annual_rate");
    input.observations = [
      { country: "FRA", period: "2023-11", value: 0 },
      { country: "FRA", period: "2024-01", value: -1.2 },
    ];
    const prepared = prepareChartData(input);
    expect(prepared.timeline.map((p) => p.period)).toEqual([
      "2023-11",
      "2023-12",
      "2024-01",
    ]);
    expect(prepared.countries[0].segments).toHaveLength(2);
    expect(prepared.countries[0].data[0]).toEqual({
      time: periodToTime("2023-11"),
      value: 0,
    });
  });

  it("uses one shared calendar without inventing observations for shorter country coverage", () => {
    const input = series("gdp_growth", ["FRA", "DEU"]);
    input.observations = [
      { country: "FRA", period: "2020", value: 2 },
      { country: "DEU", period: "2022", value: 3 },
    ];
    const prepared = prepareChartData(input);
    expect(prepared.countries[0].data).toHaveLength(3);
    expect(prepared.countries[1].data[0]).toEqual({
      time: periodToTime("2020"),
    });
    expect(prepared.countries[1].segments[0][0].value).toBe(3);
    input.observations = [];
    expect(prepareChartData(input).timeline).toEqual([]);
  });
});

describe("PNG export source lines", () => {
  const label = (code: string) => ({ FRA: "France", DEU: "Germany" })[code] ?? code;

  it("keys each country to the colour its series is drawn in, whatever order provenance arrives in", () => {
    const input = series("gdp_growth", ["FRA", "DEU"]);
    input.lineage = [...input.lineage].reverse();
    const lines = exportSourceLines(input, label, ["#aaa", "#bbb"]);
    expect(lines.map(line => [line.color, line.text.split(" · ")[0]])).toEqual([["#bbb", "Germany"], ["#aaa", "France"]]);
  });

  it("keeps provenance in each line, including fallback and retrieval date", () => {
    const [line] = exportSourceLines(series(), label, ["#aaa"]);
    expect(line.text).toBe("France · World Bank · WB.TEST · snapshot fallback · retrieved 2026-11-05");
  });
});

describe("displayed warnings", () => {
  it("drops the standard gap note but keeps warnings that say something about the data", () => {
    expect(displayWarnings(["Missing observations remain gaps; no values are forward-filled.", "Some provider observations are estimates (status E)."]))
      .toEqual(["Some provider observations are estimates (status E)."]);
  });
});
