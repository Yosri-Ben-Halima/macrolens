import { describe, expect, it } from "vitest";
import { catalog } from "./test-fixtures";
import { plotSelection, viewFromSelection, withVariables } from "./explore-view";

describe("Explore view model", () => {
  const selection = { indicator_id: "gdp_growth", countries: ["FRA", "DEU"], start_period: "2010", end_period: "2024", transform: "level" };

  it("opens a selection with its variable focused, its range and its chart type", () => {
    const view = viewFromSelection(catalog, selection, "bar");
    expect(view.variables[0]).toBe("gdp_growth");
    expect(view.variables).toHaveLength(2);
    expect(view.focus).toBe("gdp_growth");
    expect(view.countries).toEqual(["FRA", "DEU"]);
    expect(view.range).toEqual([2010, 2024]);
    expect(view.chartTypes.gdp_growth).toBe("bar");
  });


  it("keeps the focus on a variable that is still shown", () => {
    const view = viewFromSelection(catalog, selection);
    const other = view.variables[1];
    expect(withVariables(view, [other]).focus).toBe(other);
    expect(withVariables(view, view.variables).focus).toBe("gdp_growth");
  });

  it("builds a monthly plot request with month bounds", () => {
    const monthly = catalog.indicators.find(item => item.frequency === "M")!;
    const request = plotSelection(monthly, ["FRA", "TUN"], [2020, 2024]);
    expect(request.start_period).toBe("2020-01");
    expect(request.end_period).toBe("2024-12");
    expect(request.countries).toEqual(["FRA"]);
  });
});
