import { describe, expect, it } from "vitest";
import { periodToTime, prepareChartData } from "./chart-data";
import { familyHeads, pickerValue, plotSelection, plotYears, switchVariant, variablesFromPicker, variantsOf, viewFromSelection, yearBound } from "./explore-view";
import { catalog, series } from "./test-fixtures";
import { frequencyLabel, type Catalog } from "./types";

function familyCatalog(): Catalog {
  const base = catalog;
  const annual = base.indicators[0];
  return {
    ...base,
    indicators: [
      { ...annual, family: annual.id },
      { ...annual, id: `${annual.id}_quarterly`, label: `${annual.label}, quarterly`, frequency: "Q", family: annual.id, countries: ["FRA"] },
      { ...annual, id: `${annual.id}_monthly`, label: `${annual.label}, monthly`, frequency: "M", family: annual.id },
      ...base.indicators.slice(1),
    ],
  };
}

describe("quarterly periods", () => {
  it("places quarters at their first month and labels frequencies", () => {
    expect(periodToTime("2024-Q1")).toBe(Date.UTC(2024, 0, 1) / 1000);
    expect(periodToTime("2024-Q3")).toBe(Date.UTC(2024, 6, 1) / 1000);
    expect(() => periodToTime("2024-Q5")).toThrow("Invalid observation period");
    expect(yearBound(2024, "Q")).toBe("2024-Q1");
    expect(yearBound(2024, "Q", true)).toBe("2024-Q4");
    expect(frequencyLabel("Q")).toBe("Quarterly");
  });

  it("steps the chart timeline by quarter and leaves missing quarters as gaps", () => {
    const input = series();
    input.indicator = { ...input.indicator, frequency: "Q" };
    input.observations = [
      { country: "FRA", period: "2024-Q4", value: 2 },
      { country: "FRA", period: "2025-Q2", value: 3 },
    ];
    const prepared = prepareChartData(input);
    expect(prepared.timeline.map(point => point.period)).toEqual(["2024-Q4", "2025-Q1", "2025-Q2"]);
    expect(prepared.countries[0].data[1]).toEqual({ time: periodToTime("2025-Q1") });
  });
});

describe("variables at several frequencies", () => {
  it("lists one picker entry per concept and keeps the shown frequency", () => {
    const families = familyCatalog();
    const annual = families.indicators[0].id;
    expect(familyHeads(families).map(item => item.id)).not.toContain(`${annual}_monthly`);
    expect(variantsOf(families, `${annual}_monthly`).map(item => item.frequency)).toEqual(["A", "Q", "M"]);
    const shown = [`${annual}_monthly`];
    expect(pickerValue(families, shown)).toEqual([annual]);
    const other = familyHeads(families)[1].id;
    expect(variablesFromPicker(families, shown, [annual, other])).toEqual([`${annual}_monthly`, other]);
  });

  it("switches a plot's frequency in place and resets only its transform", () => {
    const families = familyCatalog();
    const annual = families.indicators[0].id;
    const view = { ...viewFromSelection(families, { indicator_id: annual, countries: ["FRA"], transform: "pct_change" }), chartTypes: { [annual]: "bar" as const } };
    const next = switchVariant(view, annual, `${annual}_quarterly`);
    expect(next.variables[0]).toBe(`${annual}_quarterly`);
    expect(next.variables.slice(1)).toEqual(view.variables.slice(1));
    expect(next.focus).toBe(`${annual}_quarterly`);
    expect(next.transforms[annual]).toBeUndefined();
    expect(next.chartTypes[`${annual}_quarterly`]).toBe("bar");
    const quarterly = families.indicators[1];
    expect(plotSelection(quarterly, ["FRA", "DEU"], [2020, 2024])).toMatchObject({ countries: ["FRA"], start_period: "2020-Q1", end_period: "2024-Q4" });
  });

  it("opens Explore with a second concept, not another frequency of the same one", () => {
    const families = familyCatalog();
    const annual = families.indicators[0].id;
    const view = viewFromSelection(families, { indicator_id: annual, countries: ["FRA"], transform: "level" });
    expect(view.variables[1]).not.toContain(annual);
  });
});

describe("year windows", () => {
  it("keeps a plot's request unchanged when another plot switches frequency under All years", () => {
    const families = familyCatalog();
    const annual = families.indicators[0].id;
    const other = familyHeads(families)[1].id;
    families.indicators[0].availability = { FRA: { start: "1990", end: "2025" } };
    families.indicators[1].availability = { FRA: { start: "1995-Q1", end: "2026-Q3" } };
    const otherIndicator = families.indicators.find(item => item.id === other)!;
    otherIndicator.availability = { FRA: { start: "2000", end: "2024" } };
    const view = { ...viewFromSelection(families, { indicator_id: annual, countries: ["FRA"], transform: "level" }), variables: [annual, other], range: null };
    const switched = switchVariant(view, annual, `${annual}_quarterly`);
    expect(plotYears(families, view, other, [1990, 2025])).toEqual([2000, 2024]);
    expect(plotYears(families, switched, other, [1990, 2026])).toEqual([2000, 2024]);
    expect(plotYears(families, { ...view, range: [2010, 2020] }, other, [2010, 2020])).toEqual([2010, 2020]);
  });
});
