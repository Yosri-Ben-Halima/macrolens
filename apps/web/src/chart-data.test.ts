import { describe, expect, it } from "vitest";
import { dataNotes, exportSourceLines, latestWindow, periodToTime, prepareChartData, presetWindow, rangePresets, timeWindow, uncoveredNotes } from "./chart-data";
import { series } from "./test-fixtures";
import type { Series } from "./types";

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
    const input = series("cpi_monthly");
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

describe("data notes", () => {
  const label = (code: string) => ({ FRA: "France", PSE: "Palestine", TUN: "Tunisia" })[code] ?? code;
  const row = (country: string, period: string, value: number | null, extra = {}) => ({ country, period, value, ...extra });
  it("names each country and the exact periods, and keeps warnings it does not restate", () => {
    const input = {
      ...series(), countries: ["FRA", "PSE", "TUN"],
      observations: [
        row("FRA", "2019", 1), row("FRA", "2020", null), row("FRA", "2021", null), row("FRA", "2022", 2), row("FRA", "2023", null), row("FRA", "2024", 1, { status: "E" }),
        row("PSE", "2019", null), row("PSE", "2020", 3), row("PSE", "2021", 0, { quality_flag: "provider_placeholder" }), row("PSE", "2022", 3),
        row("TUN", "2019", 1), row("TUN", "2020", 1), row("TUN", "2021", 1), row("TUN", "2022", 1), row("TUN", "2023", 1), row("TUN", "2024", 1),
      ],
      warnings: [
        "Missing observations remain gaps; no values are forward-filled.", "Some provider observations are estimates (status E).",
        "PSE: requested start 1960 precedes available source coverage 2019.", "FRA: requested end 2026-Q4 follows the latest available source period 2026-Q3.",
        "FRA 2020: missing or invalid operands for yoy; left as a gap.", "Official provider refresh failed; showing the verified bundled snapshot.",
      ],
    } as unknown as Series;
    expect(dataNotes(input, label)).toEqual([
      "France: no data for 2020–2021, 2023; provider estimates: 2024.",
      "Palestine: data covers 2020–2022 only; flagged as unreliable and left out of calculations: 2021.",
      "Official provider refresh failed; showing the verified bundled snapshot.",
    ]);
  });

  it("names uncovered countries and the years another frequency covers", () => {
    const base = series().indicator;
    const quarterly = { ...base, id: "q", frequency: "Q", source: "oecd", countries: ["FRA"], availability: { FRA: { start: "1950-Q1", end: "2026-Q3" } } };
    const annual = { ...base, id: "a", frequency: "A", countries: ["FRA", "PSE", "TUN"], availability: { PSE: { start: "1995", end: "2025" } } };
    const notes = uncoveredNotes(quarterly, [annual, quarterly], ["FRA", "PSE", "TUN"], label);
    expect(notes?.summary).toBe("No quarterly data from OECD for Palestine and Tunisia.");
    expect(notes?.alternatives).toEqual(["Annual data is available for Palestine (1995–2025)."]);
    expect(uncoveredNotes(quarterly, [annual, quarterly], ["FRA"], label)).toBeNull();
    // Listed by the provider but without a single value.
    expect(uncoveredNotes(annual, [annual], ["TUN"], label)?.countries).toEqual(["Tunisia"]);
    expect(uncoveredNotes(quarterly, [], ["AAA", "BBB", "CCC", "DDD", "EEE", "GGG", "HHH", "FRA"], label)?.summary).toBe("No quarterly data from OECD for 7 of 8 selected countries.");
  });
});

describe("visible windows", () => {
  const monthly = Array.from({ length: 120 }, (_, index) => periodToTime(`${2016 + Math.floor(index / 12)}-${String(index % 12 + 1).padStart(2, "0")}`));
  it("opens on the latest 50 observations, or all of a shorter series", () => {
    expect(latestWindow(120)).toEqual([70, 119]);
    expect(latestWindow(12)).toEqual([0, 11]);
  });
  it("offers presets that suit each frequency", () => {
    expect(rangePresets("M").map(item => item.label)).toEqual(["1Y", "3Y", "5Y", "10Y"]);
    expect(rangePresets("A").map(item => item.label)).toEqual(["10Y", "20Y", "50Y"]);
  });
  it("shows twelve monthly points for 1Y and the whole series when the span is longer", () => {
    expect(presetWindow(monthly, 1)).toEqual([108, 119]);
    expect(presetWindow(monthly, 50)).toEqual([0, 119]);
  });
  it("falls back to the latest window when a requested span holds no data", () => {
    expect(timeWindow(monthly, periodToTime("2018-01"), periodToTime("2018-12"))).toEqual([24, 35]);
    expect(timeWindow(monthly, periodToTime("1990-01"), periodToTime("1991-12"))).toEqual([70, 119]);
  });
});
