import { describe, expect, it } from "vitest";
import { applyExplore } from "./agent-actions";
import type { ExploreView } from "./explore-view";

const view: ExploreView = {
  variables: ["gdp_growth", "inflation_cpi"], countries: ["FRA"], range: null,
  transforms: {}, chartTypes: {}, focus: "gdp_growth",
};

describe("applying an Ask view change", () => {
  it("adds a variable, sets countries, years and bars, and focuses it", () => {
    const next = applyExplore(view, { variables: ["unemployment"], countries: ["FRA", "DEU"], years: [2010, 2024], chart_types: { unemployment: "bar" }, focus: "unemployment" });
    expect(next.variables).toEqual(["gdp_growth", "inflation_cpi", "unemployment"]);
    expect(next.countries).toEqual(["FRA", "DEU"]);
    expect(next.range).toEqual([2010, 2024]);
    expect(next.chartTypes.unemployment).toBe("bar");
    expect(next.focus).toBe("unemployment");
  });

  it("replaces variables when asked, and keeps what was not mentioned", () => {
    const next = applyExplore(view, { variables: ["unemployment"], replace_variables: true });
    expect(next.variables).toEqual(["unemployment"]);
    expect(next.countries).toEqual(["FRA"]);
    expect(next.focus).toBe("unemployment");
  });

  it("fills an open-ended year range from the current bounds, or resets to all years", () => {
    expect(applyExplore(view, { years: [2015, null] }, [1960, 2025]).range).toEqual([2015, 2025]);
    expect(applyExplore({ ...view, range: [2000, 2010] }, { years: null }, [1960, 2025]).range).toEqual([1960, 2025]);
  });

  it("does not mutate the original view", () => {
    applyExplore(view, { variables: ["unemployment"], chart_types: { gdp_growth: "bar" } });
    expect(view.variables).toHaveLength(2);
    expect(view.chartTypes).toEqual({});
  });
});
