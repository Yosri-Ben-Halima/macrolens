import { describe, expect, it } from "vitest";
import { buildAppState } from "./app-state";
import { viewFromSelection } from "./explore-view";
import { catalog } from "./test-fixtures";

const base = { dark: false, range: [2010, 2024] as [number, number], plotErrors: {}, overviewCountry: null, overviewCards: [], sourcesFor: null };

describe("app state", () => {
  it("describes Explore's plots and focus without figures", () => {
    const view = { ...viewFromSelection(catalog, { indicator_id: "gdp_growth", countries: ["FRA", "DEU"], transform: "level" }, "bar"), compareOpen: { gdp_growth: true } };
    const state = buildAppState({ ...base, page: "Explore", view, plotErrors: { gdp_growth: "Data could not load." } });
    expect(state.page).toBe("explore");
    expect(state.explore?.focus).toBe("gdp_growth");
    expect(state.explore?.plots[0]).toEqual({ variable: "gdp_growth", transform: "level", chart: "bar", compare_open: true, error: "Data could not load." });
    expect(JSON.stringify(state)).not.toMatch(/value/);
  });

  it("names at most 12 countries and counts the rest", () => {
    const countries = Array.from({ length: 20 }, (_, i) => `C${i}`);
    const view = { ...viewFromSelection(catalog, { indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" }), countries };
    const state = buildAppState({ ...base, page: "Explore", view });
    expect(state.explore?.countries).toHaveLength(12);
    expect(state.explore?.more_countries).toBe(8);
  });

  it("describes Overview, the theme and an open sources panel", () => {
    const state = buildAppState({ ...base, page: "Overview", view: null, dark: true, overviewCountry: "TUN", overviewCards: ["GDP growth", "Population"], sourcesFor: "GDP growth" });
    expect(state).toEqual({ page: "overview", theme: "dark", overview: { country: "TUN", cards: ["GDP growth", "Population"] }, sources: { open: true, target: "GDP growth" } });
  });
});
